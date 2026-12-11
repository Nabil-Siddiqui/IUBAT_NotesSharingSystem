import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email


def check_student_id_format(value):
    """Raise a clear error unless value is exactly 8 plain digits (0 to 9)."""
    if not (value.isascii() and value.isdigit()):
        raise ValidationError("Student ID must contain digits only (0 to 9).")
    if len(value) != 8:
        raise ValidationError(
            f"Student ID must be exactly 8 digits. You entered {len(value)}."
        )


def check_faculty_email(value):
    """Raise a clear error unless value is a faculty address on the university domain.

    The value must already be trimmed and in lower case.
    """
    domain = settings.UNIVERSITY_EMAIL_DOMAIN
    try:
        validate_email(value)
    except ValidationError:
        raise ValidationError("Enter a valid email address.")
    name_part, _, email_domain = value.partition("@")
    if email_domain != domain:
        raise ValidationError(f"Use your university email address ending in @{domain}.")
    if re.fullmatch(r"[0-9]{8}", name_part):
        raise ValidationError(
            "An 8-digit address belongs to a student. Faculty should use their own university email."
        )
