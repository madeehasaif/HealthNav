"""Automated tests for HealthNav. Run with:  python manage.py test"""
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import RegistrationStatus as S
from accounts.models import User
from doctors.models import Affiliation, DoctorProfile
from hospitals.models import HospitalProfile
from reviews.models import Review

PW = "Str0ng!Passw0rd"
PDF = b"%PDF-1.4\n%fake but valid signature\n%%EOF"
MEDIA = tempfile.mkdtemp()


def pdf(name="license.pdf"):
    return SimpleUploadedFile(name, PDF, content_type="application/pdf")


@override_settings(MEDIA_ROOT=MEDIA)
class BaseCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def make_admin(self):
        return User.objects.create_superuser("admin@test.com", PW, full_name="Admin")

    def register_hospital(self, n=1, **over):
        data = dict(name=f"Test Hospital {n}", email=f"h{n}@test.com", phone="9876543210", license_number=f"LIC-{n}",
                    address="1 Main Road", city="ballari", state="karnataka", credentials="NABH", password1=PW, password2=PW,
                    documents=pdf())
        data.update(over)
        from django.test import Client
        c = Client()
        r = c.post(reverse("hospital:register"), data)
        return c, r

    def approve_hospital(self, hospital):
        hospital.status = S.APPROVED
        hospital.save()
        return hospital

    def register_doctor(self, hospital_id, n=1, **over):
        data = dict(hospital=hospital_id, full_name=f"Doc {n}", email=f"d{n}@test.com", phone="9876543210", qualifications="MBBS",
                    specialization="cardiology", experience_years=5, treatments="Heart care", password1=PW, password2=PW, documents=pdf("deg.pdf"))
        data.update(over)
        from django.test import Client
        c = Client()
        r = c.post(reverse("doctor:register"), data)
        return c, r

    def login(self, client, portal, email, pw=PW):
        return client.post(reverse(f"{portal}:login"), {"email": email, "password": pw})


class HospitalWorkflow(BaseCase):
    def test_registration_creates_pending_and_blocks_dashboard(self):
        c, r = self.register_hospital()
        self.assertRedirects(r, reverse("hospital:status"))
        h = HospitalProfile.objects.get()
        self.assertEqual(h.status, S.PENDING)
        self.assertEqual(h.city, "Ballari")  # normalised
        self.assertEqual(h.documents.count(), 1)
        self.assertRedirects(c.get(reverse("hospital:dashboard")), reverse("hospital:status"))
        self.assertNotContains(c.get(reverse("hospital_list")), "Test Hospital 1")  # not public

    def test_admin_approves_and_hospital_gets_dashboard(self):
        self.make_admin()
        c, _ = self.register_hospital()
        h = HospitalProfile.objects.get()
        a = self.client
        self.login(a, "adminportal", "admin@test.com")
        self.assertContains(a.get(reverse("adminportal:hospital_requests")), "Test Hospital 1")
        self.assertEqual(a.get(reverse("adminportal:hospital_detail", args=[h.pk])).status_code, 200)
        a.post(reverse("adminportal:hospital_approve", args=[h.pk]))
        h.refresh_from_db()
        self.assertEqual(h.status, S.APPROVED)
        self.assertIsNotNone(h.reviewed_at)
        self.assertEqual(c.get(reverse("hospital:dashboard")).status_code, 200)
        self.assertContains(c.get(reverse("hospital_list")), "Test Hospital 1")

    def test_rejection_requires_reason_and_blocks_access(self):
        self.make_admin()
        c, _ = self.register_hospital()
        h = HospitalProfile.objects.get()
        self.login(self.client, "adminportal", "admin@test.com")
        self.client.post(reverse("adminportal:hospital_reject", args=[h.pk]), {"reason": ""})
        h.refresh_from_db()
        self.assertEqual(h.status, S.PENDING)  # empty reason refused
        self.client.post(reverse("adminportal:hospital_reject", args=[h.pk]), {"reason": "License unreadable"})
        h.refresh_from_db()
        self.assertEqual(h.status, S.REJECTED)
        self.assertRedirects(c.get(reverse("hospital:dashboard")), reverse("hospital:status"))
        self.assertContains(c.get(reverse("hospital:status")), "License unreadable")
        self.assertNotContains(c.get(reverse("hospital_list")), "Test Hospital 1")

    def test_rejected_hospital_can_resubmit(self):
        c, _ = self.register_hospital()
        h = HospitalProfile.objects.get()
        h.status, h.rejection_reason = S.REJECTED, "bad"
        h.save()
        r = c.post(reverse("hospital:status"), dict(name=h.name, address=h.address, city="Ballari", state="Karnataka", phone="9876543210", credentials="Updated"))
        self.assertRedirects(r, reverse("hospital:status"))
        h.refresh_from_db()
        self.assertEqual((h.status, h.rejection_reason), (S.PENDING, ""))

    def test_duplicate_license_and_email_rejected(self):
        self.register_hospital(1)
        _, r = self.register_hospital(2, license_number="lic-1")
        self.assertEqual(HospitalProfile.objects.count(), 1)
        self.assertContains(r, "already registered")
        _, r = self.register_hospital(3, email="H1@test.com")
        self.assertContains(r, "already exists")

    def test_hospital_requires_documents_and_valid_files(self):
        _, r = self.register_hospital(1, documents=[])
        self.assertEqual(HospitalProfile.objects.count(), 0)
        bad_ext = SimpleUploadedFile("run.exe", b"MZ....", content_type="application/octet-stream")
        _, r = self.register_hospital(1, documents=bad_ext)
        self.assertContains(r, "only PDF, JPG and PNG")
        fake = SimpleUploadedFile("fake.pdf", b"not a pdf at all", content_type="application/pdf")
        _, r = self.register_hospital(1, documents=fake)
        self.assertContains(r, "does not look like a real PDF")
        self.assertEqual(HospitalProfile.objects.count(), 0)

    def test_admin_registration_not_public(self):
        for url in ("/admin-portal/register/", "/admin/"):
            self.assertEqual(self.client.get(url).status_code, 404)


class DoctorWorkflow(BaseCase):
    def setUp(self):
        self.make_admin()
        _, _ = self.register_hospital(1)
        _, _ = self.register_hospital(2)
        self.h1, self.h2 = HospitalProfile.objects.order_by("pk")
        self.approve_hospital(self.h1)  # h2 stays pending

    def test_only_approved_hospitals_selectable(self):
        r = self.client.get(reverse("doctor:register"))
        self.assertContains(r, "Test Hospital 1")
        self.assertNotContains(r, "Test Hospital 2")
        _, r = self.register_doctor(self.h2.pk)  # forged value for an unapproved hospital
        self.assertEqual(DoctorProfile.objects.count(), 0)
        self.assertContains(r, "valid choice")

    def test_full_approval_flow(self):
        dc, r = self.register_doctor(self.h1.pk)
        self.assertRedirects(r, reverse("doctor:status"))
        doctor = DoctorProfile.objects.get()
        aff = doctor.affiliations.get()
        self.assertEqual((aff.hospital, aff.status), (self.h1, S.PENDING))
        self.assertRedirects(dc.get(reverse("doctor:dashboard")), reverse("doctor:status"))
        self.assertNotContains(self.client.get(reverse("doctor_list")), "Doc 1")
        # hospital sees the request and approves
        hc = self.client
        self.login(hc, "hospital", "h1@test.com")
        self.assertContains(hc.get(reverse("hospital:affiliations")), "Dr. Doc 1")
        hc.post(reverse("hospital:affiliation_approve", args=[aff.pk]), {"consultation_fee": "450"})
        aff.refresh_from_db()
        self.assertEqual((aff.status, aff.consultation_fee, aff.decided_by), (S.APPROVED, 450, self.h1.user))
        self.assertEqual(dc.get(reverse("doctor:dashboard")).status_code, 200)
        self.assertContains(self.client.get(reverse("doctor_list")), "Doc 1")

    def test_rejection_flow_shows_reason_and_blocks(self):
        dc, _ = self.register_doctor(self.h1.pk)
        aff = Affiliation.objects.get()
        self.login(self.client, "hospital", "h1@test.com")
        self.client.post(reverse("hospital:affiliation_reject", args=[aff.pk]), {"reason": "Credentials incomplete"})
        aff.refresh_from_db()
        self.assertEqual(aff.status, S.REJECTED)
        self.assertRedirects(dc.get(reverse("doctor:dashboard")), reverse("doctor:status"))
        self.assertContains(dc.get(reverse("doctor:status")), "Credentials incomplete")

    def test_administrator_cannot_approve_doctors(self):
        self.register_doctor(self.h1.pk)
        aff = Affiliation.objects.get()
        self.login(self.client, "adminportal", "admin@test.com")
        r = self.client.post(reverse("hospital:affiliation_approve", args=[aff.pk]))
        self.assertEqual(r.status_code, 403)
        aff.refresh_from_db()
        self.assertEqual(aff.status, S.PENDING)

    def test_other_hospital_cannot_decide(self):
        self.approve_hospital(self.h2)
        self.register_doctor(self.h1.pk)
        aff = Affiliation.objects.get()
        self.login(self.client, "hospital", "h2@test.com")
        r = self.client.post(reverse("hospital:affiliation_approve", args=[aff.pk]))
        self.assertEqual(r.status_code, 404)
        aff.refresh_from_db()
        self.assertEqual(aff.status, S.PENDING)

    def test_decision_cannot_be_changed_twice(self):
        self.register_doctor(self.h1.pk)
        aff = Affiliation.objects.get()
        self.login(self.client, "hospital", "h1@test.com")
        self.client.post(reverse("hospital:affiliation_approve", args=[aff.pk]), {})
        self.client.post(reverse("hospital:affiliation_reject", args=[aff.pk]), {"reason": "changed my mind"})
        aff.refresh_from_db()
        self.assertEqual(aff.status, S.APPROVED)

    def test_hospital_cannot_edit_another_hospitals_records(self):
        from hospitals.models import Department
        self.approve_hospital(self.h2)
        d = Department.objects.create(hospital=self.h1, name="Cardio")
        self.login(self.client, "hospital", "h2@test.com")
        self.assertEqual(self.client.post(reverse("hospital:department_delete", args=[d.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("hospital:department_edit", args=[d.pk])).status_code, 404)
        self.assertTrue(Department.objects.filter(pk=d.pk).exists())


class AccessControl(BaseCase):
    def setUp(self):
        call_command("seed_demo", verbosity=0)

    def test_role_isolation(self):
        pw = "HealthNav@2026"
        cases = {
            "patient": ("patient@healthnav.demo", ["/hospital/dashboard/", "/doctor/dashboard/", "/admin-portal/dashboard/"]),
            "hospital": ("hospital@healthnav.demo", ["/patient/dashboard/", "/doctor/dashboard/", "/admin-portal/dashboard/", "/admin-portal/hospital-requests/"]),
            "doctor": ("arjun@healthnav.demo", ["/patient/dashboard/", "/hospital/dashboard/", "/admin-portal/dashboard/"]),
            "adminportal": ("admin@healthnav.demo", ["/patient/dashboard/", "/hospital/dashboard/", "/doctor/dashboard/", "/hospital/affiliations/"]),
        }
        for portal, (email, forbidden) in cases.items():
            from django.test import Client
            c = Client()
            self.assertEqual(c.post(reverse(f"{portal}:login"), {"email": email, "password": pw}).status_code, 302, portal)
            for url in forbidden:
                self.assertEqual(c.get(url).status_code, 403, f"{portal} should not open {url}")

    def test_wrong_portal_login_rejected(self):
        r = self.client.post(reverse("hospital:login"), {"email": "patient@healthnav.demo", "password": "HealthNav@2026"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Invalid email or password")
        r = self.client.post(reverse("welcome"), {"email": "admin@healthnav.demo", "password": "HealthNav@2026"})
        self.assertEqual(r.status_code, 200)  # admin cannot use the public login

    def test_anonymous_redirected_to_login(self):
        for url in ("/patient/dashboard/", "/hospital/dashboard/", "/doctor/dashboard/", "/admin-portal/dashboard/"):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 302)
            self.assertIn("/login/", r["Location"])

    def test_pending_and_rejected_demo_accounts(self):
        pw = "HealthNav@2026"
        for portal, email, status_url in (("hospital", "lakeview@healthnav.demo", "/hospital/status/"),
                                          ("hospital", "quickfix@healthnav.demo", "/hospital/status/"),
                                          ("doctor", "rahul@healthnav.demo", "/doctor/status/")):
            from django.test import Client
            c = Client()
            r = c.post(reverse(f"{portal}:login"), {"email": email, "password": pw})
            self.assertEqual(r["Location"], status_url)
            self.assertEqual(c.get(f"/{portal}/dashboard/").status_code, 302)
        c = Client()
        c.post(reverse("hospital:login"), {"email": "quickfix@healthnav.demo", "password": pw})
        self.assertContains(c.get("/hospital/status/"), "could not be verified")

    def test_logout_requires_post(self):
        self.client.post(reverse("patient:login"), {"email": "patient@healthnav.demo", "password": "HealthNav@2026"})
        self.assertEqual(self.client.get("/logout/").status_code, 405)
        self.client.post("/logout/")
        self.assertEqual(self.client.get("/patient/dashboard/").status_code, 302)

    def test_document_downloads_are_protected(self):
        from hospitals.models import HospitalDocument
        doc = HospitalDocument.objects.filter(hospital__user__email="lakeview@healthnav.demo").first()
        url = reverse("hospital_document", args=[doc.pk])
        self.assertEqual(self.client.get(url).status_code, 302)  # anonymous
        self.client.post(reverse("patient:login"), {"email": "patient@healthnav.demo", "password": "HealthNav@2026"})
        self.assertEqual(self.client.get(url).status_code, 403)
        from django.test import Client
        a = Client(); a.post(reverse("adminportal:login"), {"email": "admin@healthnav.demo", "password": "HealthNav@2026"})
        self.assertEqual(a.get(url).status_code, 200)
        from doctors.models import DoctorDocument
        ddoc = DoctorDocument.objects.first()
        self.assertEqual(a.get(reverse("doctor_document", args=[ddoc.pk])).status_code, 403)  # admin never sees doctor docs


class PatientFeatures(BaseCase):
    def setUp(self):
        call_command("seed_demo", verbosity=0)

    def test_patient_registration_is_immediate(self):
        r = self.client.post(reverse("patient:register"), dict(full_name="New Pat", email="np@test.com", phone="", city="mysuru", password1=PW, password2=PW))
        self.assertRedirects(r, reverse("patient:dashboard"))
        self.assertContains(self.client.get(reverse("patient:dashboard")), "Welcome back, New!")

    def test_weak_password_rejected(self):
        r = self.client.post(reverse("patient:register"), dict(full_name="X", email="x@test.com", password1="12345678", password2="12345678"))
        self.assertEqual(User.objects.filter(email="x@test.com").count(), 0)

    def test_hospital_search_by_city_and_name(self):
        r = self.client.get(reverse("hospital_list"), {"city": "Ballari"})
        names = [h.name for h in r.context["page"]]
        self.assertEqual(sorted(names), ["City Care Hospital", "LifeLine Multi Speciality"])
        r = self.client.get(reverse("hospital_list"), {"q": "sunrise"})
        self.assertEqual([h.name for h in r.context["page"]], ["Sunrise Medical Centre"])
        r = self.client.get(reverse("hospital_list"), {"q": "Lakeview"})  # pending hospital is hidden
        self.assertEqual(len(r.context["page"]), 0)

    def test_doctor_search_by_specialization(self):
        r = self.client.get(reverse("doctor_list"), {"specialization": "Cardiology"})
        self.assertEqual(sorted(d.user.full_name for d in r.context["page"]), ["Arjun Mehta", "Suresh Naik"])
        r = self.client.get(reverse("doctor_list"), {"specialization": "Cardiology", "city": "Ballari", "sort": "fee"})
        self.assertEqual([d.user.full_name for d in r.context["page"]][0], "Suresh Naik")  # cheaper (600 vs 700)
        r = self.client.get(reverse("doctor_list"), {"q": "Rahul"})  # pending doctor hidden
        self.assertEqual(len(r.context["page"]), 0)

    def test_price_comparison(self):
        from services.models import MedicalService
        mri = MedicalService.objects.get(name="MRI Scan")
        r = self.client.get(reverse("compare"), {"service": mri.pk})
        rows = r.context["rows"]
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0].price, min(x.price for x in rows))
        self.assertTrue(rows[0].is_cheapest)
        self.assertEqual(r.context["savings"], r.context["high"] - r.context["low"])
        r = self.client.get(reverse("compare"), {"service": mri.pk, "city": "Ballari"})
        self.assertEqual(len(r.context["rows"]), 2)
        self.assertEqual(self.client.get(reverse("tests")).status_code, 200)

    def test_reviews_and_ratings(self):
        hosp = HospitalProfile.objects.get(name="City Care Hospital")
        before = HospitalProfile.objects.public().get(pk=hosp.pk).review_count
        # guests and non-patients cannot review
        self.assertEqual(self.client.post(reverse("review_hospital", args=[hosp.pk]), {"rating": 5}).status_code, 302)
        from django.test import Client
        hc = Client(); hc.post(reverse("hospital:login"), {"email": "hospital@healthnav.demo", "password": "HealthNav@2026"})
        self.assertEqual(hc.post(reverse("review_hospital", args=[hosp.pk]), {"rating": 5}).status_code, 403)
        # a new patient reviews, then updates the same review
        self.client.post(reverse("patient:register"), dict(full_name="Rev", email="rev@test.com", password1=PW, password2=PW))
        self.client.post(reverse("review_hospital", args=[hosp.pk]), {"rating": 2, "comment": "Slow"})
        self.client.post(reverse("review_hospital", args=[hosp.pk]), {"rating": 4, "comment": "Better"})
        self.assertEqual(Review.objects.filter(patient__email="rev@test.com").count(), 1)
        self.assertEqual(HospitalProfile.objects.public().get(pk=hosp.pk).review_count, before + 1)
        self.client.post(reverse("review_hospital", args=[hosp.pk]), {"rating": 9})  # invalid
        self.assertEqual(Review.objects.get(patient__email="rev@test.com").rating, 4)
        self.assertContains(self.client.get(reverse("hospital_detail", args=[hosp.pk])), "Better")

    def test_report_and_admin_moderation(self):
        review = Review.objects.filter(hospital__isnull=False).first()
        self.client.post(reverse("patient:login"), {"email": "patient2@healthnav.demo", "password": "HealthNav@2026"})
        self.client.post(reverse("review_report", args=[review.pk]), {"reason": "Looks fake", "next": "/"})
        review.refresh_from_db()
        self.assertTrue(review.is_reported)
        from django.test import Client
        a = Client(); a.post(reverse("adminportal:login"), {"email": "admin@healthnav.demo", "password": "HealthNav@2026"})
        self.assertContains(a.get(reverse("adminportal:reviews"), {"filter": "reported"}), "Looks fake")
        a.post(reverse("adminportal:review_hide", args=[review.pk]))
        review.refresh_from_db()
        self.assertTrue(review.is_hidden)
        self.assertNotContains(self.client.get(reverse("hospital_detail", args=[review.hospital_id])), review.comment[:20])

    def test_profile_update(self):
        self.client.post(reverse("patient:login"), {"email": "patient@healthnav.demo", "password": "HealthNav@2026"})
        r = self.client.post(reverse("patient:profile"), dict(full_name="Renamed", phone="9111111111", city="mysuru", gender="F", blood_group="O+", date_of_birth="1999-01-02", address="x"))
        self.assertRedirects(r, reverse("patient:profile"))
        self.assertEqual(User.objects.get(email="patient@healthnav.demo").full_name, "Renamed")


class HospitalManagement(BaseCase):
    def setUp(self):
        call_command("seed_demo", verbosity=0)
        self.client.post(reverse("hospital:login"), {"email": "hospital@healthnav.demo", "password": "HealthNav@2026"})
        self.h = HospitalProfile.objects.get(user__email="hospital@healthnav.demo")

    def test_service_crud_and_price_sync_with_compare(self):
        r = self.client.post(reverse("hospital:services"), dict(name="Knee X-Ray", category="SCAN", price="650", description="2 views"))
        self.assertRedirects(r, reverse("hospital:services"))
        sp = self.h.service_prices.get(service__name="Knee X-Ray")
        self.client.post(reverse("hospital:service_edit", args=[sp.pk]), dict(name="Knee X-Ray", category="SCAN", price="700", description=""))
        sp.refresh_from_db()
        self.assertEqual(sp.price, 700)
        dup = self.client.post(reverse("hospital:services"), dict(name="knee x-ray", category="SCAN", price="1", description=""))
        self.assertContains(dup, "already have a price")
        self.client.post(reverse("hospital:service_delete", args=[sp.pk]))
        self.assertFalse(self.h.service_prices.filter(pk=sp.pk).exists())

    def test_tests_page_limits_categories(self):
        r = self.client.post(reverse("hospital:tests"), dict(name="Consult X", category="DIAGNOSTIC", price="10"))
        self.assertEqual(r.status_code, 302)
        r = self.client.post(reverse("hospital:tests"), dict(name="General Consultation", category="DIAGNOSTIC", price="10"))
        self.assertContains(r, "already exists as a consultation")

    def test_departments_facilities_profile(self):
        self.client.post(reverse("hospital:departments"), {"name": "Urology", "description": "x"})
        self.assertTrue(self.h.departments.filter(name="Urology").exists())
        self.assertContains(self.client.post(reverse("hospital:departments"), {"name": "urology"}), "already exists")
        self.client.post(reverse("hospital:facilities"), {"name": "Helipad"})
        self.assertTrue(self.h.facilities.filter(name="Helipad").exists())
        self.client.post(reverse("hospital:profile"), dict(name="City Care Hospital", address="New address", city="Ballari", state="Karnataka", phone="9999999999", description="d"))
        self.h.refresh_from_db()
        self.assertEqual(self.h.address, "New address")
        self.assertEqual(self.h.license_number, "KA-DEMO-0001")  # not editable

    def test_dashboard_numbers_come_from_database(self):
        r = self.client.get(reverse("hospital:dashboard"))
        self.assertEqual(r.context["pending_count"], 3)  # Arjun, Rahul, Priya
        self.assertEqual(r.context["department_count"], self.h.departments.count())
        self.assertEqual(r.context["service_count"], self.h.service_prices.count())


class SmokeTest(BaseCase):
    """Every page renders for the right role."""

    def setUp(self):
        call_command("seed_demo", verbosity=0)

    def run_urls(self, portal, email, urls):
        from django.test import Client
        c = Client()
        c.post(reverse(f"{portal}:login"), {"email": email, "password": "HealthNav@2026"})
        for u in urls:
            self.assertEqual(c.get(u).status_code, 200, f"{portal}: {u}")

    def test_public_pages(self):
        for u in ("/", "/about/", "/welcome/", "/hospitals/", "/doctors/", "/compare/", "/tests/", "/search/?q=heart", "/patient/", "/doctor/", "/hospital/", "/admin-portal/",
                  "/patient/login/", "/patient/register/", "/doctor/register/", "/hospital/register/", "/hospitals/1/", "/doctors/1/"):
            self.assertEqual(self.client.get(u).status_code, 200, u)
        self.assertEqual(self.client.get("/hospitals/999999/").status_code, 404)

    def test_patient_pages(self):
        self.run_urls("patient", "patient@healthnav.demo", ["/patient/dashboard/", "/patient/profile/", "/hospitals/", "/doctors/", "/compare/", "/tests/", "/notifications/", "/search/?q=mri"])

    def test_hospital_pages(self):
        self.run_urls("hospital", "hospital@healthnav.demo", [f"/hospital/{p}/" for p in ("dashboard", "profile", "departments", "facilities", "services", "tests", "doctors", "affiliations")] + ["/notifications/"])

    def test_doctor_pages(self):
        self.run_urls("doctor", "arjun@healthnav.demo", [f"/doctor/{p}/" for p in ("dashboard", "profile", "affiliations", "requests")])

    def test_admin_pages(self):
        pages = ["dashboard", "hospital-requests", "hospitals", "doctors", "patients", "reviews", "reports", "settings"]
        self.run_urls("adminportal", "admin@healthnav.demo", [f"/admin-portal/{p}/" for p in pages] + ["/admin-portal/hospital-requests/?status=REJECTED", "/admin-portal/reviews/?filter=reported"])
