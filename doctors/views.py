from django.contrib import messages
from django.contrib.auth import login
from django.shortcuts import redirect, render

from accounts import emails
from accounts.decorators import doctor_any, doctor_required
from accounts.models import ApprovalLog, RegistrationStatus
from accounts.utils import log_action, notify

from .forms import AffiliationRequestForm, DoctorProfileForm, DoctorRegistrationForm
from .models import Affiliation

Status = RegistrationStatus


def _notify_hospital(aff):
    notify(aff.hospital.user, f"Dr. {aff.doctor.name} requested to join {aff.hospital.name}.", "/hospital/affiliations/")
    log_action(aff.doctor.user, ApprovalLog.Action.SUBMITTED, "DOCTOR_AFFILIATION", aff.pk, f"Dr. {aff.doctor.name} @ {aff.hospital.name}")


def register(request):
    if request.user.is_authenticated:
        return redirect(request.user.home_url)
    form = DoctorRegistrationForm(request.POST or None, request.FILES or None, initial={"hospital": request.GET.get("hospital")})
    if request.method == "POST" and form.is_valid():
        user = form.save()
        aff = user.doctor_profile.affiliations.select_related("doctor__user", "hospital").get()
        _notify_hospital(aff)
        emails.doctor_registered(aff)
        login(request, user)
        messages.success(request, "Request sent. The hospital you selected will review your details.")
        return redirect("doctor:status")
    return render(request, "doctors/register.html", {"form": form, "specializations": _specializations()})


def _specializations():
    from .models import DoctorProfile
    return DoctorProfile.objects.order_by().values_list("specialization", flat=True).distinct()


@doctor_any
def status(request):
    doctor = request.user.doctor_profile
    if doctor.status == Status.APPROVED:
        return redirect("doctor:dashboard")
    form = None
    if doctor.status == Status.REJECTED:  # every request was rejected: allow applying to another hospital
        form = AffiliationRequestForm(request.POST or None, doctor=doctor)
        if request.method == "POST" and form.is_valid():
            aff = Affiliation.objects.create(doctor=doctor, hospital=form.cleaned_data["hospital"])
            _notify_hospital(aff)
            messages.success(request, f"Request sent to {aff.hospital.name}.")
            return redirect("doctor:status")
    return render(request, "doctors/status.html", {
        "doctor": doctor, "status": doctor.status, "form": form,
        "affiliations": doctor.affiliations.select_related("hospital"), "documents": doctor.documents.all(),
    })


@doctor_required
def dashboard(request):
    doctor = request.user.doctor_profile
    affs = doctor.affiliations.select_related("hospital", "department")
    return render(request, "doctors/dashboard.html", {
        "active": "overview", "doctor": doctor,
        "pending": affs.filter(status=Status.PENDING), "approved": affs.filter(status=Status.APPROVED),
        "notifications": request.user.notifications.all()[:4],
    })


@doctor_required
def profile(request):
    doctor = request.user.doctor_profile
    form = DoctorProfileForm(request.POST or None, request.FILES or None, doctor=doctor)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Your professional information was updated.")
        return redirect("doctor:profile")
    return render(request, "doctors/profile.html", {"active": "profile", "doctor": doctor, "form": form, "documents": doctor.documents.all(), "specializations": _specializations()})


@doctor_required
def hospital_affiliations(request):
    doctor = request.user.doctor_profile
    return render(request, "doctors/affiliations.html", {"active": "affiliations", "approved": doctor.affiliations.filter(status=Status.APPROVED).select_related("hospital", "department")})


@doctor_required
def requests(request):
    doctor = request.user.doctor_profile
    form = AffiliationRequestForm(request.POST or None, doctor=doctor)
    if request.method == "POST" and form.is_valid():
        aff = Affiliation.objects.create(doctor=doctor, hospital=form.cleaned_data["hospital"])
        _notify_hospital(aff)
        messages.success(request, f"Request sent to {aff.hospital.name}.")
        return redirect("doctor:requests")
    return render(request, "doctors/requests.html", {"active": "requests", "form": form, "items": doctor.affiliations.select_related("hospital")})
