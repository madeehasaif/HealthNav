from django import forms
from django.db import transaction

from accounts.models import User
from core.forms import RegistrationBase, StyledFormMixin, phone_validator, title_case

from .models import PatientProfile


class PatientRegistrationForm(RegistrationBase):
    full_name = forms.CharField(max_length=150)
    phone = forms.CharField(required=False, validators=[phone_validator])
    city = forms.CharField(required=False, max_length=100, help_text="Used to show hospitals near you.")

    field_order = ["full_name", "email", "phone", "city"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.order_fields(self.field_order)

    def clean_city(self):
        return title_case(self.cleaned_data["city"])

    @transaction.atomic
    def save(self):
        d = self.cleaned_data
        user = User.objects.create_user(d["email"], d["password1"], role=User.Role.PATIENT, full_name=d["full_name"], phone=d["phone"])
        PatientProfile.objects.create(user=user, city=d["city"])
        return user


class PatientProfileForm(StyledFormMixin, forms.ModelForm):
    full_name = forms.CharField(max_length=150)
    phone = forms.CharField(required=False, validators=[phone_validator])

    class Meta:
        model = PatientProfile
        fields = ["date_of_birth", "gender", "blood_group", "city", "address"]
        widgets = {"date_of_birth": forms.DateInput(attrs={"type": "date"}), "address": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields["full_name"].initial, self.fields["phone"].initial = user.full_name, user.phone
        self.order_fields(["full_name", "phone", "date_of_birth", "gender", "blood_group", "city", "address"])

    def clean_city(self):
        return title_case(self.cleaned_data["city"])

    def save(self, commit=True):
        obj = super().save(commit)
        self.user.full_name, self.user.phone = self.cleaned_data["full_name"], self.cleaned_data["phone"]
        self.user.save(update_fields=["full_name", "phone"])
        return obj
