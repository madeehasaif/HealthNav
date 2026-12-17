"""Load clearly-labelled FICTIONAL demonstration data for local use.

    python manage.py seed_demo            # add demo data (safe to run again)
    python manage.py seed_demo --reset    # remove old demo data first
"""
import os
from decimal import Decimal

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import ApprovalLog, RegistrationStatus, User
from doctors.models import Affiliation, DoctorDocument, DoctorProfile
from hospitals.models import Department, Facility, HospitalDocument, HospitalProfile
from patients.models import PatientProfile
from reviews.models import Review
from services.models import MedicalService, ServicePrice

DOMAIN = "healthnav.demo"
PASSWORD = os.getenv("DEMO_PASSWORD", "HealthNav@2026")  # local demonstration only
SAMPLE = "Sample data: fictional hospital created for demonstration only."
C = MedicalService.Category

SAMPLE_PDF = (b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
              b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 100]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>endobj\n"
              b"4 0 obj<</Length 62>>stream\nBT /F1 12 Tf 20 50 Td (SAMPLE DOCUMENT - fictional demo data) Tj ET\nendstream endobj\n"
              b"5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n")

HOSPITALS = [
    # key, email, name, city, state, license, status, rating-bias
    ("hospital", "City Care Hospital", "Ballari", "Karnataka", "KA-DEMO-0001", "APPROVED", "MG Road, Cantonment, Ballari",
     "A 250-bed general hospital with 24x7 emergency care and modern diagnostics."),
    ("lifeline", "LifeLine Multi Speciality", "Ballari", "Karnataka", "KA-DEMO-0002", "APPROVED", "Hospet Road, Ballari",
     "Multi-speciality hospital known for cardiac care and advanced imaging."),
    ("sunrise", "Sunrise Medical Centre", "Bengaluru", "Karnataka", "KA-DEMO-0003", "APPROVED", "100 Feet Road, Indiranagar, Bengaluru",
     "Tertiary-care centre with neurology, orthopaedics and paediatric units."),
    ("greenvalley", "Green Valley Hospital", "Hubballi", "Karnataka", "KA-DEMO-0004", "APPROVED", "Vidyanagar, Hubballi",
     "Family-friendly hospital offering affordable diagnostics and women's health."),
    ("lakeview", "Lakeview Clinic & Hospital", "Mysuru", "Karnataka", "KA-DEMO-0005", "PENDING", "Lakeview Road, Mysuru",
     "New hospital awaiting administrator verification."),
    ("quickfix", "QuickFix Nursing Home", "Bengaluru", "Karnataka", "KA-DEMO-0006", "REJECTED", "Church Street, Bengaluru",
     "Small nursing home whose registration was rejected."),
]
DEPARTMENTS = {
    "hospital": ["General Medicine", "Cardiology", "Orthopaedics", "Paediatrics", "Radiology", "Emergency"],
    "lifeline": ["Cardiology", "Neurology", "Radiology", "General Medicine", "Pathology"],
    "sunrise": ["Neurology", "Orthopaedics", "Paediatrics", "Dermatology", "ENT", "Radiology"],
    "greenvalley": ["General Medicine", "Gynaecology", "Paediatrics", "Pathology"],
    "lakeview": ["General Medicine"], "quickfix": ["General Medicine"],
}
FACILITIES = {
    "hospital": ["24x7 Emergency", "ICU", "Pharmacy", "Ambulance", "Blood Bank", "Parking"],
    "lifeline": ["ICU", "Cath Lab", "Pharmacy", "Ambulance", "Cafeteria", "Wi-Fi"],
    "sunrise": ["24x7 Emergency", "ICU", "MRI & CT Suite", "Pharmacy", "Parking", "Cafeteria"],
    "greenvalley": ["Pharmacy", "Pathology Lab", "Maternity Ward", "Parking"],
    "lakeview": [], "quickfix": [],
}
# service name, category, base price
SERVICES = [
    ("General Consultation", C.CONSULTATION, 300), ("Cardiology Consultation", C.CONSULTATION, 600),
    ("Neurology Consultation", C.CONSULTATION, 700), ("Paediatric Consultation", C.CONSULTATION, 400),
    ("Blood Test (CBC)", C.DIAGNOSTIC, 400), ("Lipid Profile", C.DIAGNOSTIC, 650), ("Thyroid Profile", C.DIAGNOSTIC, 550),
    ("Fasting Blood Sugar", C.DIAGNOSTIC, 120), ("ECG", C.DIAGNOSTIC, 350),
    ("Chest X-Ray", C.SCAN, 500), ("Ultrasound Abdomen", C.SCAN, 1100), ("CT Scan (Head)", C.SCAN, 3200),
    ("MRI Scan", C.SCAN, 2500), ("Echocardiogram", C.SCAN, 1800),
    ("Physiotherapy Session", C.PROCEDURE, 500), ("Dressing & Minor Procedures", C.PROCEDURE, 450),
]
# hospital key -> price multiplier and which services (index list) it offers
OFFERS = {
    "hospital": (1.00, range(0, 16)), "lifeline": (1.15, range(0, 14)), "sunrise": (1.35, range(0, 16)), "greenvalley": (0.85, [0, 3, 4, 5, 6, 7, 8, 9, 10, 14]),
}
# slug, name, qualifications, specialization, years, treatments, hospital key, department, fee
DOCTORS = [
    ("arjun", "Arjun Mehta", "MBBS, MD (Cardiology), DM", "Cardiology", 14, "Angioplasty follow-up, heart failure care, hypertension management, ECG and echo review.", "lifeline", "Cardiology", 700),
    ("meera", "Meera Iyer", "MBBS, MD (General Medicine)", "General Medicine", 9, "Fever and infection care, diabetes management, thyroid disorders, preventive health checks.", "hospital", "General Medicine", 300),
    ("kiran", "Kiran Rao", "MBBS, MS (Orthopaedics)", "Orthopaedics", 12, "Fracture care, joint replacement consultation, sports injuries, arthritis.", "sunrise", "Orthopaedics", 800),
    ("sana", "Sana Khan", "MBBS, MD (Paediatrics)", "Paediatrics", 8, "Child vaccination, growth monitoring, childhood infections, newborn care.", "sunrise", "Paediatrics", 500),
    ("vikram", "Vikram Desai", "MBBS, DM (Neurology)", "Neurology", 16, "Epilepsy, migraine, stroke rehabilitation, neuropathy.", "lifeline", "Neurology", 900),
    ("anita", "Anita Joshi", "MBBS, MD, DGO", "Gynaecology", 11, "Antenatal care, PCOS, menstrual disorders, family planning.", "greenvalley", "Gynaecology", 450),
    ("rohan", "Rohan Kulkarni", "MBBS, MD (Dermatology)", "Dermatology", 7, "Acne, eczema, hair loss, skin allergy treatment.", "sunrise", "Dermatology", 600),
    ("farah", "Farah Siddiqui", "MBBS, MS (ENT)", "ENT", 10, "Sinus, hearing evaluation, tonsil and throat problems.", "sunrise", "ENT", 550),
    ("suresh", "Suresh Naik", "MBBS, MD (Cardiology)", "Cardiology", 18, "Preventive cardiology, ECG, stress test, cholesterol management.", "hospital", "Cardiology", 600),
]
PENDING_DOCTORS = [
    ("rahul", "Rahul Sharma", "MBBS, MS (Orthopaedics)", "Orthopaedics", 6, "Knee and shoulder arthroscopy, trauma care."),
    ("priya", "Priya Nair", "MBBS, DCH", "Paediatrics", 5, "Child nutrition, vaccination, paediatric emergencies."),
]
REVIEW_TEXT = [
    (5, "Clean hospital, helpful staff and clear billing. Highly recommended."),
    (4, "Good doctors and short waiting time. Parking could be better."),
    (5, "Very caring team. Prices were exactly as listed on HealthNav."),
    (4, "Smooth diagnostics process and quick reports."),
    (3, "Treatment was fine but the waiting area was crowded."),
]


def email(slug):
    return f"{slug}@{DOMAIN}"


class Command(BaseCommand):
    help = "Create fictional demo data and demo accounts (local demonstration only)."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete existing demo accounts first.")

    @transaction.atomic
    def handle(self, *args, **opts):
        if opts["reset"]:
            n, _ = User.objects.filter(email__endswith=f"@{DOMAIN}").delete()
            ServicePrice.objects.filter(hospital__isnull=True).delete()
            self.stdout.write(f"Removed {n} old demo records.")

        admin = self._user("admin", "Demo Administrator", User.Role.ADMIN, is_staff=True, is_superuser=True)
        patients = [self._user(s, n, User.Role.PATIENT, phone="9000000001") for s, n in
                    (("patient", "Demo Patient"), ("patient2", "Asha Kumar"), ("patient3", "Imran Ali"))]
        for p, city in zip(patients, ("Ballari", "Bengaluru", "Hubballi")):
            PatientProfile.objects.get_or_create(user=p, defaults={"city": city})

        hospitals = {}
        for i, (key, name, city, state, lic, status, address, desc) in enumerate(HOSPITALS):
            user = self._user(key, name, User.Role.HOSPITAL, phone=f"08392 5500{i:02d}")
            hosp, _ = HospitalProfile.objects.get_or_create(user=user, defaults=dict(
                name=name, address=address, city=city, state=state, phone=f"08392 5500{i:02d}", license_number=lic,
                credentials="NABH accreditation (sample). ISO 9001 certified (sample).", description=f"{desc} {SAMPLE}",
                emergency_services=key in ("hospital", "sunrise"), status=RegistrationStatus.PENDING))
            hospitals[key] = hosp
            if hosp.status == RegistrationStatus.PENDING and status != "PENDING":
                hosp.status, hosp.reviewed_by, hosp.reviewed_at = status, admin, timezone.now()
                if status == "REJECTED":
                    hosp.rejection_reason = "The license number could not be verified. Please upload a clear copy of your state health department license."
                hosp.save()
                ApprovalLog.objects.create(actor=admin, action=status, target_type="HOSPITAL", target_id=hosp.pk, target_label=hosp.name, note=hosp.rejection_reason)
            if status in ("PENDING", "REJECTED") and not hosp.documents.exists():
                d = HospitalDocument(hospital=hosp, original_name="sample-license.pdf")
                d.file.save("sample-license.pdf", ContentFile(SAMPLE_PDF), save=True)
            for dept in DEPARTMENTS[key]:
                Department.objects.get_or_create(hospital=hosp, name=dept)
            for fac in FACILITIES[key]:
                Facility.objects.get_or_create(hospital=hosp, name=fac)
            if key in OFFERS:
                mult, idxs = OFFERS[key]
                for idx in idxs:
                    sname, cat, base = SERVICES[idx]
                    svc, _ = MedicalService.objects.get_or_create(name=sname, defaults={"category": cat})
                    price = Decimal(round(base * mult / 10) * 10)
                    ServicePrice.objects.get_or_create(hospital=hosp, service=svc, defaults={"price": price})

        doctors = {}
        for slug, name, qual, spec, years, treat, hkey, dept, fee in DOCTORS:
            user = self._user(slug, name, User.Role.DOCTOR, phone="9000000002")
            doc, _ = DoctorProfile.objects.get_or_create(user=user, defaults=dict(
                qualifications=qual, specialization=spec, experience_years=years, treatments=treat,
                bio=f"Dr. {name} is a fictional doctor. {SAMPLE}"))
            hosp = hospitals[hkey]
            Affiliation.objects.get_or_create(doctor=doc, hospital=hosp, defaults=dict(
                status=RegistrationStatus.APPROVED, department=hosp.departments.filter(name=dept).first(),
                consultation_fee=fee, decided_at=timezone.now(), decided_by=hosp.user))
            doctors[slug] = doc
        # Dr. Arjun Mehta also has a pending request to City Care Hospital (mirrors the design mock-up).
        Affiliation.objects.get_or_create(doctor=doctors["arjun"], hospital=hospitals["hospital"], defaults={"status": RegistrationStatus.PENDING})
        # Dr. Meera also works at Green Valley (shows multi-hospital doctors).
        gv = hospitals["greenvalley"]
        Affiliation.objects.get_or_create(doctor=doctors["meera"], hospital=gv, defaults=dict(
            status=RegistrationStatus.APPROVED, department=gv.departments.filter(name="General Medicine").first(),
            consultation_fee=250, decided_at=timezone.now(), decided_by=gv.user))

        for slug, name, qual, spec, years, treat in PENDING_DOCTORS:
            user = self._user(slug, name, User.Role.DOCTOR, phone="9000000003")
            doc, created = DoctorProfile.objects.get_or_create(user=user, defaults=dict(
                qualifications=qual, specialization=spec, experience_years=years, treatments=treat))
            Affiliation.objects.get_or_create(doctor=doc, hospital=hospitals["hospital"], defaults={"status": RegistrationStatus.PENDING})
            if not doc.documents.exists():
                d = DoctorDocument(doctor=doc, original_name="sample-degree.pdf")
                d.file.save("sample-degree.pdf", ContentFile(SAMPLE_PDF), save=True)

        # Sample reviews
        approved = [hospitals[k] for k in ("hospital", "lifeline", "sunrise", "greenvalley")]
        for h_index, hosp in enumerate(approved):
            for p_index, patient in enumerate(patients):
                rating, text = REVIEW_TEXT[(h_index + p_index) % len(REVIEW_TEXT)]
                Review.objects.get_or_create(patient=patient, hospital=hosp, defaults={"rating": rating, "comment": f"{text} (sample review)"})
        for d_index, doc in enumerate(doctors.values()):
            for p_index, patient in enumerate(patients[: 2 + d_index % 2]):
                rating, text = REVIEW_TEXT[(d_index + p_index) % len(REVIEW_TEXT)]
                Review.objects.get_or_create(patient=patient, doctor=doc, defaults={"rating": rating, "comment": f"{text} (sample review)"})

        self.stdout.write(self.style.SUCCESS("Demo data ready."))
        self.stdout.write(f"  Password for every demo account: {PASSWORD}")
        for label, slug in (("Administrator", "admin"), ("Patient", "patient"), ("Hospital (approved)", "hospital"),
                            ("Doctor (approved)", "arjun"), ("Hospital (pending)", "lakeview"), ("Hospital (rejected)", "quickfix"), ("Doctor (pending)", "rahul")):
            self.stdout.write(f"  {label:<22} {email(slug)}")

    def _user(self, slug, name, role, **extra):
        user, created = User.objects.get_or_create(email=email(slug), defaults=dict(full_name=name, role=role, is_demo=True, **extra))
        if created:
            user.set_password(PASSWORD)
            user.save()
        elif not user.is_demo:  # older demo user created before the flag existed
            user.is_demo = True
            user.save(update_fields=["is_demo"])
        return user
