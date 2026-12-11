from django import forms
from django.contrib.auth.password_validation import validate_password

from .validators import check_faculty_email, check_student_id_format
from .registration_forms import StudentRegistrationForm, FacultyRegistrationForm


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
