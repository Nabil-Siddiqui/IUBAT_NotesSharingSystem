from django.contrib import messages
from django.shortcuts import redirect, render

from . import otp
from .forms import ConfirmEmailForm, FacultyRegistrationForm, StudentRegistrationForm
from .models import InterestArea, User
from .login_views import login_view
from .live_check import CHECK_LIMIT, CHECK_WINDOW, check_registration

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

def register(request, faculty=False):
    if request.user.is_authenticated:
        return redirect("dashboard")

    form_class = FacultyRegistrationForm if faculty else StudentRegistrationForm
    form = form_class(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        otp.send_code(user)
        request.session[PENDING_KEY] = user.username
        return redirect("confirm_email")

    context = {"form": form}
    if faculty:
        context["no_interest_areas"] = not InterestArea.objects.exists()
    kind = "faculty" if faculty else "student"
    return render(request, f"accounts/register_{kind}.html", context)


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
