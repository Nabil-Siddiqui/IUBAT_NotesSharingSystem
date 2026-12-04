from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from .models import User


def role_required(*roles):
    """Allow only logged-in users whose role is one of `roles`.

    Visitors who are not logged in are sent to the login page.
    Logged-in users with the wrong role get the 403 "not allowed" page.
    """
    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if request.user.role not in roles:
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return login_required(wrapper)
    return decorator


student_required = role_required(User.Role.STUDENT)
faculty_required = role_required(User.Role.FACULTY)
admin_required = role_required(User.Role.ADMIN)