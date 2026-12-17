from django.contrib import messages
from django.contrib.auth import login
from django.db.models import Count, F
from django.shortcuts import redirect, render

from accounts.decorators import patient_required
from accounts.models import RegistrationStatus
from doctors.models import DoctorProfile
from hospitals.models import HospitalProfile
from services.models import TEST_CATEGORIES, MedicalService

from .forms import PatientProfileForm, PatientRegistrationForm
from .models import PatientProfile


def register(request):
    if request.user.is_authenticated:
        return redirect(request.user.home_url)
    form = PatientRegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)  # patients need no approval: straight to the dashboard
        messages.success(request, f"Welcome to HealthNav, {user.get_short_name()}!")
        return redirect("patient:dashboard")
    return render(request, "patients/register.html", {"form": form})


@patient_required
def dashboard(request):
    profile, _ = PatientProfile.objects.get_or_create(user=request.user)
    hospitals = HospitalProfile.objects.public()
    nearby = hospitals.filter(city__iexact=profile.city) if profile.city else hospitals.none()
    nearby_count = nearby.count() if profile.city else hospitals.count()
    ordering = (F("avg_rating").desc(nulls_last=True), "name")
    recommended = (nearby if nearby.exists() else hospitals).order_by(*ordering)[:4]
    ctx = {
        "active": "dashboard", "profile": profile,
        "nearby_count": nearby_count, "nearby_label": "Nearby Hospitals" if profile.city else "Hospitals",
        "doctor_count": DoctorProfile.objects.public().count(),
        "test_count": MedicalService.objects.filter(category__in=TEST_CATEGORIES, prices__hospital__status=RegistrationStatus.APPROVED, prices__hospital__operational_status="ACTIVE").distinct().count(),
        "recommended": recommended,
        "top_doctors": DoctorProfile.objects.public().order_by(F("avg_rating").desc(nulls_last=True), "-experience_years")[:4],
        "my_reviews": request.user.reviews.count(),
    }
    return render(request, "patients/dashboard.html", ctx)


@patient_required
def profile(request):
    obj, _ = PatientProfile.objects.get_or_create(user=request.user)
    form = PatientProfileForm(request.POST or None, instance=obj, user=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Profile updated.")
        return redirect("patient:profile")
    reviews = request.user.reviews.select_related("hospital", "doctor__user")
    return render(request, "patients/profile.html", {"active": "profile", "form": form, "reviews": reviews})
