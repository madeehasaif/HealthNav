"""E-mail notifications that accompany the existing in-dashboard notifications (accounts.utils.notify).

Rules implemented here (all callers get them for free):
  * e-mail is queued with transaction.on_commit, so it is sent only after the database change succeeded
    (outside a transaction it is sent immediately);
  * demo accounts (User.is_demo) never get a real e-mail; the attempt is recorded as SKIPPED_DEMO;
  * a failure to send never raises: it is logged and stored in EmailLog (status FAILED + error text);
  * each event has a unique dedupe key, so the same event is never e-mailed twice;
  * links are built from settings.SITE_URL + Django's reverse(), never hard-coded.
Bodies are plain ASCII text so they also print cleanly with the console backend on Windows.
"""
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.urls import reverse

from .models import EmailLog

logger = logging.getLogger("healthnav.email")

SIGNOFF = "Regards,\nHealthNav Team"


def site_url():
    return settings.SITE_URL.rstrip("/")


def absolute_url(url_name, *args, **kwargs):
    """Public link for a URL name, e.g. absolute_url('hospital:login') -> https://example.com/hospital/login/"""
    return site_url() + reverse(url_name, args=args or None, kwargs=kwargs or None)


def _deliver(user, event, subject, body, dedupe_key):
    if dedupe_key:
        log, created = EmailLog.objects.get_or_create(
            dedupe_key=dedupe_key,
            defaults=dict(event=event, user=user, recipient=user.email, subject=subject[:255]),
        )
        if not created:
            return  # this event was already handled: never send twice
    else:
        log = EmailLog.objects.create(event=event, user=user, recipient=user.email, subject=subject[:255])
    if user.is_demo:
        log.status = EmailLog.Status.SKIPPED_DEMO
        log.save(update_fields=["status"])
        return
    try:
        sent = send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=False)
        if sent:
            log.status = EmailLog.Status.SENT
        else:
            log.status, log.error = EmailLog.Status.FAILED, "The e-mail backend reported 0 messages sent."
    except Exception as exc:  # noqa: BLE001 - e-mail problems must never break the user's action
        log.status, log.error = EmailLog.Status.FAILED, f"{type(exc).__name__}: {exc}"[:2000]
        logger.error("E-mail '%s' to %s failed: %s", event, user.email, exc, exc_info=True)
    log.save(update_fields=["status", "error"])


def send_event_email(user, event, subject, body, dedupe_key=None, after_commit=True):
    """Send (or skip / log) one e-mail. Never raises."""

    def run():
        try:
            _deliver(user, event, subject, body, dedupe_key)
        except Exception:  # noqa: BLE001
            logger.exception("E-mail '%s' could not be processed", event)

    if after_commit:
        transaction.on_commit(run)
    else:
        run()


def _stamp(dt):
    return dt.isoformat() if dt else "none"


# ------------------------------------------------------------------ hospital events
def hospital_registered(hospital):
    body = (
        "Dear Hospital Team,\n\n"
        "Thank you for registering with HealthNav.\n\n"
        "Your registration request has been successfully received and is currently waiting for the administrator "
        "to verify your hospital credentials.\n\n"
        "Once your registration is approved, you will receive another email with instructions to access your "
        f"hospital dashboard.\n\nThank you for your patience.\n\n{SIGNOFF}\n"
    )
    send_event_email(hospital.user, "hospital_registered", "Thank You for Registering with HealthNav", body,
                     f"hospital_registered:{hospital.pk}")


def hospital_approved(hospital):
    body = (
        "Dear Hospital Team,\n\n"
        f"Good news! The registration of {hospital.name} has been approved by the HealthNav administrator.\n\n"
        "Your hospital dashboard is now available. Log in with your own email and password here:\n"
        f"{absolute_url('hospital:login')}\n\n{SIGNOFF}\n"
    )
    send_event_email(hospital.user, "hospital_approved", "Your HealthNav Hospital Registration Has Been Approved", body,
                     f"hospital_approved:{hospital.pk}:{_stamp(hospital.reviewed_at)}")


def hospital_rejected(hospital):
    reason = f"Reason provided by the administrator:\n{hospital.rejection_reason}\n\n" if hospital.rejection_reason else ""
    body = (
        "Dear Hospital Team,\n\n"
        f"We are sorry to inform you that the registration of {hospital.name} was not approved by the HealthNav "
        f"administrator.\n\n{reason}"
        "You can log in to see the details, correct your information and resubmit your registration:\n"
        f"{absolute_url('hospital:login')}\n\n{SIGNOFF}\n"
    )
    send_event_email(hospital.user, "hospital_rejected", "Your HealthNav Hospital Registration Was Not Approved", body,
                     f"hospital_rejected:{hospital.pk}:{_stamp(hospital.reviewed_at)}")


def hospital_deactivated(hospital):
    body = (
        "Dear Hospital Team,\n\n"
        f"The HealthNav administrator has deactivated the account of {hospital.name}.\n\n"
        "While your hospital is deactivated, it cannot be discovered by patients and cannot be selected for new "
        "doctor affiliations. You also cannot approve or reject doctor affiliation requests until it is reactivated. "
        "None of your data has been deleted.\n\n"
        f"If you believe this is a mistake, please contact the HealthNav administrator.\n\n{SIGNOFF}\n"
    )
    send_event_email(hospital.user, "hospital_deactivated", "Your HealthNav Hospital Account Has Been Deactivated", body,
                     f"hospital_deactivated:{hospital.pk}:{_stamp(hospital.operational_changed_at)}")


def hospital_reactivated(hospital):
    body = (
        "Dear Hospital Team,\n\n"
        f"The account of {hospital.name} has been reactivated by the HealthNav administrator. "
        "Your hospital is visible to patients again and you can process doctor affiliation requests.\n\n"
        f"Log in here:\n{absolute_url('hospital:login')}\n\n{SIGNOFF}\n"
    )
    send_event_email(hospital.user, "hospital_reactivated", "Your HealthNav Hospital Account Has Been Reactivated", body,
                     f"hospital_reactivated:{hospital.pk}:{_stamp(hospital.operational_changed_at)}")


# ------------------------------------------------------------------ doctor events
def doctor_registered(affiliation):
    body = (
        "Dear Doctor,\n\n"
        "Thank you for registering with HealthNav.\n\n"
        "Your registration and hospital affiliation request have been successfully received.\n\n"
        "Your selected hospital is now required to review your credentials and approve your affiliation.\n\n"
        f"You will receive an email once the hospital makes its decision.\n\nThank you for your patience.\n\n{SIGNOFF}\n"
    )
    send_event_email(affiliation.doctor.user, "doctor_registered", "Your HealthNav Doctor Registration Has Been Received", body,
                     f"doctor_registered:{affiliation.pk}")


def affiliation_approved(aff):
    body = (
        "Dear Doctor,\n\n"
        f"{aff.hospital.name} has approved your affiliation request on HealthNav.\n\n"
        f"Log in with your own email and password here:\n{absolute_url('doctor:login')}\n\n{SIGNOFF}\n"
    )
    send_event_email(aff.doctor.user, "affiliation_approved", "Your HealthNav Affiliation Has Been Approved", body,
                     f"affiliation_approved:{aff.pk}:{_stamp(aff.decided_at)}")


def affiliation_rejected(aff):
    reason = f"Reason provided by the hospital:\n{aff.rejection_reason}\n\n" if aff.rejection_reason else ""
    body = (
        "Dear Doctor,\n\n"
        f"{aff.hospital.name} has rejected your affiliation request on HealthNav.\n\n{reason}"
        f"You can log in to see the details:\n{absolute_url('doctor:login')}\n\n{SIGNOFF}\n"
    )
    send_event_email(aff.doctor.user, "affiliation_rejected", "Your HealthNav Affiliation Request Was Not Approved", body,
                     f"affiliation_rejected:{aff.pk}:{_stamp(aff.decided_at)}")


def affiliation_deactivated(aff):
    body = (
        "Dear Doctor,\n\n"
        f"{aff.hospital.name} has deactivated your affiliation on HealthNav.\n\n"
        f"You will no longer appear as an active affiliated doctor for {aff.hospital.name}. "
        f"Your account and records have not been deleted.\n\n{SIGNOFF}\n"
    )
    send_event_email(aff.doctor.user, "affiliation_deactivated", "Your HealthNav Affiliation Has Been Deactivated", body,
                     f"affiliation_deactivated:{aff.pk}:{_stamp(aff.operational_changed_at)}")


def affiliation_reactivated(aff):
    body = (
        "Dear Doctor,\n\n"
        f"{aff.hospital.name} has reactivated your affiliation on HealthNav.\n\n"
        f"Log in here:\n{absolute_url('doctor:login')}\n\n{SIGNOFF}\n"
    )
    send_event_email(aff.doctor.user, "affiliation_reactivated", "Your HealthNav Affiliation Has Been Reactivated", body,
                     f"affiliation_reactivated:{aff.pk}:{_stamp(aff.operational_changed_at)}")
