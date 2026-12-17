import os
import uuid

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Exists, OuterRef, Subquery

from accounts.models import RegistrationStatus
from hospitals.models import OperationalStatus


def doctor_doc_path(instance, filename):
    ext = os.path.splitext(filename)[1].lower()
    return f"doctor_documents/{instance.doctor_id}/{uuid.uuid4().hex}{ext}"


class AffiliationQuerySet(models.QuerySet):
    def visible(self):
        """The ONE rule for what patients may see. An affiliation is shown only when ALL are true:
        the hospital approved the doctor, the hospital has not deactivated the doctor,
        the admin approved the hospital, and the admin has not deactivated the hospital."""
        return self.filter(
            status=RegistrationStatus.APPROVED, operational_status=OperationalStatus.ACTIVE,
            hospital__status=RegistrationStatus.APPROVED, hospital__operational_status=OperationalStatus.ACTIVE,
        )


class DoctorQuerySet(models.QuerySet):
    def public(self):
        """Doctors with at least one visible affiliation (see AffiliationQuerySet.visible)."""
        from reviews.utils import rating_annotations

        aff = Affiliation.objects.visible().filter(doctor=OuterRef("pk"))
        fee = aff.filter(consultation_fee__isnull=False).order_by("consultation_fee")
        return (
            self.filter(Exists(aff))
            .annotate(min_fee=Subquery(fee.values("consultation_fee")[:1]))
            .annotate(**rating_annotations("doctor"))
        )


class DoctorProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="doctor_profile")
    qualifications = models.CharField(max_length=255)
    specialization = models.CharField(max_length=120, db_index=True)
    experience_years = models.PositiveSmallIntegerField(validators=[MaxValueValidator(70)])
    treatments = models.TextField(help_text="Treatments and procedures offered.")
    bio = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = DoctorQuerySet.as_manager()

    class Meta:
        ordering = ["user__full_name"]

    def __str__(self):
        return f"Dr. {self.user.full_name}"

    @property
    def name(self):
        return self.user.full_name

    @property
    def status(self):
        """Account status derived from affiliations: approved by any hospital => APPROVED."""
        statuses = {a.status for a in self.affiliations.all()}
        if RegistrationStatus.APPROVED in statuses:
            return RegistrationStatus.APPROVED
        if RegistrationStatus.PENDING in statuses:
            return RegistrationStatus.PENDING
        return RegistrationStatus.REJECTED

    @property
    def approved_affiliations(self):
        """Affiliations patients can see (same rule as AffiliationQuerySet.visible)."""
        return [a for a in self.affiliations.all()
                if a.status == RegistrationStatus.APPROVED and a.operational_status == OperationalStatus.ACTIVE
                and a.hospital.is_listed]


class Affiliation(models.Model):
    """A doctor's registration request to one hospital. The *hospital* approves or rejects it."""

    doctor = models.ForeignKey(DoctorProfile, on_delete=models.CASCADE, related_name="affiliations")
    hospital = models.ForeignKey("hospitals.HospitalProfile", on_delete=models.CASCADE, related_name="affiliations")
    department = models.ForeignKey("hospitals.Department", null=True, blank=True, on_delete=models.SET_NULL, related_name="affiliations")
    status = models.CharField(max_length=10, choices=RegistrationStatus.choices, default=RegistrationStatus.PENDING, db_index=True)
    rejection_reason = models.TextField(blank=True)
    consultation_fee = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    # Hospital-controlled visibility of this doctor at this hospital. Separate from `status` (approval).
    operational_status = models.CharField(max_length=12, choices=OperationalStatus.choices, default=OperationalStatus.ACTIVE, db_index=True)
    operational_changed_at = models.DateTimeField(null=True, blank=True)
    operational_changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    applied_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="decided_affiliations")

    objects = AffiliationQuerySet.as_manager()

    class Meta:
        ordering = ["-applied_at"]
        constraints = [models.UniqueConstraint(fields=["doctor", "hospital"], name="uniq_doctor_hospital")]

    def __str__(self):
        return f"{self.doctor} @ {self.hospital} [{self.status}]"


class DoctorDocument(models.Model):
    doctor = models.ForeignKey(DoctorProfile, on_delete=models.CASCADE, related_name="documents")
    file = models.FileField(upload_to=doctor_doc_path)
    original_name = models.CharField(max_length=255)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.original_name
