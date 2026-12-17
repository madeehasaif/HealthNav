from django import forms
from django.db import transaction

from accounts.models import RegistrationStatus, User
from core.forms import RegistrationBase, StyledFormMixin, phone_validator, title_case
from core.validators import MultipleFileField
from services.models import MedicalService, ServicePrice

from .models import Department, Facility, HospitalDocument, HospitalProfile


def save_documents(hospital, files):
    for f in files:
        HospitalDocument.objects.create(hospital=hospital, file=f, original_name=f.name[:255])


class HospitalRegistrationForm(RegistrationBase):
    name = forms.CharField(label="Hospital name", max_length=200)
    address = forms.CharField(widget=forms.Textarea(attrs={"rows": 2}))
    city = forms.CharField(max_length=100)
    state = forms.CharField(max_length=100)
    phone = forms.CharField(label="Contact number", validators=[phone_validator])
    license_number = forms.CharField(label="Hospital registration / license number", max_length=60)
    credentials = forms.CharField(
        label="Hospital credentials", widget=forms.Textarea(attrs={"rows": 3}),
        help_text="Accreditations, certifications and the authority that licensed the hospital.",
    )
    documents = MultipleFileField(label="Supporting documents", help_text="PDF, JPG or PNG, up to 5 files of 5 MB each.")

    field_order = ["name", "email", "phone", "license_number", "address", "city", "state", "credentials", "documents"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.order_fields(self.field_order)

    def clean_license_number(self):
        value = self.cleaned_data["license_number"].strip().upper()
        if HospitalProfile.objects.filter(license_number__iexact=value).exists():
            raise forms.ValidationError("A hospital with this license number is already registered.")
        return value

    def clean_city(self):
        return title_case(self.cleaned_data["city"])

    def clean_state(self):
        return title_case(self.cleaned_data["state"])

    @transaction.atomic
    def save(self):
        d = self.cleaned_data
        user = User.objects.create_user(d["email"], d["password1"], role=User.Role.HOSPITAL, full_name=d["name"], phone=d["phone"])
        hospital = HospitalProfile.objects.create(
            user=user, name=d["name"], address=d["address"], city=d["city"], state=d["state"], phone=d["phone"],
            license_number=d["license_number"], credentials=d["credentials"], status=RegistrationStatus.PENDING,
        )
        save_documents(hospital, d["documents"])
        return user


class HospitalResubmitForm(StyledFormMixin, forms.ModelForm):
    documents = MultipleFileField(label="Additional / corrected documents", required=False)

    class Meta:
        model = HospitalProfile
        fields = ["name", "address", "city", "state", "phone", "credentials"]
        widgets = {"address": forms.Textarea(attrs={"rows": 2}), "credentials": forms.Textarea(attrs={"rows": 3})}

    def clean_phone(self):
        phone_validator(self.cleaned_data["phone"])
        return self.cleaned_data["phone"]

    def clean_city(self):
        return title_case(self.cleaned_data["city"])

    def clean_state(self):
        return title_case(self.cleaned_data["state"])


class HospitalProfileForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = HospitalProfile
        fields = ["name", "address", "city", "state", "phone", "description", "emergency_services"]
        widgets = {"address": forms.Textarea(attrs={"rows": 2}), "description": forms.Textarea(attrs={"rows": 4})}

    def clean_phone(self):
        phone_validator(self.cleaned_data["phone"])
        return self.cleaned_data["phone"]

    def clean_city(self):
        return title_case(self.cleaned_data["city"])

    def clean_state(self):
        return title_case(self.cleaned_data["state"])


class _NamedItemForm(StyledFormMixin, forms.ModelForm):
    """Department / Facility form: names must be unique inside one hospital."""

    def __init__(self, *args, hospital=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.hospital = hospital

    def clean_name(self):
        name = " ".join(self.cleaned_data["name"].split())
        qs = self._meta.model.objects.filter(hospital=self.hospital, name__iexact=name)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError("This name already exists in your hospital.")
        return name


class DepartmentForm(_NamedItemForm):
    class Meta:
        model = Department
        fields = ["name", "description"]


class FacilityForm(_NamedItemForm):
    class Meta:
        model = Facility
        fields = ["name", "description"]


class ServicePriceForm(StyledFormMixin, forms.Form):
    name = forms.CharField(label="Service name", max_length=150, widget=forms.TextInput(attrs={"list": "service-names", "placeholder": "e.g. MRI Scan"}))
    category = forms.ChoiceField(choices=MedicalService.Category.choices)
    price = forms.DecimalField(label="Price (₹)", min_value=0, max_digits=10, decimal_places=2)
    description = forms.CharField(required=False, max_length=255)

    def __init__(self, *args, hospital, categories=None, instance=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.hospital, self.instance, self.categories = hospital, instance, categories
        if categories:
            self.fields["category"].choices = [(v, l) for v, l in MedicalService.Category.choices if v in categories]
        if instance and not self.is_bound:
            self.initial = {"name": instance.service.name, "category": instance.service.category,
                            "price": instance.price, "description": instance.description}

    def clean(self):
        data = super().clean()
        name = " ".join((data.get("name") or "").split())
        if not name:
            return data
        data["name"] = name
        self.existing = MedicalService.objects.filter(name__iexact=name).first()
        if self.existing:
            if self.categories and self.existing.category not in self.categories:
                self.add_error("name", f"“{self.existing.name}” already exists as a {self.existing.get_category_display().lower()} service.")
            dup = ServicePrice.objects.filter(hospital=self.hospital, service=self.existing)
            if self.instance:
                dup = dup.exclude(pk=self.instance.pk)
            if dup.exists():
                self.add_error("name", "You already have a price for this service. Edit it instead.")
        return data

    @transaction.atomic
    def save(self):
        d = self.cleaned_data
        service = self.existing or MedicalService.objects.create(name=d["name"], category=d["category"])
        if self.instance:
            obj = self.instance
            obj.service = service
        else:
            obj = ServicePrice(hospital=self.hospital, service=service)
        obj.price, obj.description = d["price"], d.get("description", "")
        obj.save()
        return obj


class AffiliationDetailsForm(StyledFormMixin, forms.Form):
    """Department and consultation fee set by the hospital when approving / updating a doctor."""

    department = forms.ModelChoiceField(queryset=Department.objects.none(), required=False, empty_label="No department")
    consultation_fee = forms.DecimalField(label="Consultation fee (₹)", min_value=0, max_digits=8, decimal_places=2, required=False)

    def __init__(self, *args, hospital, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["department"].queryset = Department.objects.filter(hospital=hospital)
