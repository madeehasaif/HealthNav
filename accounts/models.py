from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.core.exceptions import ObjectDoesNotExist
from django.db import models
from django.urls import reverse
from django.utils import timezone


class RegistrationStatus(models.TextChoices):
    """Used for hospital registrations and doctor-hospital affiliations."""

    PENDING = "PENDING", "Pending"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create(self, email, password, **extra):
        if not email:
            raise ValueError("An email address is required.")
        user = self.model(email=self.normalize_email(email).strip().lower(), **extra)
        user.set_password(password)  # Django hashes the password (PBKDF2)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("role", User.Role.PATIENT)
        return self._create(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.update(role=User.Role.ADMIN, is_staff=True, is_superuser=True)
        return self._create(email, password, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    """One user table for all four portals; `role` decides what a user may access."""

    class Role(models.TextChoices):
        PATIENT = "PATIENT", "Patient"
        DOCTOR = "DOCTOR", "Doctor"
        HOSPITAL = "HOSPITAL", "Hospital"
        ADMIN = "ADMIN", "Administrator"

    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=20, blank=True)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.PATIENT, db_index=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)
    # True only for the fictional accounts created by `seed_demo`. Demo accounts never receive real e-mail
    # (their addresses do not exist); their in-dashboard notifications are unaffected.
    is_demo = models.BooleanField(default=False)

    objects = UserManager()
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        ordering = ["-date_joined"]

    def __str__(self):
        return f"{self.full_name} <{self.email}>"

    def get_full_name(self):
        return self.full_name

    def get_short_name(self):
        return self.full_name.split(" ")[0] if self.full_name else self.email

    def _related(self, name):
        try:
            return getattr(self, name)
        except ObjectDoesNotExist:
            return None

    @property
    def dashboard_ready(self):
        """True when this user may open the full dashboard (approved where approval is needed)."""
        if self.role in (self.Role.PATIENT, self.Role.ADMIN):
            return True
        if self.role == self.Role.HOSPITAL:
            profile = self._related("hospital_profile")
            return bool(profile and profile.status == RegistrationStatus.APPROVED)
        if self.role == self.Role.DOCTOR:
            profile = self._related("doctor_profile")
            return bool(profile and profile.status == RegistrationStatus.APPROVED)
        return False

    @property
    def home_url(self):
        if self.role == self.Role.PATIENT:
            return reverse("patient:dashboard")
        if self.role == self.Role.ADMIN:
            return reverse("adminportal:dashboard")
        if self.role == self.Role.HOSPITAL:
            return reverse("hospital:dashboard" if self.dashboard_ready else "hospital:status")
        return reverse("doctor:dashboard" if self.dashboard_ready else "doctor:status")

    @property
    def unread_notifications(self):
        return self.notifications.filter(is_read=False).count()


class Notification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    message = models.CharField(max_length=255)
    link = models.CharField(max_length=255, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user_id}: {self.message}"


class ApprovalLog(models.Model):
    """Audit trail of every approval / rejection decision (stored in MySQL)."""

    class Action(models.TextChoices):
        SUBMITTED = "SUBMITTED", "Submitted"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        RESUBMITTED = "RESUBMITTED", "Resubmitted"

    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="approval_actions")
    action = models.CharField(max_length=12, choices=Action.choices)
    target_type = models.CharField(max_length=20)  # "HOSPITAL" or "DOCTOR_AFFILIATION"
    target_id = models.PositiveBigIntegerField()
    target_label = models.CharField(max_length=255)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.action} {self.target_type}#{self.target_id}"


class EmailLog(models.Model):
    """One row per e-mail HealthNav tried (or deliberately chose not) to send.

    It is the diagnostic trail for failures (status FAILED + the error text) and the guard against
    duplicates (`dedupe_key` is unique, so the same event can never be e-mailed twice).
    """

    class Status(models.TextChoices):
        SENT = "SENT", "Sent"
        FAILED = "FAILED", "Failed"
        SKIPPED_DEMO = "SKIPPED_DEMO", "Skipped (demo account)"

    event = models.CharField(max_length=60, db_index=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="email_logs")
    recipient = models.EmailField(blank=True)
    subject = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.FAILED, db_index=True)
    error = models.TextField(blank=True)
    dedupe_key = models.CharField(max_length=191, unique=True, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.event} -> {self.recipient} [{self.status}]"
