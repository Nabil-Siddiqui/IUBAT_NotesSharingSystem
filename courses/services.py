from accounts.models import User

from .models import Course


def get_reviewer_courses(user):
    if (
        not user.is_authenticated
        or not user.is_active
        or user.role != User.Role.FACULTY
    ):
        return Course.objects.none()

    return Course.objects.filter(
        interests__in=user.interests.all()
    ).distinct()