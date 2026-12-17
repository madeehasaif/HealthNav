from django import forms
from django.contrib.auth import password_validation
from django.core.validators import RegexValidator

from accounts.models import User

phone_validator = RegexValidator(r"^\+?[0-9][0-9\s\-()]{6,17}$", "Enter a valid phone number.")


class StyledFormMixin:
    """Adds the HealthNav CSS class to every widget."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, (forms.CheckboxInput, forms.RadioSelect)):
                continue
            widget.attrs["class"] = (widget.attrs.get("class", "") + " input").strip()


class LoginForm(StyledFormMixin, forms.Form):
    email = forms.EmailField(widget=forms.EmailInput(attrs={"placeholder": "Email address", "autocomplete": "email"}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={"placeholder": "Password", "autocomplete": "current-password"}))

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()


class RegistrationBase(StyledFormMixin, forms.Form):
    """Email + password pair shared by all registration forms (password fields go last)."""

    email = forms.EmailField()
    password1 = forms.CharField(label="Password", widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    password2 = forms.CharField(label="Confirm password", widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for key in ("password1", "password2"):
            self.fields[key] = self.fields.pop(key)

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def clean(self):
        data = super().clean()
        p1, p2 = data.get("password1"), data.get("password2")
        if p1 and p2:
            if p1 != p2:
                self.add_error("password2", "The two passwords do not match.")
            else:
                try:
                    password_validation.validate_password(p1)
                except forms.ValidationError as exc:
                    self.add_error("password1", exc)
        return data


def title_case(value):
    return " ".join(value.strip().split()).title()


class RejectForm(StyledFormMixin, forms.Form):
    reason = forms.CharField(
        min_length=5, max_length=500, label="Reason for rejection",
        widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Explain what needs to be corrected"}),
    )
