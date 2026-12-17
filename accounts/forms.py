from django import forms
from django.contrib.auth.forms import PasswordChangeForm

from core.forms import StyledFormMixin, phone_validator

from .models import User


class AdminProfileForm(StyledFormMixin, forms.ModelForm):
    phone = forms.CharField(required=False, validators=[phone_validator])

    class Meta:
        model = User
        fields = ["full_name", "phone"]


class StyledPasswordChangeForm(StyledFormMixin, PasswordChangeForm):
    pass
