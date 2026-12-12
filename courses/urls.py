from django.urls import path

from . import views

urlpatterns = [
    path("", views.my_courses, name="my_courses"),
    path("add/<int:course_id>/", views.add_course, name="add_course"),
    path("remove/<int:course_id>/", views.remove_course, name="remove_course"),
]