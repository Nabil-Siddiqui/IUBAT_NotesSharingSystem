from django import forms
from django.contrib.auth.password_validation import validate_password

from .models import Department, User


def check_student_id_format(value):
    """Raise a clear error unless value is exactly 8 plain digits (0 to 9)."""
    if not (value.isascii() and value.isdigit()):
        raise forms.ValidationError("Student ID must contain digits only (0 to 9).")
    if len(value) != 8:
        raise forms.ValidationError(
            f"Student ID must be exactly 8 digits. You entered {len(value)}."
        )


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

    def clean_username(self):
        username = self.cleaned_data["username"]
        check_student_id_format(username)

        existing = User.objects.filter(username=username).first()
        if existing is not None:
            is_unconfirmed = (
                existing.role == User.Role.STUDENT
                and not existing.is_active
                and not existing.is_verified
            )
            if is_unconfirmed:
                raise forms.ValidationError(
                    "You are already registered with this ID. "
                    "Please check your email for the confirmation code."
                )
            raise forms.ValidationError("An account with this ID already exists.")
        return username

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.STUDENT
        user.is_active = False  # becomes active once the code is confirmed and a password set
        user.set_unusable_password()  # the student chooses it together with the code
        if commit:
            user.save()
        return user


class ConfirmEmailForm(forms.Form):
    student_id = forms.CharField(
        label="Student ID",
        error_messages={"required": "Enter your student ID."},
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "maxlength": "8",
            "inputmode": "numeric",
        }),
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
        self.resend = resend  # asking for a new code needs only the student ID

    def clean_student_id(self):
        student_id = self.cleaned_data["student_id"]
        check_student_id_format(student_id)
        return student_id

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