from django.core.validators import MinValueValidator
from django.db import models


class MedicalService(models.Model):
    """Shared catalogue of service names so prices can be compared across hospitals."""

    class Category(models.TextChoices):
        CONSULTATION = "CONSULTATION", "Consultation"
        DIAGNOSTIC = "DIAGNOSTIC", "Diagnostic test"
        SCAN = "SCAN", "Scan / imaging"
        PROCEDURE = "PROCEDURE", "Procedure / treatment"
        OTHER = "OTHER", "Other"

    name = models.CharField(max_length=150, unique=True)
    category = models.CharField(max_length=12, choices=Category.choices, default=Category.OTHER, db_index=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


TEST_CATEGORIES = (MedicalService.Category.DIAGNOSTIC, MedicalService.Category.SCAN)


class ServicePrice(models.Model):
    hospital = models.ForeignKey("hospitals.HospitalProfile", on_delete=models.CASCADE, related_name="service_prices")
    service = models.ForeignKey(MedicalService, on_delete=models.CASCADE, related_name="prices")
    price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    description = models.CharField(max_length=255, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["service__category", "service__name"]
        constraints = [models.UniqueConstraint(fields=["hospital", "service"], name="uniq_price_per_hospital_service")]

    def __str__(self):
        return f"{self.service.name} @ {self.hospital.name}: {self.price}"
