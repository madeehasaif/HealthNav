"""Tests for the five changes: landing page, sidebars, hospital deactivation, doctor-affiliation deactivation."""
import re

from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.models import RegistrationStatus as S
from accounts.models import User
from doctors.models import Affiliation, DoctorProfile
from hospitals.models import HospitalProfile, OperationalStatus as Op
from reviews.models import Review
from services.models import MedicalService, ServicePrice

PW = "HealthNav@2026"


def login(portal, email):
    c = Client()
    r = c.post(reverse(f"{portal}:login"), {"email": email, "password": PW})
    assert r.status_code == 302, (portal, email)
    return c


class Base(TestCase):
    def setUp(self):
        call_command("seed_demo", verbosity=0)
        self.admin = login("adminportal", "admin@healthnav.demo")
        self.hosp_client = login("hospital", "hospital@healthnav.demo")       # City Care (Ballari)
        self.life_client = login("hospital", "lifeline@healthnav.demo")       # LifeLine (Ballari)
        self.patient = login("patient", "patient@healthnav.demo")
        self.city = HospitalProfile.objects.get(name="City Care Hospital")
        self.life = HospitalProfile.objects.get(name="LifeLine Multi Speciality")
        self.green = HospitalProfile.objects.get(name="Green Valley Hospital")

    def deactivate_hospital(self, h):
        return self.admin.post(reverse("adminportal:hospital_deactivate", args=[h.pk]))

    def names(self, response, key="page"):
        return [x.name if hasattr(x, "name") else str(x) for x in response.context[key]]


# ---------------------------------------------------------------- change 1
class LandingPage(Base):
    def test_informational_content_present(self):
        html = Client().get("/").content.decode()
        for text in ("What HealthNav offers", "The problem", "How HealthNav helps", "Who is HealthNav for?", "How it works",
                     "Patients", "Doctors", "Hospitals", "Reviews and ratings", "Price comparison"):
            self.assertIn(text, html, text)

    def test_no_public_search_or_comparison_on_landing(self):
        html = Client().get("/").content.decode()
        self.assertIsNone(re.search(r'<input[^>]*type="search"', html))
        self.assertNotIn('action="/search/', html)
        for url in ("/hospitals/", "/doctors/", "/compare/", "/tests/", "/search/"):
            self.assertNotIn(f'href="{url}', html, url)
        self.assertNotIn("Find Hospitals", html)
        self.assertNotIn("Compare Services", html)

    def test_login_and_register_available_and_working(self):
        html = Client().get("/").content.decode()
        self.assertIn("/welcome/#login", html)
        self.assertIn("/welcome/#register", html)
        for portal in ("patient", "doctor", "hospital"):
            self.assertIn(f'href="/{portal}/"', html)
        welcome = Client().get("/welcome/").content.decode()
        self.assertIn('id="login"', welcome)
        self.assertIn('id="register"', welcome)
        self.assertEqual(Client().get("/patient/register/").status_code, 200)
        self.assertEqual(login("patient", "patient@healthnav.demo").get("/patient/dashboard/").status_code, 200)

    def test_other_public_pages_keep_navigation(self):
        html = Client().get("/about/").content.decode()
        self.assertIn("Find Hospitals", html)  # nav override applies to the landing page only


# ---------------------------------------------------------------- changes 2 and 3
class SidebarsAndDiagnostics(Base):
    def test_hospital_sidebar_has_no_diagnostic_entry(self):
        html = self.hosp_client.get(reverse("hospital:dashboard")).content.decode()
        side = html.split('<aside class="sidebar"')[1].split("</aside>")[0]
        self.assertNotIn("Diagnostic", side)
        self.assertIn("Services &amp; Pricing", side)
        self.assertNotIn("/hospital/tests/", side)

    def test_patient_sidebar_has_no_diagnostic_entry(self):
        html = self.patient.get(reverse("patient:dashboard")).content.decode()
        side = html.split('<aside class="sidebar"')[1].split("</aside>")[0]
        self.assertNotIn("Diagnostic", side)
        self.assertIn("Compare Services", side)
        self.assertNotIn('href="/tests/"', html)  # dashboard tile now opens Compare Services

    def test_hospital_manages_diagnostic_tests_in_services_and_pricing(self):
        r = self.hosp_client.post(reverse("hospital:services"), dict(name="Vitamin D Test", category="DIAGNOSTIC", price="900", description=""))
        self.assertRedirects(r, reverse("hospital:services"))
        sp = self.city.service_prices.get(service__name="Vitamin D Test")
        page = self.hosp_client.get(reverse("hospital:services"), {"category": "TESTS"})
        listed = [i.service.name for i in page.context["items"]]
        self.assertIn("Vitamin D Test", listed)
        self.assertNotIn("General Consultation", listed)  # consultations are filtered out of "Tests & scans"
        self.assertEqual({i.service.category for i in page.context["items"]}, {"DIAGNOSTIC", "SCAN"})
        self.hosp_client.post(reverse("hospital:service_edit", args=[sp.pk]), dict(name="Vitamin D Test", category="DIAGNOSTIC", price="950", description=""))
        sp.refresh_from_db()
        self.assertEqual(sp.price, 950)
        self.hosp_client.post(reverse("hospital:service_delete", args=[sp.pk]))
        self.assertFalse(ServicePrice.objects.filter(pk=sp.pk).exists())

    def test_patient_compares_diagnostics_inside_compare_services(self):
        r = self.patient.get(reverse("compare"), {"category": "TESTS"})
        shown = {s["service__category"] for s in r.context["page"]}
        self.assertEqual(shown, {"DIAGNOSTIC", "SCAN"})
        mri = MedicalService.objects.get(name="MRI Scan")
        r = self.patient.get(reverse("compare"), {"service": mri.pk})
        self.assertEqual(len(r.context["rows"]), 3)
        self.assertEqual(self.patient.get(reverse("tests")).status_code, 200)  # old page still intact (not linked)


# ---------------------------------------------------------------- change 4
class HospitalDeactivation(Base):
    def test_confirmation_step_and_no_change_on_get(self):
        r = self.admin.get(reverse("adminportal:hospital_deactivate", args=[self.city.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Deactivate City Care Hospital?")
        self.city.refresh_from_db()
        self.assertEqual(self.city.operational_status, Op.ACTIVE)  # GET changed nothing

    def test_deactivate_hides_everything_from_patients_but_keeps_data(self):
        before = dict(services=self.city.service_prices.count(), docs=self.city.affiliations.count(),
                      reviews=self.city.reviews.count(), depts=self.city.departments.count())
        r = self.deactivate_hospital(self.city)
        self.assertRedirects(r, reverse("adminportal:hospitals"))
        self.city.refresh_from_db()
        self.assertEqual((self.city.status, self.city.operational_status), (S.APPROVED, Op.DEACTIVATED))  # approval untouched
        self.assertIsNotNone(self.city.operational_changed_at)
        self.assertEqual(self.city.operational_changed_by.email, "admin@healthnav.demo")
        # nothing deleted
        after = dict(services=self.city.service_prices.count(), docs=self.city.affiliations.count(),
                     reviews=self.city.reviews.count(), depts=self.city.departments.count())
        self.assertEqual(before, after)
        # hospital list / filters / search
        self.assertNotIn("City Care Hospital", self.names(self.patient.get(reverse("hospital_list"))))
        self.assertNotIn("City Care Hospital", self.names(self.patient.get(reverse("hospital_list"), {"q": "City Care"})))
        self.assertNotIn("City Care Hospital", self.names(self.patient.get(reverse("hospital_list"), {"city": "Ballari", "department": "Emergency"})))
        self.assertNotIn("City Care Hospital", [h.name for h in self.patient.get(reverse("search"), {"q": "Emergency"}).context["hospitals"]])
        self.assertNotIn("City Care Hospital", [h.name for h in self.patient.get(reverse("search"), {"q": "City Care"}).context["hospitals"]])
        # direct URL
        self.assertEqual(self.patient.get(reverse("hospital_detail", args=[self.city.pk])).status_code, 404)
        self.assertEqual(Client().get(reverse("hospital_detail", args=[self.city.pk])).status_code, 404)
        # its doctor (only at City Care) disappears; a doctor elsewhere stays
        doctor_names = self.names(self.patient.get(reverse("doctor_list")), "page")
        self.assertNotIn("Dr. Suresh Naik", [str(d) for d in self.patient.get(reverse("doctor_list")).context["page"]])
        sn = DoctorProfile.objects.get(user__full_name="Suresh Naik")
        self.assertEqual(self.patient.get(reverse("doctor_detail", args=[sn.pk])).status_code, 404)
        self.assertEqual(self.patient.get(reverse("doctor_list"), {"hospital": self.city.pk}).context["page"].paginator.count, 0)
        # dropdowns do not list it
        r = self.patient.get(reverse("doctor_list"))
        self.assertNotIn(self.city, list(r.context["hospitals"]))
        # services, tests and prices
        mri = MedicalService.objects.get(name="MRI Scan")
        rows = self.patient.get(reverse("compare"), {"service": mri.pk}).context["rows"]
        self.assertNotIn("City Care Hospital", [x.hospital.name for x in rows])
        self.assertEqual(len(rows), 2)
        found = {s.name: s for s in self.patient.get(reverse("search"), {"q": "MRI"}).context["services"]}
        self.assertEqual(found["MRI Scan"].n, 2)
        self.assertEqual(self.patient.get(reverse("tests")).status_code, 200)
        # patients cannot review it
        self.assertEqual(self.patient.post(reverse("review_hospital", args=[self.city.pk]), {"rating": 5}).status_code, 404)
        # doctors cannot choose it, via the real form
        r = Client().get(reverse("doctor:register"))
        self.assertNotContains(r, "City Care Hospital")
        # hospital's own dashboard still works and tells it
        self.assertContains(self.hosp_client.get(reverse("hospital:dashboard")), "Deactivated")

    def test_reactivation_restores_visibility_following_doctor_statuses(self):
        suresh = Affiliation.objects.get(doctor__user__full_name="Suresh Naik", hospital=self.city)
        # the hospital separately deactivates Suresh
        self.hosp_client.post(reverse("hospital:doctor_deactivate", args=[suresh.pk]))
        self.deactivate_hospital(self.city)
        r = self.admin.post(reverse("adminportal:hospital_reactivate", args=[self.city.pk]))
        self.city.refresh_from_db()
        self.assertEqual(self.city.operational_status, Op.ACTIVE)
        self.assertIn("City Care Hospital", self.names(self.patient.get(reverse("hospital_list"))))
        self.assertEqual(self.patient.get(reverse("hospital_detail", args=[self.city.pk])).status_code, 200)
        listed = [a.doctor.name for a in self.patient.get(reverse("hospital_detail", args=[self.city.pk])).context["affs"]]
        self.assertNotIn("Suresh Naik", listed)  # stays hidden: its own deactivation is independent of the hospital's
        self.assertIn("Meera Iyer", listed)
        mri = MedicalService.objects.get(name="MRI Scan")
        self.assertEqual(len(self.patient.get(reverse("compare"), {"service": mri.pk}).context["rows"]), 3)

    def test_unauthorized_users_cannot_deactivate_or_reactivate(self):
        url_d = reverse("adminportal:hospital_deactivate", args=[self.city.pk])
        url_r = reverse("adminportal:hospital_reactivate", args=[self.city.pk])
        for client, expected in ((Client(), 302), (self.patient, 403), (self.hosp_client, 403), (self.life_client, 403), (login("doctor", "arjun@healthnav.demo"), 403)):
            for url in (url_d, url_r):
                self.assertEqual(client.get(url).status_code, expected)
                self.assertEqual(client.post(url).status_code, expected)
        self.city.refresh_from_db()
        self.assertEqual(self.city.operational_status, Op.ACTIVE)
        # a hospital cannot deactivate itself either
        self.hosp_client.post(url_d)
        self.city.refresh_from_db()
        self.assertEqual(self.city.operational_status, Op.ACTIVE)

    def test_only_approved_hospitals_can_be_deactivated(self):
        pending = HospitalProfile.objects.get(name__startswith="Lakeview")
        rejected = HospitalProfile.objects.get(name__startswith="QuickFix")
        for h in (pending, rejected):
            self.admin.post(reverse("adminportal:hospital_deactivate", args=[h.pk]))
            h.refresh_from_db()
            self.assertEqual(h.operational_status, Op.ACTIVE)

    def test_admin_dashboard_shows_status_and_filters(self):
        self.deactivate_hospital(self.life)
        r = self.admin.get(reverse("adminportal:hospitals"))
        self.assertContains(r, "Deactivated")
        self.assertContains(r, "Reactivate")
        self.assertContains(r, "Deactivate</a>")
        only = self.admin.get(reverse("adminportal:hospitals"), {"state": "DEACTIVATED"}).context["page"]
        self.assertEqual([h.name for h in only], ["LifeLine Multi Speciality"])
        self.assertContains(self.admin.get(reverse("adminportal:hospital_detail", args=[self.life.pk])), "Reactivate hospital")

    def test_dashboard_recommendations_and_counts_exclude_deactivated(self):
        self.deactivate_hospital(self.city)
        self.deactivate_hospital(self.life)
        ctx = self.patient.get(reverse("patient:dashboard")).context
        self.assertEqual(ctx["nearby_count"], 0)  # patient lives in Ballari, both Ballari hospitals are off
        self.assertNotIn("City Care Hospital", [h.name for h in ctx["recommended"]])
        self.assertNotIn("Arjun Mehta", [d.user.full_name for d in ctx["top_doctors"]])

    def test_deactivated_hospital_still_in_my_reviews_but_not_linked(self):
        Review.objects.get_or_create(patient=User.objects.get(email="patient@healthnav.demo"), hospital=self.city, defaults={"rating": 4})
        self.deactivate_hospital(self.city)
        page = self.patient.get(reverse("patient:profile"))
        self.assertContains(page, "currently unavailable")
        self.assertNotContains(page, f'href="/hospitals/{self.city.pk}/"')
        self.assertTrue(Review.objects.filter(hospital=self.city).exists())  # history preserved


# ---------------------------------------------------------------- change 5
class DoctorAffiliationDeactivation(Base):
    def setUp(self):
        super().setUp()
        self.aff = Affiliation.objects.get(doctor__user__full_name="Suresh Naik", hospital=self.city)
        self.doctor = self.aff.doctor

    def test_confirmation_step(self):
        r = self.hosp_client.get(reverse("hospital:doctor_deactivate", args=[self.aff.pk]))
        self.assertContains(r, "Deactivate Dr. Suresh Naik?")
        self.aff.refresh_from_db()
        self.assertEqual(self.aff.operational_status, Op.ACTIVE)

    def test_deactivate_hides_doctor_at_that_hospital_and_preserves_everything(self):
        r = self.hosp_client.post(reverse("hospital:doctor_deactivate", args=[self.aff.pk]))
        self.assertRedirects(r, reverse("hospital:doctors"))
        self.aff.refresh_from_db()
        self.assertEqual((self.aff.status, self.aff.operational_status), (S.APPROVED, Op.DEACTIVATED))
        self.assertEqual(self.aff.operational_changed_by, self.city.user)
        self.assertEqual(self.doctor.status, S.APPROVED)  # verification untouched
        self.assertTrue(User.objects.filter(pk=self.doctor.user_id, is_active=True).exists())
        self.assertTrue(Affiliation.objects.filter(pk=self.aff.pk).exists())
        # hidden everywhere patients look
        self.assertNotIn(self.doctor.pk, [d.pk for d in self.patient.get(reverse("doctor_list")).context["page"]])
        self.assertEqual(self.patient.get(reverse("doctor_detail", args=[self.doctor.pk])).status_code, 404)
        self.assertNotIn("Suresh Naik", [a.doctor.name for a in self.patient.get(reverse("hospital_detail", args=[self.city.pk])).context["affs"]])
        self.assertEqual(self.patient.get(reverse("doctor_list"), {"hospital": self.city.pk, "q": "Suresh"}).context["page"].paginator.count, 0)
        self.assertEqual(len(list(self.patient.get(reverse("search"), {"q": "Suresh"}).context["doctors"])), 0)
        self.assertEqual(self.patient.post(reverse("review_doctor", args=[self.doctor.pk]), {"rating": 5}).status_code, 404)
        # hospital itself remains visible
        self.assertEqual(self.patient.get(reverse("hospital_detail", args=[self.city.pk])).status_code, 200)
        # hospital dashboard shows the status
        self.assertContains(self.hosp_client.get(reverse("hospital:doctors")), "Deactivated")
        self.assertContains(self.hosp_client.get(reverse("hospital:doctors")), "Reactivate")
        # the doctor can still log in and sees an honest label
        dc = login("doctor", "suresh@healthnav.demo")
        self.assertEqual(dc.get("/doctor/dashboard/").status_code, 200)
        self.assertContains(dc.get("/doctor/dashboard/"), "Deactivated")

    def test_reactivate_restores(self):
        self.hosp_client.post(reverse("hospital:doctor_deactivate", args=[self.aff.pk]))
        self.hosp_client.post(reverse("hospital:doctor_reactivate", args=[self.aff.pk]))
        self.aff.refresh_from_db()
        self.assertEqual(self.aff.operational_status, Op.ACTIVE)
        self.assertEqual(self.patient.get(reverse("doctor_detail", args=[self.doctor.pk])).status_code, 200)

    def test_multi_hospital_doctor_stays_visible_through_other_hospital(self):
        meera_city = Affiliation.objects.get(doctor__user__full_name="Meera Iyer", hospital=self.city)
        self.hosp_client.post(reverse("hospital:doctor_deactivate", args=[meera_city.pk]))
        meera = meera_city.doctor
        r = self.patient.get(reverse("doctor_detail", args=[meera.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual([a.hospital.name for a in r.context["affs"]], ["Green Valley Hospital"])
        self.assertNotIn("City Care Hospital", [h.name for h in [a.hospital for a in meera.approved_affiliations]])

    def test_hospital_can_only_touch_its_own_doctors(self):
        for url in ("hospital:doctor_deactivate", "hospital:doctor_reactivate"):
            for method in ("get", "post"):
                r = getattr(self.life_client, method)(reverse(url, args=[self.aff.pk]))  # LifeLine vs City Care's doctor
                self.assertEqual(r.status_code, 404)
        for client, expected in ((Client(), 302), (self.patient, 403), (self.admin, 403), (login("doctor", "suresh@healthnav.demo"), 403)):
            self.assertEqual(client.post(reverse("hospital:doctor_deactivate", args=[self.aff.pk])).status_code, expected)
        self.aff.refresh_from_db()
        self.assertEqual(self.aff.operational_status, Op.ACTIVE)

    def test_pending_requests_cannot_be_toggled(self):
        pending = Affiliation.objects.get(doctor__user__full_name="Rahul Sharma")
        self.assertEqual(self.hosp_client.post(reverse("hospital:doctor_deactivate", args=[pending.pk])).status_code, 404)

    def test_independence_of_hospital_and_doctor_deactivation(self):
        # doctor deactivated, hospital deactivated, then hospital reactivated -> doctor still hidden
        self.hosp_client.post(reverse("hospital:doctor_deactivate", args=[self.aff.pk]))
        self.deactivate_hospital(self.city)
        self.admin.post(reverse("adminportal:hospital_reactivate", args=[self.city.pk]))
        self.assertEqual(self.patient.get(reverse("doctor_detail", args=[self.doctor.pk])).status_code, 404)
        # while the hospital is deactivated, reactivating the doctor does NOT reactivate the hospital
        self.deactivate_hospital(self.city)
        self.hosp_client.post(reverse("hospital:doctor_reactivate", args=[self.aff.pk]))
        self.city.refresh_from_db()
        self.aff.refresh_from_db()
        self.assertEqual(self.city.operational_status, Op.DEACTIVATED)
        self.assertEqual(self.aff.operational_status, Op.ACTIVE)
        self.assertEqual(self.patient.get(reverse("hospital_detail", args=[self.city.pk])).status_code, 404)
        self.assertEqual(self.patient.get(reverse("doctor_detail", args=[self.doctor.pk])).status_code, 404)
        # once the hospital is reactivated the doctor (now active) is visible again
        self.admin.post(reverse("adminportal:hospital_reactivate", args=[self.city.pk]))
        self.assertEqual(self.patient.get(reverse("doctor_detail", args=[self.doctor.pk])).status_code, 200)

    def test_hospital_dashboard_counts_active_doctors(self):
        before = self.hosp_client.get(reverse("hospital:dashboard")).context["total_doctors"]
        self.hosp_client.post(reverse("hospital:doctor_deactivate", args=[self.aff.pk]))
        self.assertEqual(self.hosp_client.get(reverse("hospital:dashboard")).context["total_doctors"], before - 1)
