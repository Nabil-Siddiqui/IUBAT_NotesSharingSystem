from django.contrib import messages
from django.contrib.auth import authenticate, login
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from . import otp
from .forms import (
    ConfirmEmailForm,
    FacultyRegistrationForm,
    LoginForm,
    StudentRegistrationForm,
    check_faculty_email,
    check_student_id_format,
    faculty_registration_conflict,
    student_registration_conflict,
)
from .models import InterestArea, User

PENDING_KEY = "pending_identifier"

CODE_ERRORS = {
    "wrong": "That code is not correct. Check your email and try again.",
    "expired": "That code has expired. Ask for a new one.",
    "locked": "Too many wrong attempts. Ask for a new code.",
    "none": "There is no active code. Ask for a new one.",
}

NOT_FOUND = (
    "No unconfirmed registration was found for this ID or email. "
    "Register first, or your account may already be active."
)

LOGIN_FAILED = "The ID or email, or the password, is not correct."
LOGIN_NOT_CONFIRMED = (
    "This account is not confirmed yet. Use the link below to confirm your email."
)
LOGIN_BLOCKED = "This account has been blocked. Please contact the administrator."


def register_student(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        form = StudentRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            otp.send_code(user)
            request.session[PENDING_KEY] = user.username
            return redirect("confirm_email")
    else:
        form = StudentRegistrationForm()
    return render(request, "accounts/register_student.html", {"form": form})


def register_faculty(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        form = FacultyRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            otp.send_code(user)
            request.session[PENDING_KEY] = user.username
            return redirect("confirm_email")
    else:
        form = FacultyRegistrationForm()
    context = {"form": form, "no_interest_areas": not InterestArea.objects.exists()}
    return render(request, "accounts/register_faculty.html", context)


def _unconfirmed_account(identifier):
    return User.objects.filter(
        username=identifier,
        role__in=[User.Role.STUDENT, User.Role.FACULTY],
        is_active=False, is_verified=False,
    ).first()


def confirm_email(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        resend = request.POST.get("action") == "resend"
        form = ConfirmEmailForm(request.POST, resend=resend)
        if form.is_valid():
            identifier = form.cleaned_data["identifier"]
            user = _unconfirmed_account(identifier)
            if user is None:
                form.add_error("identifier", NOT_FOUND)
            elif resend:
                request.session[PENDING_KEY] = identifier  # pre-fills the page once
                wait = otp.seconds_until_resend(user)
                if wait > 0:
                    messages.error(
                        request, f"Please wait {wait} seconds before asking for another code."
                    )
                else:
                    otp.send_code(user)
                    messages.success(request, "A new code has been sent to your university email.")
                return redirect("confirm_email")
            else:
                result = otp.check_code(user, form.cleaned_data["code"])
                if result == "ok":
                    user.set_password(form.cleaned_data["password1"])
                    otp.activate_account(user)
                    messages.success(
                        request, "Your email is confirmed and your account is ready. You can log in now."
                    )
                    return redirect("login")
                form.add_error("code", CODE_ERRORS[result])
    else:
        # pop, not get: the value is shown once and then forgotten
        form = ConfirmEmailForm(initial={"identifier": request.session.pop(PENDING_KEY, "")})

    context = {
        "form": form,
        "minutes": int(otp.CODE_LIFETIME.total_seconds() // 60),
    }
    return render(request, "accounts/confirm_email.html", context)


def _safe_next(request, next_url):
    """Return next_url only if it points back to this site, else None."""
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return next_url
    return None


def _login_failure_message(identifier, password):
    """Choose the clearest honest message after a failed login."""
    account = User.objects.filter(username=identifier).first()
    if account is not None:
        if account.has_usable_password() and account.check_password(password):
            # Right password, yet refused: only a block can explain that here.
            if account.is_banned:
                return LOGIN_BLOCKED
        elif (
            not account.is_active
            and not account.is_verified
            and account.role in (User.Role.STUDENT, User.Role.FACULTY)
        ):
            return LOGIN_NOT_CONFIRMED
    return LOGIN_FAILED


def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    next_url = request.POST.get("next") or request.GET.get("next", "")
    form = LoginForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        identifier = form.cleaned_data["identifier"]
        password = form.cleaned_data["password"]
        user = authenticate(request, username=identifier, password=password)
        if user is not None:
            login(request, user)
            return redirect(_safe_next(request, next_url) or "dashboard")
        form.add_error(None, _login_failure_message(identifier, password))
    return render(request, "accounts/login.html", {"form": form, "next": next_url})

CHECK_LIMIT = 60   # how many live checks one computer address may make...
CHECK_WINDOW = 60  # ...in this many seconds


def _too_many_checks(request):
    key = "registration-check:" + request.META.get("REMOTE_ADDR", "unknown")
    cache.add(key, 0, CHECK_WINDOW)  # starts a fresh counter if there is none
    try:
        return cache.incr(key) > CHECK_LIMIT
    except ValueError:  # the counter expired a moment ago; start again
        cache.set(key, 1, CHECK_WINDOW)
        return False


@never_cache
@require_GET
def check_registration(request):
    """Say whether a typed student ID or faculty email is already registered.

    The answer is JSON like {"message": "..."}; an empty message means nothing to
    report. Badly formed values are NOT reported here: the form reports those on
    submit, and this check only speaks up about duplicates.
    """
    if _too_many_checks(request):
        return JsonResponse({"message": ""}, status=429)

    kind = request.GET.get("kind", "")
    value = request.GET.get("value", "").strip()
    message = None
    try:
        if kind == "student":
            check_student_id_format(value)
            message = student_registration_conflict(value)
        elif kind == "faculty":
            value = value.lower()
            check_faculty_email(value)
            message = faculty_registration_conflict(value)
    except ValidationError:
        message = None
    return JsonResponse({"message": message or ""})