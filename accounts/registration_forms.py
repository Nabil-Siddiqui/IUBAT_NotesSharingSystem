from django import forms
from django.conf import settings
from django.urls import reverse

from .models import Department, InterestArea, User
from .registration import registration_conflict
from .validators import check_student_id_format, check_faculty_email


class BaseRegistrationForm(forms.ModelForm):
    role = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.role = self.role
        department = self.fields["department"]
        department.queryset = Department.objects.order_by("name")
        department.empty_label = None
        department.required = True
        styles = {"department": "form-select", "interests": "form-check-input"}
        for name, field in self.fields.items():
            field.widget.attrs["class"] = styles.get(name, "form-control")
        self.fields["username"].widget.attrs.update({
            "data-check-kind": self.role,
            "data-check-url": reverse("check_registration"),
        })

    def save(self, commit=True):
        user = super().save(commit=False)
        user.is_active = False
        user.set_unusable_password()
        if commit:
            user.save()
            self.save_m2m()
        return user


class StudentRegistrationForm(BaseRegistrationForm):
    role = User.Role.STUDENT
    username = forms.CharField(
        label="Student ID",
        help_text="Your 8-digit student ID. Digits only.",
        error_messages={"required": "Enter your student ID."},
        widget=forms.TextInput(attrs={"maxlength": "8", "inputmode": "numeric"}),
    )

    class Meta:
        model = User
        fields = ["username", "full_name", "department"]

    def clean_username(self):
        username = self.cleaned_data["username"]
        check_student_id_format(username)
        conflict = registration_conflict(username, self.role)
        if conflict:
            raise forms.ValidationError(conflict)
        return username


class FacultyRegistrationForm(BaseRegistrationForm):
    role = User.Role.FACULTY
    # The login username of a faculty member is their university email.
    username = forms.CharField(
        label="University email",
        help_text=f"Your university email address, for example name@{settings.UNIVERSITY_EMAIL_DOMAIN}.",
        error_messages={"required": "Enter your university email."},
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
    )
    interests = forms.ModelMultipleChoiceField(
        label="Interest areas",
        help_text="Choose at least one. You can choose more than one.",
        queryset=InterestArea.objects.none(),
        widget=forms.CheckboxSelectMultiple,
        error_messages={"required": "Choose at least one interest area."},
    )

    class Meta:
        model = User
        fields = ["username", "full_name", "department", "interests"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["interests"].queryset = InterestArea.objects.order_by("name")
        self.fields["username"].widget.attrs["data-check-domain"] = settings.UNIVERSITY_EMAIL_DOMAIN

    def clean_username(self):
        email = self.cleaned_data["username"].strip().lower()
        check_faculty_email(email)
        conflict = registration_conflict(email, self.role)
        if conflict:
            raise forms.ValidationError(conflict)
        return email

    def clean(self):
        cleaned = super().clean()
        email = cleaned.get("username")
        if email:
            # The model requires username == email for faculty, and checks it during is_valid().
            self.instance.email = email
        return cleaned
