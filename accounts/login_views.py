from django.contrib.auth import authenticate, login
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme

from .forms import LoginForm
from .models import User

LOGIN_FAILED = "The ID or email, or the password, is not correct."
LOGIN_NOT_CONFIRMED = (
    "This account is not confirmed yet. Use the link below to confirm your email."
)
LOGIN_BLOCKED = "This account has been blocked. Please contact the administrator."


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
