from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q


class Review(models.Model):
    """A patient's rating (1-5) and optional comment for ONE hospital or ONE doctor."""

    patient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews")
    hospital = models.ForeignKey("hospitals.HospitalProfile", null=True, blank=True, on_delete=models.CASCADE, related_name="reviews")
    doctor = models.ForeignKey("doctors.DoctorProfile", null=True, blank=True, on_delete=models.CASCADE, related_name="reviews")
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField(blank=True, max_length=1000)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Moderation
    is_reported = models.BooleanField(default=False, db_index=True)
    report_reason = models.CharField(max_length=255, blank=True)
    reported_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="reported_reviews")
    is_hidden = models.BooleanField(default=False, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(Q(hospital__isnull=False, doctor__isnull=True) | Q(hospital__isnull=True, doctor__isnull=False)),
                name="review_targets_exactly_one",
            ),
            models.CheckConstraint(condition=Q(rating__gte=1, rating__lte=5), name="review_rating_1_to_5"),
            # NULLs never collide in MySQL, so these only restrict real (patient, target) pairs.
            models.UniqueConstraint(fields=["patient", "hospital"], name="one_review_per_patient_hospital"),
            models.UniqueConstraint(fields=["patient", "doctor"], name="one_review_per_patient_doctor"),
        ]

    def __str__(self):
        target = self.hospital or self.doctor
        return f"{self.rating}/5 for {target} by {self.patient_id}"

    @property
    def target_name(self):
        return self.hospital.name if self.hospital_id else f"Dr. {self.doctor.name}"
