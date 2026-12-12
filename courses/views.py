from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.models import User
from .models import Course, StudentCourse


def check_student(request):
    if request.user.role != User.Role.STUDENT:
        raise PermissionDenied


@login_required
def my_courses(request):
    check_student(request)

    selected = Course.objects.filter(
        enrolled_students__student=request.user
    )

    available = Course.objects.exclude(
        pk__in=selected.values("pk")
    )

    return render(request, "courses/my_courses.html", {
        "selected_courses": selected,
        "available_courses": available,
    })


@login_required
@require_POST
def add_course(request, course_id):
    check_student(request)

    course = get_object_or_404(Course, pk=course_id)

    StudentCourse.objects.get_or_create(
        student=request.user,
        course=course,
    )

    return redirect("my_courses")


@login_required
@require_POST
def remove_course(request, course_id):
    check_student(request)

    StudentCourse.objects.filter(
        student=request.user,
        course_id=course_id,
    ).delete()

    return redirect("my_courses")