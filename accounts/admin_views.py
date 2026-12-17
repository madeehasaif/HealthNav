"""Administrator portal. The administrator verifies HOSPITALS only; doctors are approved by hospitals."""
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.db import transaction
from django.urls import reverse
from django.db.models import Avg, Case, Count, IntegerField, Q, When
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.forms import RejectForm
from core.utils import paginate
from doctors.models import Affiliation, DoctorProfile
from hospitals.models import HospitalProfile, OperationalStatus
from reviews.models import Review

from .decorators import admin_required
from .forms import AdminProfileForm, StyledPasswordChangeForm
from . import emails
from .models import ApprovalLog, RegistrationStatus, User
from .utils import log_action, notify

Status = RegistrationStatus


@admin_required
def dashboard(request):
    hospitals = HospitalProfile.objects.all()
    counts = hospitals.aggregate(
        total=Count("pk"),
        approved=Count("pk", filter=Q(status=Status.APPROVED)),
        pending=Count("pk", filter=Q(status=Status.PENDING)),
        rejected=Count("pk", filter=Q(status=Status.REJECTED)),
    )
    ctx = {
        "active": "overview", **counts,
        "doctor_total": DoctorProfile.objects.count(),
        "patient_total": User.objects.filter(role=User.Role.PATIENT).count(),
        "recent": hospitals.select_related("user").order_by(Case(When(status=Status.PENDING, then=0), default=1, output_field=IntegerField()), "-submitted_at")[:6],
        "reported_total": Review.objects.filter(is_reported=True, is_hidden=False).count(),
    }
    return render(request, "adminportal/dashboard.html", ctx)


@admin_required
def hospital_requests(request):
    tab = request.GET.get("status", "PENDING").upper()
    if tab not in Status.values:
        tab = "PENDING"
    q = request.GET.get("q", "").strip()
    qs = HospitalProfile.objects.filter(status=tab).select_related("user")
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(city__icontains=q) | Q(license_number__icontains=q))
    page, qstring = paginate(request, qs.order_by("-submitted_at"), 10)
    tabs = [(v, l, HospitalProfile.objects.filter(status=v).count()) for v, l in Status.choices]
    return render(request, "adminportal/hospital_requests.html", {"active": "requests", "page": page, "qstring": qstring, "tab": tab, "tabs": tabs, "q": q})


@admin_required
def hospital_detail(request, pk):
    hospital = get_object_or_404(HospitalProfile.objects.select_related("user", "reviewed_by"), pk=pk)
    return render(request, "adminportal/hospital_detail.html", {
        "active": "requests" if hospital.status != Status.APPROVED else "hospitals", "hospital": hospital,
        "documents": hospital.documents.all(), "reject_form": RejectForm(),
        "affiliations": hospital.affiliations.select_related("doctor__user"),
        "history": ApprovalLog.objects.filter(target_type="HOSPITAL", target_id=hospital.pk)[:10],
    })


@admin_required
@require_POST
def hospital_decide(request, pk, decision):
    hospital = get_object_or_404(HospitalProfile.objects.select_related("user"), pk=pk)
    if hospital.status != Status.PENDING:
        messages.info(request, f"{hospital.name} has already been {hospital.get_status_display().lower()}.")
        return redirect("adminportal:hospital_detail", pk=pk)
    reason = ""
    if decision != "approve":
        form = RejectForm(request.POST)
        if not form.is_valid():
            messages.error(request, "A rejection reason (at least 5 characters) is required.")
            return redirect("adminportal:hospital_detail", pk=pk)
        reason = form.cleaned_data["reason"]
    with transaction.atomic():
        # Lock the row and re-check, so a double click / second tab cannot decide (or e-mail) twice.
        hospital = HospitalProfile.objects.select_for_update().select_related("user").get(pk=pk)
        if hospital.status != Status.PENDING:
            messages.info(request, f"{hospital.name} has already been {hospital.get_status_display().lower()}.")
            return redirect("adminportal:hospital_detail", pk=pk)
        if decision == "approve":
            hospital.status, hospital.rejection_reason = Status.APPROVED, ""
            hospital.reviewed_by, hospital.reviewed_at = request.user, timezone.now()
            hospital.save()
            log_action(request.user, ApprovalLog.Action.APPROVED, "HOSPITAL", hospital.pk, hospital.name)
            notify(hospital.user, "Your hospital was approved. Your dashboard is now active.", "/hospital/dashboard/")
            emails.hospital_approved(hospital)
        else:
            hospital.status, hospital.rejection_reason = Status.REJECTED, reason
            hospital.reviewed_by, hospital.reviewed_at = request.user, timezone.now()
            hospital.save()
            log_action(request.user, ApprovalLog.Action.REJECTED, "HOSPITAL", hospital.pk, hospital.name, hospital.rejection_reason)
            notify(hospital.user, "Your hospital registration was rejected. See the reason on your status page.", "/hospital/status/")
            emails.hospital_rejected(hospital)
    if decision == "approve":
        messages.success(request, f"{hospital.name} was approved and its account is now active.")
    else:
        messages.success(request, f"{hospital.name} was rejected.")
    return redirect("adminportal:hospital_requests")


@admin_required
def hospitals(request):
    q, city = request.GET.get("q", "").strip(), request.GET.get("city", "").strip()
    state = request.GET.get("state", "").upper()
    qs = HospitalProfile.objects.filter(status=Status.APPROVED).select_related("user").annotate(
        doctor_total=Count("affiliations", filter=Q(affiliations__status=Status.APPROVED), distinct=True),
        service_total=Count("service_prices", distinct=True),
    )
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(license_number__icontains=q))
    if city:
        qs = qs.filter(city__iexact=city)
    if state in OperationalStatus.values:
        qs = qs.filter(operational_status=state)
    page, qstring = paginate(request, qs.order_by("name"), 10)
    cities = HospitalProfile.objects.filter(status=Status.APPROVED).order_by("city").values_list("city", flat=True).distinct()
    return render(request, "adminportal/hospitals.html", {"active": "hospitals", "page": page, "qstring": qstring, "q": q, "city": city, "cities": cities, "state": state})


@admin_required
def hospital_visibility(request, pk, action):
    """Deactivate / reactivate an APPROVED hospital. GET shows a confirmation page; only POST changes anything.

    This never touches the approval status and never deletes data: it only flips `operational_status`,
    which every patient-facing query checks (HospitalQuerySet.listed / AffiliationQuerySet.visible).
    """
    hospital = get_object_or_404(HospitalProfile.objects.select_related("user"), pk=pk)
    deactivate = action == "deactivate"
    target = OperationalStatus.DEACTIVATED if deactivate else OperationalStatus.ACTIVE
    if hospital.status != Status.APPROVED:
        messages.error(request, "Only approved hospitals can be deactivated or reactivated.")
        return redirect("adminportal:hospital_detail", pk=pk)
    if hospital.operational_status == target:
        messages.info(request, f"{hospital.name} is already {hospital.get_operational_status_display().lower()}.")
        return redirect("adminportal:hospitals")
    if request.method == "POST":
        with transaction.atomic():
            # Lock + re-check: only a genuine change of status notifies / e-mails (never on a repeated submit).
            hospital = HospitalProfile.objects.select_for_update().select_related("user").get(pk=pk)
            if hospital.operational_status == target or hospital.status != Status.APPROVED:
                messages.info(request, f"{hospital.name} is already {hospital.get_operational_status_display().lower()}.")
                return redirect("adminportal:hospitals")
            hospital.operational_status = target
            hospital.operational_changed_at, hospital.operational_changed_by = timezone.now(), request.user
            hospital.save(update_fields=["operational_status", "operational_changed_at", "operational_changed_by"])
            notify(hospital.user,
                   "Your hospital was deactivated by the administrator. It is hidden from patients until it is reactivated."
                   if deactivate else "Your hospital was reactivated and is visible to patients again.",
                   "/hospital/dashboard/")
            (emails.hospital_deactivated if deactivate else emails.hospital_reactivated)(hospital)
        messages.success(request, f"{hospital.name} was {'deactivated' if deactivate else 'reactivated'}.")
        return redirect("adminportal:hospitals")
    if deactivate:
        lines = ["Patients will no longer be able to find this hospital, its doctors, services, test prices or reviews.",
                 "Nothing is deleted and its approval status stays Approved. You can reactivate it at any time.",
                 "Doctors keep their own individual affiliation status."]
    else:
        lines = ["The hospital becomes visible to patients again.",
                 "Its doctors appear again only if their own affiliations are active (doctors deactivated by the hospital stay hidden)."]
    return render(request, "confirm_action.html", {
        "active": "hospitals", "title": f"{'Deactivate' if deactivate else 'Reactivate'} hospital",
        "heading": f"{'Deactivate' if deactivate else 'Reactivate'} {hospital.name}?", "lines": lines,
        "confirm_label": "Yes, deactivate" if deactivate else "Yes, reactivate", "danger": deactivate,
        "cancel_url": reverse("adminportal:hospitals"),
    })


@admin_required
def doctors(request):
    """Read-only: the administrator can see doctors and their hospital links, but cannot approve them."""
    q = request.GET.get("q", "").strip()
    qs = DoctorProfile.objects.select_related("user").prefetch_related("affiliations__hospital")
    if q:
        qs = qs.filter(Q(user__full_name__icontains=q) | Q(specialization__icontains=q) | Q(user__email__icontains=q))
    page, qstring = paginate(request, qs, 12)
    return render(request, "adminportal/doctors.html", {"active": "doctors", "page": page, "qstring": qstring, "q": q})


@admin_required
def patients(request):
    q = request.GET.get("q", "").strip()
    qs = User.objects.filter(role=User.Role.PATIENT).select_related("patient_profile").annotate(review_total=Count("reviews"))
    if q:
        qs = qs.filter(Q(full_name__icontains=q) | Q(email__icontains=q))
    page, qstring = paginate(request, qs.order_by("-date_joined"), 12)
    return render(request, "adminportal/patients.html", {"active": "patients", "page": page, "qstring": qstring, "q": q})


@admin_required
def reviews(request):
    flt = request.GET.get("filter", "all")
    qs = Review.objects.select_related("patient", "hospital", "doctor__user", "reported_by")
    if flt == "reported":
        qs = qs.filter(is_reported=True, is_hidden=False)
    elif flt == "hidden":
        qs = qs.filter(is_hidden=True)
    page, qstring = paginate(request, qs, 10)
    tabs = [("all", "All reviews", Review.objects.count()),
            ("reported", "Reported", Review.objects.filter(is_reported=True, is_hidden=False).count()),
            ("hidden", "Hidden", Review.objects.filter(is_hidden=True).count())]
    return render(request, "adminportal/reviews.html", {"active": "reviews", "page": page, "qstring": qstring, "flt": flt, "tabs": tabs})


@admin_required
@require_POST
def review_action(request, pk, action):
    review = get_object_or_404(Review, pk=pk)
    if action == "dismiss":      # report was not valid: keep the review visible
        review.is_reported, review.report_reason, review.reported_by = False, "", None
        messages.success(request, "Report dismissed. The review stays visible.")
    elif action == "hide":
        review.is_hidden, review.is_reported = True, False
        messages.success(request, "Review hidden from the public.")
    elif action == "restore":
        review.is_hidden = False
        messages.success(request, "Review restored.")
    else:
        return redirect("adminportal:reviews")
    review.save(update_fields=["is_reported", "report_reason", "reported_by", "is_hidden"])
    nxt = request.POST.get("next", "")
    return redirect(nxt if nxt.startswith("/admin-portal/") else "adminportal:reviews")


@admin_required
def reports(request):
    today = timezone.now()
    week = today - timedelta(days=7)
    by_city = list(HospitalProfile.objects.filter(status=Status.APPROVED).values("city").annotate(n=Count("pk")).order_by("-n")[:8])
    by_spec = list(DoctorProfile.objects.values("specialization").annotate(n=Count("pk")).order_by("-n")[:8])
    stars = {r["rating"]: r["n"] for r in Review.objects.filter(is_hidden=False).values("rating").annotate(n=Count("pk"))}
    ctx = {
        "active": "reports", "by_city": by_city, "by_spec": by_spec,
        "city_max": max([c["n"] for c in by_city], default=1), "spec_max": max([c["n"] for c in by_spec], default=1),
        "stars": [(i, stars.get(i, 0)) for i in range(5, 0, -1)], "star_max": max(stars.values(), default=1),
        "avg_rating": Review.objects.filter(is_hidden=False).aggregate(a=Avg("rating"))["a"],
        "new_users": User.objects.filter(date_joined__gte=week).exclude(role=User.Role.ADMIN).count(),
        "aff_pending": Affiliation.objects.filter(status=Status.PENDING).count(),
        "aff_approved": Affiliation.objects.filter(status=Status.APPROVED).count(),
        "aff_rejected": Affiliation.objects.filter(status=Status.REJECTED).count(),
        "log": ApprovalLog.objects.select_related("actor")[:15],
    }
    return render(request, "adminportal/reports.html", ctx)


@admin_required
def settings_page(request):
    profile_form = AdminProfileForm(instance=request.user)
    password_form = StyledPasswordChangeForm(request.user)
    if request.method == "POST":
        if "save_profile" in request.POST:
            profile_form = AdminProfileForm(request.POST, instance=request.user)
            if profile_form.is_valid():
                profile_form.save()
                messages.success(request, "Profile updated.")
                return redirect("adminportal:settings")
        elif "change_password" in request.POST:
            password_form = StyledPasswordChangeForm(request.user, request.POST)
            if password_form.is_valid():
                user = password_form.save()
                update_session_auth_hash(request, user)  # keep the admin logged in
                messages.success(request, "Password changed.")
                return redirect("adminportal:settings")
    return render(request, "adminportal/settings.html", {"active": "settings", "profile_form": profile_form, "password_form": password_form})
