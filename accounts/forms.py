import re

from django import forms
from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.validators import validate_email
from django.urls import reverse

from .models import Department, InterestArea, User


def check_student_id_format(value):
    """Raise a clear error unless value is exactly 8 plain digits (0 to 9)."""
    if not (value.isascii() and value.isdigit()):
        raise forms.ValidationError("Student ID must contain digits only (0 to 9).")
    if len(value) != 8:
        raise forms.ValidationError(
            f"Student ID must be exactly 8 digits. You entered {len(value)}."
        )


def check_faculty_email(value):
    """Raise a clear error unless value is a faculty address on the university domain.

    The value must already be trimmed and in lower case.
    """
    domain = settings.UNIVERSITY_EMAIL_DOMAIN
    try:
        validate_email(value)
    except forms.ValidationError:
        raise forms.ValidationError("Enter a valid email address.")
    name_part, _, email_domain = value.partition("@")
    if email_domain != domain:
        raise forms.ValidationError(f"Use your university email address ending in @{domain}.")
    if re.fullmatch(r"[0-9]{8}", name_part):
        raise forms.ValidationError(
            "An 8-digit address belongs to a student. Faculty should use their own university email."
        )


def student_registration_conflict(username):
    """Return a message if this student ID is already registered, else None.

    Used by the registration form AND by the live check, so both say the same thing.
    """
    existing = User.objects.filter(username=username).first()
    if existing is None:
        return None
    is_unconfirmed = (
        existing.role == User.Role.STUDENT
        and not existing.is_active
        and not existing.is_verified
    )
    if is_unconfirmed:
        return (
            "You are already registered with this ID. "
            "Please check your email for the confirmation code."
        )
    return "An account with this ID already exists."


def faculty_registration_conflict(email):
    """Return a message if this faculty email is already registered, else None."""
    existing = User.objects.filter(username=email).first()
    if existing is None:
        return None
    is_unconfirmed = (
        existing.role == User.Role.FACULTY
        and not existing.is_active
        and not existing.is_verified
    )
    if is_unconfirmed:
        return (
            "You are already registered with this email. "
            "Please check your email for the confirmation code."
        )
    return "An account with this email already exists."


class StudentRegistrationForm(forms.ModelForm):
    username = forms.CharField(
        label="Student ID",
        help_text="Your 8-digit student ID. Digits only.",
        error_messages={"required": "Enter your student ID."},
        widget=forms.TextInput(attrs={"maxlength": "8", "inputmode": "numeric"}),
    )

    class Meta:
        model = User
        fields = ["username", "full_name", "department"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        department = self.fields["department"]
        department.queryset = Department.objects.order_by("name")
        department.empty_label = None
        department.required = True
        for name, field in self.fields.items():
            field.widget.attrs["class"] = "form-select" if name == "department" else "form-control"
        # Tell the browser script how to check this box while the student types.
        self.fields["username"].widget.attrs.update({
            "data-check-kind": "student",
            "data-check-url": reverse("check_registration"),
        })

    def clean_username(self):
        username = self.cleaned_data["username"]
        check_student_id_format(username)
        conflict = student_registration_conflict(username)
        if conflict:
            raise forms.ValidationError(conflict)
        return username

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.STUDENT
        user.is_active = False  # becomes active once the code is confirmed and a password set
        user.set_unusable_password()  # the student chooses it together with the code
        if commit:
            user.save()
        return user


class FacultyRegistrationForm(forms.ModelForm):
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
        # The model's own checks run during is_valid(), so the role must be set now.
        self.instance.role = User.Role.FACULTY

        self.fields["interests"].queryset = InterestArea.objects.order_by("name")
        department = self.fields["department"]
        department.queryset = Department.objects.order_by("name")
        department.empty_label = None
        department.required = True
        for name, field in self.fields.items():
            if name == "department":
                field.widget.attrs["class"] = "form-select"
            elif name == "interests":
                field.widget.attrs["class"] = "form-check-input"
            else:
                field.widget.attrs["class"] = "form-control"
        # Tell the browser script how to check this box while the faculty member types.
        self.fields["username"].widget.attrs.update({
            "data-check-kind": "faculty",
            "data-check-url": reverse("check_registration"),
            "data-check-domain": settings.UNIVERSITY_EMAIL_DOMAIN,
        })

    def clean_username(self):
        email = self.cleaned_data["username"].strip().lower()
        check_faculty_email(email)
        conflict = faculty_registration_conflict(email)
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

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.FACULTY
        user.email = user.username
        user.is_active = False  # becomes active once the code is confirmed and a password set
        user.set_unusable_password()
        if commit:
            user.save()
            self.save_m2m()  # saves the chosen interest areas
        return user


class ConfirmEmailForm(forms.Form):
    identifier = forms.CharField(
        label="Student ID or university email",
        error_messages={"required": "Enter your student ID or university email."},
        widget=forms.TextInput(attrs={"class": "form-control", "autocomplete": "username"}),
    )
    code = forms.CharField(
        label="Confirmation code",
        help_text="The 6-digit code we emailed you.",
        required=False,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "maxlength": "6",
            "inputmode": "numeric",
            "autocomplete": "one-time-code",
        }),
    )
    password1 = forms.CharField(
        label="Choose a password", strip=False, required=False,
        widget=forms.PasswordInput(attrs={"class": "form-control"}),
    )
    password2 = forms.CharField(
        label="Confirm password", strip=False, required=False,
        widget=forms.PasswordInput(attrs={"class": "form-control"}),
    )

    def __init__(self, *args, resend=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.resend = resend  # asking for a new code needs only the ID or email

    def clean_identifier(self):
        value = self.cleaned_data["identifier"].strip().lower()
        if "@" in value:
            check_faculty_email(value)
        else:
            check_student_id_format(value)
        return value

    def clean_code(self):
        code = self.cleaned_data["code"]
        if self.resend:
            return code
        if not code:
            raise forms.ValidationError("Enter the code from your email.")
        if not (code.isascii() and code.isdigit() and len(code) == 6):
            raise forms.ValidationError("The code is exactly 6 digits.")
        return code

    def clean(self):
        cleaned = super().clean()
        if self.resend:
            return cleaned
        password1 = cleaned.get("password1")
        password2 = cleaned.get("password2")
        if not password1:
            self.add_error("password1", "Choose a password.")
        elif password2 != password1:
            self.add_error("password2", "The two passwords do not match.")
        else:
            try:
                validate_password(password1)
            except forms.ValidationError as error:
                self.add_error("password1", error)
        return cleaned


class LoginForm(forms.Form):
    identifier = forms.CharField(
        label="Student ID or university email",
        error_messages={"required": "Enter your student ID or university email."},
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "autocomplete": "username",
            "autofocus": True,
        }),
    )
    password = forms.CharField(
        label="Password", strip=False,
        error_messages={"required": "Enter your password."},
        widget=forms.PasswordInput(attrs={
            "class": "form-control",
            "autocomplete": "current-password",
        }),
    )

    def clean_identifier(self):
        value = self.cleaned_data["identifier"]
        # Emails are stored in lower case. Any other username (a student ID,
        # or an admin username) is used exactly as typed.
        return value.lower() if "@" in value else value