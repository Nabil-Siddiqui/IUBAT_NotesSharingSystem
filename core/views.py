from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from accounts.models import Department, InterestArea, User
from courses.models import Course
from courses.services import get_reviewer_courses


def home(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    return render(request, "home.html")


def get_active_course(request, courses):
    course_id = request.GET.get("course")

    if not course_id:
        return None

    if not course_id.isascii() or not course_id.isdigit():
        return None

    try:
        return courses.filter(pk=int(course_id)).first()
    except (ValueError, OverflowError):
        return None


@login_required
def dashboard(request):
    user = request.user

    # Student dashboard
    if user.role == User.Role.STUDENT:
        selected_courses = Course.objects.filter(
            enrolled_students__student=user
        )

        active_course = get_active_course(
            request, selected_courses
        )

        if request.GET.get("course") and active_course is None:
            return redirect("dashboard")

        context = {
            "selected_courses": selected_courses,
            "active_course": active_course,
        }

        return render(request, "dashboard/student.html", context)

    # Faculty dashboard
    if user.role == User.Role.FACULTY:
        assigned_courses = get_reviewer_courses(user)

        active_course = get_active_course(
            request, assigned_courses
        )

        if request.GET.get("course") and active_course is None:
            return redirect("dashboard")

        context = {
            "assigned_courses": assigned_courses,
            "active_course": active_course,
        }

        return render(request, "dashboard/faculty.html", context)

    # Admin dashboard
    active = User.objects.filter(is_active=True)

    context = {
        "student_count": active.filter(
            role=User.Role.STUDENT
        ).count(),
        "faculty_count": active.filter(
            role=User.Role.FACULTY
        ).count(),
        "unconfirmed_count": User.objects.filter(
            is_active=False,
            is_verified=False,
            role__in=[User.Role.STUDENT, User.Role.FACULTY],
        ).count(),
        "department_count": Department.objects.count(),
        "interest_count": InterestArea.objects.count(),
    }

    return render(request, "dashboard/admin.html", context)