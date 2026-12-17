"""Tests for: e-mail notifications, forgot/reset password (4 portals), deactivated-hospital restrictions.

Run with:  python manage.py test core.tests_email_reset
E-mails are captured in django.core.mail.outbox (Django swaps in the in-memory backend while testing).
Because e-mails are sent after the transaction commits, requests that trigger them are wrapped in
`self.captureOnCommitCallbacks(execute=True)` (TestCase never really commits).
"""
import re
from unittest import mock

from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from accounts.models import EmailLog, Notification, User
from accounts.models import RegistrationStatus as S
from doctors.models import Affiliation
from hospitals.models import HospitalProfile
from hospitals.models import OperationalStatus as Op

from .tests import PDF, PW, BaseCase, pdf

SITE = "https://healthnav.example.org"
DEMO_PW = "HealthNav@2026"


def demo_login(portal, email):
    c = Client()
    assert c.post(reverse(f"{portal}:login"), {"email": email, "password": DEMO_PW}).status_code == 302
    return c


@override_settings(SITE_URL=SITE)
class EmailNotifications(BaseCase):
    def setUp(self):
        self.admin_user = self.make_admin()
        self.admin = Client()
        self.login(self.admin, "adminportal", "admin@test.com")

    def post(self, client, url, data=None):
        with self.captureOnCommitCallbacks(execute=True):
            return client.post(url, data or {})

    def make_real_hospital(self, n=1):
        c, _ = self.register_hospital(n)
        return c, HospitalProfile.objects.get(user__email=f"h{n}@test.com")

    def make_approved_hospital_with_doctor(self, approve_doctor=False):
        hc, h = self.make_real_hospital()
        self.approve_hospital(h)
        dc, _ = self.register_doctor(h.pk)
        aff = Affiliation.objects.get()
        if approve_doctor:
            aff.status = S.APPROVED
            aff.save()
        return hc, dc, h, aff

    # ---- hospital
    def test_hospital_registration_email(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.register_hospital()
        self.assertEqual(len(mail.outbox), 1)
        m = mail.outbox[0]
        self.assertEqual(m.to, ["h1@test.com"])
        self.assertEqual(m.subject, "Thank You for Registering with HealthNav")
        self.assertIn("waiting for the administrator", m.body)
        self.assertNotIn(PW, m.body)

    def test_hospital_approval_email_and_notification(self):
        _, h = self.make_real_hospital()
        mail.outbox.clear()
        self.post(self.admin, reverse("adminportal:hospital_approve", args=[h.pk]))
        self.assertEqual(len(mail.outbox), 1)
        m = mail.outbox[0]
        self.assertEqual(m.to, ["h1@test.com"])
        self.assertIn(f"{SITE}{reverse('hospital:login')}", m.body)
        self.assertTrue(Notification.objects.filter(user=h.user, message__icontains="approved").exists())  # in-dashboard kept

    def test_hospital_rejection_email_includes_reason(self):
        _, h = self.make_real_hospital()
        mail.outbox.clear()
        self.post(self.admin, reverse("adminportal:hospital_reject", args=[h.pk]), {"reason": "License copy unreadable"})
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("License copy unreadable", mail.outbox[0].body)
        self.assertTrue(Notification.objects.filter(user=h.user, message__icontains="rejected").exists())

    def test_hospital_deactivation_and_reactivation_emails(self):
        _, h = self.make_real_hospital()
        self.approve_hospital(h)
        mail.outbox.clear()
        self.post(self.admin, reverse("adminportal:hospital_deactivate", args=[h.pk]))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("cannot be discovered by patients", mail.outbox[0].body)
        self.assertIn("new doctor affiliations", mail.outbox[0].body)
        self.post(self.admin, reverse("adminportal:hospital_reactivate", args=[h.pk]))
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn(f"{SITE}{reverse('hospital:login')}", mail.outbox[1].body)
        self.assertEqual(Notification.objects.filter(user=h.user).count(), 2)

    def test_repeated_submit_sends_no_duplicate_email(self):
        _, h = self.make_real_hospital()
        mail.outbox.clear()
        url = reverse("adminportal:hospital_approve", args=[h.pk])
        self.post(self.admin, url)
        self.post(self.admin, url)  # refresh / double click
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(EmailLog.objects.filter(event="hospital_approved").count(), 1)

    def test_deactivating_already_deactivated_hospital_sends_nothing(self):
        _, h = self.make_real_hospital()
        self.approve_hospital(h)
        self.post(self.admin, reverse("adminportal:hospital_deactivate", args=[h.pk]))
        mail.outbox.clear()
        self.post(self.admin, reverse("adminportal:hospital_deactivate", args=[h.pk]))
        self.assertEqual(len(mail.outbox), 0)

    # ---- doctor
    def test_doctor_registration_email(self):
        _, h = self.make_real_hospital()
        self.approve_hospital(h)
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            self.register_doctor(h.pk)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["d1@test.com"])
        self.assertEqual(mail.outbox[0].subject, "Your HealthNav Doctor Registration Has Been Received")

    def test_affiliation_approval_email(self):
        hc, dc, h, aff = self.make_approved_hospital_with_doctor()
        mail.outbox.clear()
        r = self.post(hc, reverse("hospital:affiliation_approve", args=[aff.pk]), {"department": "", "consultation_fee": "300"})
        aff.refresh_from_db()
        self.assertEqual(aff.status, S.APPROVED)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["d1@test.com"])
        self.assertIn(f"{SITE}{reverse('doctor:login')}", mail.outbox[0].body)
        self.assertTrue(Notification.objects.filter(user=aff.doctor.user, message__icontains="approved").exists())

    def test_affiliation_rejection_email_includes_reason(self):
        hc, dc, h, aff = self.make_approved_hospital_with_doctor()
        mail.outbox.clear()
        self.post(hc, reverse("hospital:affiliation_reject", args=[aff.pk]), {"reason": "Degree certificate missing"})
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Degree certificate missing", mail.outbox[0].body)

    def test_affiliation_deactivation_and_reactivation_emails(self):
        hc, dc, h, aff = self.make_approved_hospital_with_doctor(approve_doctor=True)
        mail.outbox.clear()
        self.post(hc, reverse("hospital:doctor_deactivate", args=[aff.pk]))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("no longer appear as an active affiliated doctor", mail.outbox[0].body)
        self.post(hc, reverse("hospital:doctor_reactivate", args=[aff.pk]))
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn(f"{SITE}{reverse('doctor:login')}", mail.outbox[1].body)
        self.post(hc, reverse("hospital:doctor_reactivate", args=[aff.pk]))  # unchanged status -> nothing
        self.assertEqual(len(mail.outbox), 2)

    # ---- reliability
    @override_settings(EMAIL_BACKEND="accounts.tests_support_backend.FailingBackend")
    def test_email_failure_does_not_undo_database_change(self):
        _, h = self.make_real_hospital()
        self.post(self.admin, reverse("adminportal:hospital_approve", args=[h.pk]))
        h.refresh_from_db()
        self.assertEqual(h.status, S.APPROVED)
        log = EmailLog.objects.get(event="hospital_approved")
        self.assertEqual(log.status, EmailLog.Status.FAILED)
        self.assertIn("RuntimeError", log.error)
        self.assertTrue(Notification.objects.filter(user=h.user, message__icontains="approved").exists())

    def test_email_sent_only_after_commit(self):
        _, h = self.make_real_hospital()
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=False) as callbacks:
            self.admin.post(reverse("adminportal:hospital_approve", args=[h.pk]))
        self.assertEqual(len(mail.outbox), 0)  # queued, not yet sent
        self.assertEqual(len(callbacks), 1)

    # ---- demo accounts
    def test_demo_accounts_get_notifications_but_no_email(self):
        call_command("seed_demo", verbosity=0)
        self.assertTrue(User.objects.get(email="lakeview@healthnav.demo").is_demo)
        self.assertFalse(self.admin_user.is_demo)
        lake = HospitalProfile.objects.get(name__startswith="Lakeview")
        mail.outbox.clear()
        demo_admin = demo_login("adminportal", "admin@healthnav.demo")
        self.post(demo_admin, reverse("adminportal:hospital_approve", args=[lake.pk]))
        lake.refresh_from_db()
        self.assertEqual(lake.status, S.APPROVED)
        self.assertEqual(len(mail.outbox), 0)
        self.assertTrue(Notification.objects.filter(user=lake.user, message__icontains="approved").exists())
        self.assertEqual(EmailLog.objects.get(event="hospital_approved").status, EmailLog.Status.SKIPPED_DEMO)

    def test_real_account_on_lookalike_domain_is_not_demo(self):
        u = User.objects.create_user("someone@demo.example.com", PW, full_name="Real")
        self.assertFalse(u.is_demo)

    def test_site_url_is_configurable(self):
        _, h = self.make_real_hospital()
        mail.outbox.clear()
        with override_settings(SITE_URL="https://other.example.net/"):
            self.post(self.admin, reverse("adminportal:hospital_approve", args=[h.pk]))
        self.assertIn("https://other.example.net/hospital/login/", mail.outbox[0].body)


@override_settings(SITE_URL=SITE)
class ForgotPassword(BaseCase):
    PORTALS = {  # portal namespace -> (email, create function)
        "patient": "p@test.com", "doctor": "d1@test.com", "hospital": "h1@test.com", "adminportal": "admin@test.com",
    }

    def setUp(self):
        self.make_admin()
        self.register_hospital()                      # h1@test.com (pending)
        self.h = self.approve_hospital(HospitalProfile.objects.get())
        self.register_doctor(self.h.pk)               # d1@test.com (pending affiliation)
        User.objects.create_user("p@test.com", PW, full_name="Pat")  # patient
        self.h.status = S.PENDING                     # keep the hospital pending: reset must work for any status
        self.h.save()

    def request_reset(self, portal, email):
        mail.outbox.clear()
        return self.client.post(reverse(f"{portal}:password_reset"), {"email": email})

    def link_from_mail(self):
        return re.search(r"https?://\S+", mail.outbox[0].body).group(0)

    def test_login_pages_have_forgot_link(self):
        for portal in self.PORTALS:
            r = self.client.get(reverse(f"{portal}:login"))
            self.assertContains(r, "Forgot Password?")
            self.assertContains(r, reverse(f"{portal}:password_reset"))

    def test_full_reset_flow_for_all_four_portals(self):
        for portal, email in self.PORTALS.items():
            c = Client()
            mail.outbox.clear()
            r = c.post(reverse(f"{portal}:password_reset"), {"email": email})
            self.assertRedirects(r, reverse(f"{portal}:password_reset_done"))
            self.assertEqual(len(mail.outbox), 1, portal)
            m = mail.outbox[0]
            self.assertEqual(m.to, [email])
            self.assertNotIn(PW, m.body)
            link = re.search(r"https?://\S+", m.body).group(0)
            self.assertTrue(link.startswith(f"{SITE}/{'admin-portal' if portal == 'adminportal' else portal}/reset-password/"), link)
            r = c.get(link[len(SITE):], follow=True)
            self.assertContains(r, "Choose a new password")
            set_url = r.redirect_chain[-1][0]
            r = c.post(set_url, {"new_password1": "Brand-New#Pass99", "new_password2": "Brand-New#Pass99"})
            self.assertRedirects(r, reverse(f"{portal}:password_reset_complete"))
            self.assertNotIn("_auth_user_id", c.session)  # not logged in automatically
            self.assertTrue(User.objects.get(email=email).check_password("Brand-New#Pass99"))
            self.assertEqual(c.post(reverse(f"{portal}:login"), {"email": email, "password": "Brand-New#Pass99"}).status_code, 302)

    def test_unknown_email_gives_same_response_and_sends_nothing(self):
        known = self.request_reset("patient", "p@test.com")
        known_body = self.client.get(known["Location"]).content
        unknown = self.request_reset("patient", "nobody@test.com")
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(known["Location"], unknown["Location"])
        self.assertEqual(self.client.get(unknown["Location"]).content, known_body)

    def test_email_of_other_portal_gets_nothing(self):
        self.request_reset("patient", "d1@test.com")  # a doctor's email on the patient portal
        self.assertEqual(len(mail.outbox), 0)

    def test_token_cannot_be_used_in_another_portal(self):
        user = User.objects.get(email="d1@test.com")
        uid, token = urlsafe_base64_encode(force_bytes(user.pk)), default_token_generator.make_token(user)
        r = self.client.get(reverse("patient:password_reset_confirm", args=[uid, token]))
        self.assertContains(r, "invalid or has expired")

    def test_token_cannot_be_reused(self):
        self.request_reset("patient", "p@test.com")
        path = self.link_from_mail()[len(SITE):]
        c = Client()
        r = c.get(path, follow=True)
        c.post(r.redirect_chain[-1][0], {"new_password1": "Brand-New#Pass99", "new_password2": "Brand-New#Pass99"})
        r2 = Client().get(path, follow=True)
        self.assertContains(r2, "invalid or has expired")

    def test_expired_token_rejected(self):
        user = User.objects.get(email="p@test.com")
        uid, token = urlsafe_base64_encode(force_bytes(user.pk)), default_token_generator.make_token(user)
        with override_settings(PASSWORD_RESET_TIMEOUT=-1):
            r = self.client.get(reverse("patient:password_reset_confirm", args=[uid, token]), follow=True)
        self.assertContains(r, "invalid or has expired")

    def test_mismatched_and_weak_passwords_rejected(self):
        self.request_reset("patient", "p@test.com")
        c = Client()
        r = c.get(self.link_from_mail()[len(SITE):], follow=True)
        url = r.redirect_chain[-1][0]
        r = c.post(url, {"new_password1": "Brand-New#Pass99", "new_password2": "Different#Pass99"})
        self.assertEqual(r.status_code, 200)
        r = c.post(url, {"new_password1": "12345678", "new_password2": "12345678"})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(User.objects.get(email="p@test.com").check_password(PW))  # unchanged

    def test_reset_does_not_change_account_status(self):
        # h1 (pending), h2 (rejected), h3 (approved but deactivated), d1 (pending doctor affiliation)
        self.register_hospital(2)
        self.register_hospital(3)
        h2 = HospitalProfile.objects.get(user__email="h2@test.com")
        h2.status, h2.rejection_reason = S.REJECTED, "bad"
        h2.save()
        h3 = HospitalProfile.objects.get(user__email="h3@test.com")
        h3.status, h3.operational_status = S.APPROVED, Op.DEACTIVATED
        h3.save()
        aff = Affiliation.objects.get()
        h1 = HospitalProfile.objects.get(user__email="h1@test.com")

        def snapshot():
            for o in (h1, h2, h3, aff):
                o.refresh_from_db()
            return [(o.status, getattr(o, "operational_status", None)) for o in (h1, h2, h3, aff)]

        before = snapshot()
        for portal, email in (("hospital", "h1@test.com"), ("hospital", "h2@test.com"), ("hospital", "h3@test.com"), ("doctor", "d1@test.com")):
            self.request_reset(portal, email)
            c = Client()
            r = c.get(self.link_from_mail()[len(SITE):], follow=True)
            c.post(r.redirect_chain[-1][0], {"new_password1": "Brand-New#Pass99", "new_password2": "Brand-New#Pass99"})
            self.assertTrue(User.objects.get(email=email).check_password("Brand-New#Pass99"))
        self.assertEqual(before, snapshot())
        self.assertEqual(before[0][0], S.PENDING)

    def test_demo_accounts_get_no_email_and_keep_password(self):
        call_command("seed_demo", verbosity=0)
        for portal, email in (("patient", "patient@healthnav.demo"), ("hospital", "hospital@healthnav.demo"),
                              ("doctor", "arjun@healthnav.demo"), ("adminportal", "admin@healthnav.demo")):
            self.request_reset(portal, email)
            self.assertEqual(len(mail.outbox), 0, email)
            user = User.objects.get(email=email)
            uid, token = urlsafe_base64_encode(force_bytes(user.pk)), default_token_generator.make_token(user)
            r = self.client.get(reverse(f"{portal}:password_reset_confirm", args=[uid, token]), follow=True)
            self.assertContains(r, "invalid or has expired")  # even a valid token does not work for demo users
            self.assertTrue(user.check_password(DEMO_PW))

    @override_settings(EMAIL_BACKEND="accounts.tests_support_backend.FailingBackend")
    def test_mail_failure_does_not_reveal_anything(self):
        r = self.request_reset("patient", "p@test.com")
        self.assertRedirects(r, reverse("patient:password_reset_done"))
        self.assertEqual(EmailLog.objects.get(event="password_reset").status, EmailLog.Status.FAILED)

    def test_csrf_enforced(self):
        c = Client(enforce_csrf_checks=True)
        r = c.post(reverse("patient:password_reset"), {"email": "p@test.com"})
        self.assertEqual(r.status_code, 403)


class DeactivatedHospitalRestrictions(BaseCase):
    def setUp(self):
        self.make_admin()
        self.admin = Client()
        self.login(self.admin, "adminportal", "admin@test.com")
        self.hc, _ = self.register_hospital()
        self.h = self.approve_hospital(HospitalProfile.objects.get())
        self.register_doctor(self.h.pk, 1)
        self.register_doctor(self.h.pk, 2)
        self.a1, self.a2 = Affiliation.objects.order_by("pk")
        self.hc = Client()
        self.login(self.hc, "hospital", "h1@test.com")

    def deactivate(self):
        self.admin.post(reverse("adminportal:hospital_deactivate", args=[self.h.pk]))

    def reactivate(self):
        self.admin.post(reverse("adminportal:hospital_reactivate", args=[self.h.pk]))

    def test_active_hospital_can_process_requests(self):
        self.hc.post(reverse("hospital:affiliation_approve", args=[self.a1.pk]), {"department": "", "consultation_fee": "100"})
        self.hc.post(reverse("hospital:affiliation_reject", args=[self.a2.pk]), {"reason": "Not enough documents"})
        self.a1.refresh_from_db(); self.a2.refresh_from_db()
        self.assertEqual((self.a1.status, self.a2.status), (S.APPROVED, S.REJECTED))

    def test_deactivated_hospital_can_log_in_and_view_but_not_decide(self):
        self.deactivate()
        r = self.hc.get(reverse("hospital:dashboard"))
        self.assertEqual(r.status_code, 200)
        r = self.hc.get(reverse("hospital:affiliations"))
        self.assertContains(r, "Doc 1")
        self.assertContains(r, "Your hospital is deactivated")
        # direct POSTs (as if the buttons were not disabled)
        r = self.hc.post(reverse("hospital:affiliation_approve", args=[self.a1.pk]), {"department": "", "consultation_fee": "100"}, follow=True)
        self.assertContains(r, "must reactivate it")
        r = self.hc.post(reverse("hospital:affiliation_reject", args=[self.a2.pk]), {"reason": "No reason really"}, follow=True)
        self.assertContains(r, "must reactivate it")
        self.a1.refresh_from_db(); self.a2.refresh_from_db()
        self.assertEqual((self.a1.status, self.a2.status), (S.PENDING, S.PENDING))
        self.assertIsNone(self.a1.decided_at)
        self.assertEqual(User.objects.filter(role=User.Role.DOCTOR).count(), 2)  # nothing deleted

    def test_deactivated_hospital_does_not_notify_or_email_doctor(self):
        self.deactivate()
        n = Notification.objects.filter(user=self.a1.doctor.user).count()
        mail.outbox.clear()
        self.hc.post(reverse("hospital:affiliation_approve", args=[self.a1.pk]), {"department": "", "consultation_fee": "100"})
        self.assertEqual(Notification.objects.filter(user=self.a1.doctor.user).count(), n)
        self.assertEqual(len(mail.outbox), 0)

    def test_reactivated_hospital_can_process_again(self):
        self.deactivate()
        self.reactivate()
        self.hc.post(reverse("hospital:affiliation_approve", args=[self.a1.pk]), {"department": "", "consultation_fee": "100"})
        self.a1.refresh_from_db()
        self.assertEqual(self.a1.status, S.APPROVED)

    def test_independent_operational_statuses(self):
        self.a1.status = S.APPROVED
        self.a1.save()
        self.hc.post(reverse("hospital:doctor_deactivate", args=[self.a1.pk]))
        self.deactivate()
        self.reactivate()
        self.a1.refresh_from_db(); self.h.refresh_from_db()
        self.assertEqual(self.a1.operational_status, Op.DEACTIVATED)  # hospital reactivation did not reactivate the doctor
        self.assertEqual(self.h.operational_status, Op.ACTIVE)
        self.deactivate()
        self.hc.post(reverse("hospital:doctor_reactivate", args=[self.a1.pk]))  # allowed, but must not reactivate hospital
        self.a1.refresh_from_db(); self.h.refresh_from_db()
        self.assertEqual(self.a1.operational_status, Op.ACTIVE)
        self.assertEqual(self.h.operational_status, Op.DEACTIVATED)
        self.assertEqual((self.a1.status, self.h.status), (S.APPROVED, S.APPROVED))
