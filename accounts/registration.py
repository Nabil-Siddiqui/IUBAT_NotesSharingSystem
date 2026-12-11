from .models import User


def registration_conflict(username, role):
    """Return a message if this ID or email is already registered, else None.

    Used by the registration form AND by the live check, so both say the same thing.
    """
    existing = User.objects.filter(username=username).first()
    if existing is None:
        return None
    label = "ID" if role == User.Role.STUDENT else "email"
    is_unconfirmed = (
        existing.role == role
        and not existing.is_active
        and not existing.is_verified
    )
    if is_unconfirmed:
        return (
            f"You are already registered with this {label}. "
            "Please check your email for the confirmation code."
        )
    return f"An account with this {label} already exists."
