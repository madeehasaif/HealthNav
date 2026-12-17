from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST

from accounts.decorators import patient_required
from accounts.models import RegistrationStatus, User
from accounts.utils import notify
from doctors.models import DoctorProfile
from hospitals.models import HospitalProfile

from .forms import ReportForm, ReviewForm
from .models import Review


def _save_review(request, target_field, target, back):
    form = ReviewForm(request.POST)
    if form.is_valid():
        Review.objects.update_or_create(
            patient=request.user, **{target_field: target},
            defaults={"rating": form.cleaned_data["rating"], "comment": form.cleaned_data["comment"].strip(), "is_hidden": False},
        )
        messages.success(request, "Thank you! Your review was saved.")
    else:
        messages.error(request, "Please choose a rating from 1 to 5 stars.")
    return redirect(back)


@patient_required
@require_POST
def review_hospital(request, pk):
    hospital = get_object_or_404(HospitalProfile.objects.listed(), pk=pk)
    return _save_review(request, "hospital", hospital, f"/hospitals/{pk}/#reviews")


@patient_required
@require_POST
def review_doctor(request, pk):
    doctor = get_object_or_404(DoctorProfile.objects.public(), pk=pk)
    return _save_review(request, "doctor", doctor, f"/doctors/{pk}/#reviews")


@patient_required
@require_POST
def delete_review(request, pk):
    review = get_object_or_404(Review, pk=pk, patient=request.user)  # only your own review
    back = f"/hospitals/{review.hospital_id}/" if review.hospital_id else f"/doctors/{review.doctor_id}/"
    review.delete()
    messages.success(request, "Your review was deleted.")
    return redirect(back)


@require_POST
def report_review(request, pk):
    """Patients, the reviewed hospital, or the reviewed doctor may report a review to the administrator."""
    user = request.user
    if not user.is_authenticated:
        raise PermissionDenied
    review = get_object_or_404(Review, pk=pk, is_hidden=False)
    allowed = (
        (user.role == User.Role.PATIENT and review.patient_id != user.id)
        or (user.role == User.Role.HOSPITAL and review.hospital_id and review.hospital.user_id == user.id)
        or (user.role == User.Role.DOCTOR and review.doctor_id and review.doctor.user_id == user.id)
    )
    if not allowed:
        raise PermissionDenied
    form = ReportForm(request.POST)
    if form.is_valid():
        review.is_reported, review.report_reason, review.reported_by = True, form.cleaned_data["reason"], user
        review.save(update_fields=["is_reported", "report_reason", "reported_by"])
        for admin in User.objects.filter(role=User.Role.ADMIN, is_active=True):
            notify(admin, f"A review of {review.target_name} was reported.", "/admin-portal/reviews/?filter=reported")
        messages.success(request, "Thanks. The administrator will look at this review.")
    else:
        messages.error(request, "Please explain why you are reporting this review (at least 5 characters).")
    return redirect(request.POST.get("next") if (request.POST.get("next") or "").startswith("/") and not (request.POST.get("next") or "").startswith("//") else "/")
