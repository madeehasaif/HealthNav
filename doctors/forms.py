from django import forms
from django.db import transaction

from accounts.models import RegistrationStatus, User
from core.forms import RegistrationBase, StyledFormMixin, phone_validator, title_case
from core.validators import MultipleFileField
from hospitals.models import HospitalProfile

from .models import Affiliation, DoctorDocument, DoctorProfile


class HospitalChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return f"{obj.name} — {obj.city}, {obj.state}"


def approved_hospitals():
    """Only administrator-approved, non-deactivated hospitals can ever be selected by a doctor."""
    return HospitalProfile.objects.listed().order_by("name")


def save_documents(doctor, files):
    for f in files:
        DoctorDocument.objects.create(doctor=doctor, file=f, original_name=f.name[:255])


class DoctorRegistrationForm(RegistrationBase):
    hospital = HospitalChoiceField(queryset=HospitalProfile.objects.none(), empty_label="Select an approved hospital", label="Associated hospital")
    full_name = forms.CharField(label="Doctor name", max_length=150)
    phone = forms.CharField(label="Contact number", validators=[phone_validator])
    qualifications = forms.CharField(max_length=255, widget=forms.TextInput(attrs={"placeholder": "e.g. MBBS, MD (Cardiology)"}))
    specialization = forms.CharField(max_length=120, widget=forms.TextInput(attrs={"list": "specializations", "placeholder": "e.g. Cardiology"}))
    experience_years = forms.IntegerField(label="Years of experience", min_value=0, max_value=70)
    treatments = forms.CharField(label="Treatments offered", widget=forms.Textarea(attrs={"rows": 3}))
    documents = MultipleFileField(label="Supporting documents", help_text="Degree and registration certificates. PDF, JPG or PNG, up to 5 files of 5 MB each.")

    field_order = ["hospital", "full_name", "email", "phone", "qualifications", "specialization", "experience_years", "treatments", "documents"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["hospital"].queryset = approved_hospitals()
        self.order_fields(self.field_order)

    def clean_specialization(self):
        return title_case(self.cleaned_data["specialization"])

    @transaction.atomic
    def save(self):
        d = self.cleaned_data
        user = User.objects.create_user(d["email"], d["password1"], role=User.Role.DOCTOR, full_name=d["full_name"], phone=d["phone"])
        doctor = DoctorProfile.objects.create(
            user=user, qualifications=d["qualifications"], specialization=d["specialization"],
            experience_years=d["experience_years"], treatments=d["treatments"],
        )
        Affiliation.objects.create(doctor=doctor, hospital=d["hospital"], status=RegistrationStatus.PENDING)
        save_documents(doctor, d["documents"])
        return user


class DoctorProfileForm(StyledFormMixin, forms.Form):
    full_name = forms.CharField(label="Name", max_length=150)
    phone = forms.CharField(label="Contact number", validators=[phone_validator])
    qualifications = forms.CharField(max_length=255)
    specialization = forms.CharField(max_length=120, widget=forms.TextInput(attrs={"list": "specializations"}))
    experience_years = forms.IntegerField(label="Years of experience", min_value=0, max_value=70)
    treatments = forms.CharField(label="Treatments offered", widget=forms.Textarea(attrs={"rows": 3}))
    bio = forms.CharField(label="About you", required=False, widget=forms.Textarea(attrs={"rows": 4}))
    documents = MultipleFileField(label="Add supporting documents", required=False)

    def __init__(self, *args, doctor, **kwargs):
        super().__init__(*args, **kwargs)
        self.doctor = doctor
        if not self.is_bound:
            self.initial = {
                "full_name": doctor.user.full_name, "phone": doctor.user.phone, "qualifications": doctor.qualifications,
                "specialization": doctor.specialization, "experience_years": doctor.experience_years,
                "treatments": doctor.treatments, "bio": doctor.bio,
            }

    def clean_specialization(self):
        return title_case(self.cleaned_data["specialization"])

    @transaction.atomic
    def save(self):
        d, doctor = self.cleaned_data, self.doctor
        doctor.user.full_name, doctor.user.phone = d["full_name"], d["phone"]
        doctor.user.save(update_fields=["full_name", "phone"])
        for field in ("qualifications", "specialization", "experience_years", "treatments", "bio"):
            setattr(doctor, field, d[field])
        doctor.save()
        save_documents(doctor, d["documents"])


class AffiliationRequestForm(StyledFormMixin, forms.Form):
    hospital = HospitalChoiceField(queryset=HospitalProfile.objects.none(), empty_label="Select an approved hospital")

    def __init__(self, *args, doctor, **kwargs):
        super().__init__(*args, **kwargs)
        self.doctor = doctor
        already = doctor.affiliations.values_list("hospital_id", flat=True)
        self.fields["hospital"].queryset = approved_hospitals().exclude(pk__in=already)
