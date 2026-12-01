from django.contrib import messages
from django.shortcuts import redirect, render

from . import otp
from .forms import ConfirmEmailForm, StudentRegistrationForm
from .models import User

PENDING_ID_KEY = "pending_student_id"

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
        form = ConfirmEmailForm(request.POST, resend=resend)
        if form.is_valid():
            student_id = form.cleaned_data["student_id"]
            user = _unconfirmed_student(student_id)
            if user is None:
                form.add_error("student_id", NOT_FOUND)
            elif resend:
                request.session[PENDING_ID_KEY] = student_id  # pre-fills the page once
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
                    messages.success(request, "Your email is confirmed and your account is ready.")
                    return redirect("home")
                form.add_error("code", CODE_ERRORS[result])
    else:
        # pop, not get: the ID is shown once and then forgotten
        form = ConfirmEmailForm(initial={"student_id": request.session.pop(PENDING_ID_KEY, "")})

    context = {
        "form": form,
        "minutes": int(otp.CODE_LIFETIME.total_seconds() // 60),
    }
    return render(request, "accounts/confirm_email.html", context)