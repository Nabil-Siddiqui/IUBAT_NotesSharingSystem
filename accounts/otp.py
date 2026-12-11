import math
import secrets
from datetime import timedelta

from django.contrib.auth.hashers import check_password, make_password
from django.core.mail import send_mail
from django.db.models import F
from django.utils import timezone

from .models import EmailOTP

CODE_LENGTH = 6
CODE_LIFETIME = timedelta(minutes=10)
MAX_ATTEMPTS = 5
RESEND_COOLDOWN = timedelta(seconds=60)


def generate_code():
    return f"{secrets.randbelow(10**CODE_LENGTH):0{CODE_LENGTH}d}"


def seconds_until_resend(user):
    latest = user.email_codes.order_by("-created_at").first()
    if latest is None:
        return 0
    wait = latest.created_at + RESEND_COOLDOWN - timezone.now()
    return max(0, math.ceil(wait.total_seconds()))


def send_code(user):
    """Cancel any older codes, make a new one, and email it to the user."""
    user.email_codes.filter(is_used=False).update(is_used=True)
    code = generate_code()
    EmailOTP.objects.create(
        user=user,
        code_hash=make_password(code),
        expires_at=timezone.now() + CODE_LIFETIME,
    )
    minutes = int(CODE_LIFETIME.total_seconds() // 60)
    send_mail(
        subject="Your IUBAT Notes confirmation code",
        message=(
            f"Your confirmation code is {code}.\n\n"
            f"It expires in {minutes} minutes. "
            "If you did not register, you can ignore this email."
        ),
        from_email=None,  # None means use DEFAULT_FROM_EMAIL
        recipient_list=[user.email],
    )


def check_code(user, submitted):
    """Return 'ok', 'wrong', 'expired', 'locked' or 'none'."""
    code = user.email_codes.filter(is_used=False).order_by("-created_at").first()
    if code is None:
        return "none"
    if code.expires_at <= timezone.now():
        return "expired"

    # Claim one attempt BEFORE comparing. The database does this in a single
    # step, so many requests sent at the same moment cannot get extra guesses.
    claimed = EmailOTP.objects.filter(pk=code.pk, attempts__lt=MAX_ATTEMPTS, is_used=False, expires_at__gt=timezone.now()).update(
        attempts=F("attempts") + 1
    )
    if not claimed:
        return "locked"

    if check_password(submitted, code.code_hash):
        consumed = EmailOTP.objects.filter(
            pk=code.pk, is_used=False, expires_at__gt=timezone.now()
        ).update(is_used=True)
        return "ok" if consumed else "none"

    code.refresh_from_db()
    return "locked" if code.attempts >= MAX_ATTEMPTS else "wrong"


def activate_account(user):
    """Make the account usable, once the code is confirmed and a password is chosen.

    Students and faculty are treated the same: a correct code is enough.
    """
    user.email_codes.update(is_used=True)
    user.is_active = True
    user.is_verified = True
    user.save(update_fields=["password", "is_active", "is_verified"])
