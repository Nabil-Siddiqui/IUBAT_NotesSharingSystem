import time

from django.contrib import messages
from django.shortcuts import redirect, render

from . import otp
from .forms import ChoosePasswordForm, ConfirmEmailForm, StudentRegistrationForm
from .models import User

PENDING_ID_KEY = "pending_student_id"
SETUP_KEY = "password_setup"
SETUP_WINDOW_SECONDS = 15 * 60

CODE_ERRORS = {
    "wrong": "That code is not correct. Check your email and try again.",
    "expired": "That code has expired. Ask for a new one.",
    "locked": "Too many wrong attempts. Ask for a new code.",
    "none": "There is no active code. Ask for a new one.",
}

NOT_FOUND = (
    "No unconfirmed registration was found for this ID. "
    "Register first, or your account may already be active."
)


def register_student(request):
    if request.user.is_authenticated:
        return redirect("home")

    if request.method == "POST":
        form = StudentRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            otp.send_code(user)
            request.session[PENDING_ID_KEY] = user.username
            return redirect("confirm_email")
    else:
        form = StudentRegistrationForm()
    return render(request, "accounts/register_student.html", {"form": form})


def _unconfirmed_student(student_id):
    return User.objects.filter(
        username=student_id, role=User.Role.STUDENT,
        is_active=False, is_verified=False,
    ).first()


def confirm_email(request):
    if request.user.is_authenticated:
        return redirect("home")

    if request.method == "POST":
        resend = request.POST.get("action") == "resend"
        form = ConfirmEmailForm(request.POST, require_code=not resend)
        if form.is_valid():
            student_id = form.cleaned_data["student_id"]
            user = _unconfirmed_student(student_id)
            if user is None:
                form.add_error("student_id", NOT_FOUND)
            else:
                request.session[PENDING_ID_KEY] = student_id  # only pre-fills the page
                if resend:
                    wait = otp.seconds_until_resend(user)
                    if wait > 0:
                        messages.error(
                            request, f"Please wait {wait} seconds before asking for another code."
                        )
                    else:
                        otp.send_code(user)
                        messages.success(request, "A new code has been sent to your university email.")
                    return redirect("confirm_email")

                result = otp.check_code(user, form.cleaned_data["code"])
                if result == "ok":
                    # The correct code proves control of the mailbox. It opens a short
                    # window, in this browser only, to choose the password.
                    request.session[SETUP_KEY] = {
                        "user_id": user.pk,
                        "expires": time.time() + SETUP_WINDOW_SECONDS,
                    }
                    messages.success(request, "Your email is confirmed. Now choose a password.")
                    return redirect("choose_password")
                form.add_error("code", CODE_ERRORS[result])
    else:
        form = ConfirmEmailForm(initial={"student_id": request.session.get(PENDING_ID_KEY, "")})

    context = {
        "form": form,
        "minutes": int(otp.CODE_LIFETIME.total_seconds() // 60),
    }
    return render(request, "accounts/confirm_email.html", context)


def _user_ready_for_password(request):
    setup = request.session.get(SETUP_KEY)
    if not setup or setup.get("expires", 0) < time.time():
        return None
    return User.objects.filter(pk=setup.get("user_id"), is_active=False).first()


def choose_password(request):
    if request.user.is_authenticated:
        return redirect("home")

    user = _user_ready_for_password(request)
    if user is None:
        request.session.pop(SETUP_KEY, None)
        messages.error(request, "Please confirm your email first.")
        return redirect("confirm_email")

    if request.method == "POST":
        form = ChoosePasswordForm(request.POST)
        if form.is_valid():
            user.set_password(form.cleaned_data["password1"])
            otp.activate_account(user)
            request.session.pop(SETUP_KEY, None)
            request.session.pop(PENDING_ID_KEY, None)
            messages.success(request, "Your account is ready.")
            return redirect("home")
    else:
        form = ChoosePasswordForm()
    return render(
        request, "accounts/choose_password.html", {"form": form, "student_id": user.username}
    )