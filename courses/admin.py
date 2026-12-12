from django.contrib import admin

from .models import Course, StudentCourse


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "name",
        "department",
        "interest_list",
    )

    search_fields = ("code", "name")

    list_filter = ("department", "interests")

    filter_horizontal = ("interests",)

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related(
            "interests"
        )

    @admin.display(description="Interest Areas")
    def interest_list(self, obj):
        return ", ".join(
            interest.name for interest in obj.interests.all()
        ) or "Not mapped"


@admin.register(StudentCourse)
class StudentCourseAdmin(admin.ModelAdmin):
    list_display = ("student", "course")

    search_fields = (
        "student__username",
        "student__full_name",
        "course__code",
        "course__name",
    )