import os
import uuid

from django.conf import settings
from django.db import models

from accounts.models import RegistrationStatus


def hospital_doc_path(instance, filename):
    ext = os.path.splitext(filename)[1].lower()
    # Random file name: the user-supplied name is never used on disk.
    return f"hospital_documents/{instance.hospital_id}/{uuid.uuid4().hex}{ext}"


class OperationalStatus(models.TextChoices):
    """Visibility switch, deliberately separate from the approval status (APPROVED/PENDING/REJECTED)."""

    ACTIVE = "ACTIVE", "Active"
    DEACTIVATED = "DEACTIVATED", "Deactivated"


class HospitalQuerySet(models.QuerySet):
    def listed(self):
        """Hospitals patients may see: approved by the admin AND not deactivated."""
        return self.filter(status=RegistrationStatus.APPROVED, operational_status=OperationalStatus.ACTIVE)

    def public(self):
        """Listed hospitals with rating annotations (what patients may see)."""
        from reviews.utils import rating_annotations

        return self.listed().annotate(**rating_annotations("hospital"))


class HospitalProfile(models.Model):
    """A hospital's profile *and* its registration request (status workflow)."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="hospital_profile")
    name = models.CharField(max_length=200)
    address = models.TextField()
    city = models.CharField(max_length=100, db_index=True)
    state = models.CharField(max_length=100)
    phone = models.CharField(max_length=20)
    license_number = models.CharField("registration / license number", max_length=60, unique=True)
    credentials = models.TextField(help_text="Accreditations, certifications and other credentials.")
    description = models.TextField(blank=True)
    emergency_services = models.BooleanField("24x7 emergency services", default=False)

    status = models.CharField(max_length=10, choices=RegistrationStatus.choices, default=RegistrationStatus.PENDING, db_index=True)
    rejection_reason = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="reviewed_hospitals")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    # Admin-controlled visibility. Deactivating a hospital never touches `status` or deletes anything.
    operational_status = models.CharField(max_length=12, choices=OperationalStatus.choices, default=OperationalStatus.ACTIVE, db_index=True)
    operational_changed_at = models.DateTimeField(null=True, blank=True)
    operational_changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    submitted_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = HospitalQuerySet.as_manager()

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def email(self):
        return self.user.email

    @property
    def is_approved(self):
        return self.status == RegistrationStatus.APPROVED

    @property
    def is_listed(self):
        """True when patients can see this hospital."""
        return self.status == RegistrationStatus.APPROVED and self.operational_status == OperationalStatus.ACTIVE


class HospitalDocument(models.Model):
    hospital = models.ForeignKey(HospitalProfile, on_delete=models.CASCADE, related_name="documents")
    file = models.FileField(upload_to=hospital_doc_path)
    original_name = models.CharField(max_length=255)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.original_name


class Department(models.Model):
    hospital = models.ForeignKey(HospitalProfile, on_delete=models.CASCADE, related_name="departments")
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["hospital", "name"], name="uniq_department_per_hospital")]

    def __str__(self):
        return f"{self.name} ({self.hospital.name})"


class Facility(models.Model):
    hospital = models.ForeignKey(HospitalProfile, on_delete=models.CASCADE, related_name="facilities")
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "facilities"
        constraints = [models.UniqueConstraint(fields=["hospital", "name"], name="uniq_facility_per_hospital")]

    def __str__(self):
        return f"{self.name} ({self.hospital.name})"
