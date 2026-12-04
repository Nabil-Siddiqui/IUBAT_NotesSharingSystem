from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("register/", views.register_student, name="register"),
    path("register/faculty/", views.register_faculty, name="register_faculty"),
    path("confirm/", views.confirm_email, name="confirm_email"),
    path("check/", views.check_registration, name="check_registration"),
    path("login/", views.login_view, name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
]