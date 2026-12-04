from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from accounts.models import Department, InterestArea, User


def home(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    return render(request, "home.html")


@login_required
def dashboard(request):
    user = request.user
    if user.role == User.Role.STUDENT:
        return render(request, "dashboard/student.html")
    if user.role == User.Role.FACULTY:
        return render(request, "dashboard/faculty.html")

    # Admin
    active = User.objects.filter(is_active=True)
    context = {
        "student_count": active.filter(role=User.Role.STUDENT).count(),
        "faculty_count": active.filter(role=User.Role.FACULTY).count(),
        "unconfirmed_count": User.objects.filter(
            is_active=False, is_verified=False,
            role__in=[User.Role.STUDENT, User.Role.FACULTY],
        ).count(),
        "department_count": Department.objects.count(),
        "interest_count": InterestArea.objects.count(),
    }
    return render(request, "dashboard/admin.html", context)