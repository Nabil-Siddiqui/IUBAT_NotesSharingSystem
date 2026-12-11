from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .models import User
from .registration import registration_conflict
from .validators import check_faculty_email, check_student_id_format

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
            message = registration_conflict(value, User.Role.STUDENT)
        elif kind == "faculty":
            value = value.lower()
            check_faculty_email(value)
            message = registration_conflict(value, User.Role.FACULTY)
    except ValidationError:
        message = None
    return JsonResponse({"message": message or ""})
