from django.contrib import messages
from django.contrib.auth import login
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import hospital_any, hospital_required
from accounts import emails
from accounts.models import ApprovalLog, RegistrationStatus, User
from accounts.utils import log_action, notify
from core.forms import RejectForm
from doctors.models import Affiliation
from services.models import TEST_CATEGORIES, MedicalService, ServicePrice

from .forms import (AffiliationDetailsForm, DepartmentForm, FacilityForm, HospitalProfileForm,
                    HospitalRegistrationForm, HospitalResubmitForm, ServicePriceForm, save_documents)
from .models import Department, Facility, HospitalProfile, OperationalStatus

Status = RegistrationStatus


def register(request):
    if request.user.is_authenticated:
        return redirect(request.user.home_url)
    form = HospitalRegistrationForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        log_action(user, ApprovalLog.Action.SUBMITTED, "HOSPITAL", user.hospital_profile.pk, user.hospital_profile.name)
        for admin in User.objects.filter(role=User.Role.ADMIN, is_active=True):
            notify(admin, f"New hospital registration: {user.hospital_profile.name}", "/admin-portal/hospital-requests/")
        emails.hospital_registered(user.hospital_profile)
        login(request, user)
        messages.success(request, "Registration submitted. An administrator will verify your credentials.")
        return redirect("hospital:status")
    return render(request, "hospitals/register.html", {"form": form})


@hospital_any
def status(request):
    hospital = request.user.hospital_profile
    if hospital.status == Status.APPROVED:
        return redirect("hospital:dashboard")
    form = None
    if hospital.status == Status.REJECTED:
        form = HospitalResubmitForm(request.POST or None, request.FILES or None, instance=hospital)
        if request.method == "POST" and form.is_valid():
            with transaction.atomic():
                hospital = form.save(commit=False)
                hospital.status, hospital.rejection_reason = Status.PENDING, ""
                hospital.reviewed_by = hospital.reviewed_at = None
                hospital.save()
                save_documents(hospital, form.cleaned_data["documents"])
                log_action(request.user, ApprovalLog.Action.RESUBMITTED, "HOSPITAL", hospital.pk, hospital.name)
            messages.success(request, "Your registration was resubmitted for review.")
            return redirect("hospital:status")
    return render(request, "hospitals/status.html", {"hospital": hospital, "form": form, "documents": hospital.documents.all()})


@hospital_required
def dashboard(request):
    hospital = request.user.hospital_profile
    affs = hospital.affiliations.select_related("doctor__user", "department")
    ctx = {
        "active": "overview", "hospital": hospital,
        "total_doctors": affs.filter(status=Status.APPROVED, operational_status=OperationalStatus.ACTIVE).count(),
        "department_count": hospital.departments.count(),
        "service_count": hospital.service_prices.count(),
        "pending_count": affs.filter(status=Status.PENDING).count(),
        "fees": hospital.service_prices.select_related("service").order_by("service__category", "service__name")[:6],
        "recent_requests": affs.order_by("-applied_at")[:4],
        "notifications": request.user.notifications.all()[:4],
    }
    return render(request, "hospitals/dashboard.html", ctx)


@hospital_required
def profile(request):
    hospital = request.user.hospital_profile
    form = HospitalProfileForm(request.POST or None, instance=hospital)
    if request.method == "POST" and form.is_valid():
        form.save()
        request.user.full_name, request.user.phone = hospital.name, hospital.phone
        request.user.save(update_fields=["full_name", "phone"])
        messages.success(request, "Hospital profile updated.")
        return redirect("hospital:profile")
    return render(request, "hospitals/profile.html", {"active": "profile", "hospital": hospital, "form": form, "documents": hospital.documents.all()})


# ---------------------------------------------------------------- departments & facilities
def _crud(request, model, form_class, pk, cfg):
    hospital = request.user.hospital_profile
    instance = get_object_or_404(model, pk=pk, hospital=hospital) if pk else None  # own records only
    form = form_class(request.POST or None, instance=instance, hospital=hospital)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.hospital = hospital
        obj.save()
        messages.success(request, f"{cfg['noun'].capitalize()} {'updated' if instance else 'added'}.")
        return redirect(cfg["list_url"])
    return render(request, "hospitals/crud.html", {
        "active": cfg["active"], "items": model.objects.filter(hospital=hospital), "form": form,
        "editing": instance, **cfg,
    })


@hospital_required
def departments(request, pk=None):
    cfg = dict(noun="department", plural="Departments", active="departments", list_url="hospital:departments",
               edit_url="hospital:department_edit", delete_url="hospital:department_delete",
               subtitle="Departments patients can find at your hospital.")
    return _crud(request, Department, DepartmentForm, pk, cfg)


@hospital_required
def facilities(request, pk=None):
    cfg = dict(noun="facility", plural="Facilities", active="facilities", list_url="hospital:facilities",
               edit_url="hospital:facility_edit", delete_url="hospital:facility_delete",
               subtitle="Amenities and facilities available to patients and visitors.")
    return _crud(request, Facility, FacilityForm, pk, cfg)


@hospital_required
@require_POST
def department_delete(request, pk):
    get_object_or_404(Department, pk=pk, hospital=request.user.hospital_profile).delete()
    messages.success(request, "Department deleted.")
    return redirect("hospital:departments")


@hospital_required
@require_POST
def facility_delete(request, pk):
    get_object_or_404(Facility, pk=pk, hospital=request.user.hospital_profile).delete()
    messages.success(request, "Facility deleted.")
    return redirect("hospital:facilities")


# ---------------------------------------------------------------- services & diagnostic tests
@hospital_required
def services(request, pk=None, mode="all"):
    hospital = request.user.hospital_profile
    tests_only = mode == "tests"
    categories = [c.value for c in TEST_CATEGORIES] if tests_only else None
    items = hospital.service_prices.select_related("service")
    if tests_only:
        items = items.filter(service__category__in=categories)
    category = request.GET.get("category", "")
    if category == "TESTS" and not tests_only:  # "Tests & scans" tab inside Services & Pricing
        items = items.filter(service__category__in=[c.value for c in TEST_CATEGORIES])
    elif category and not tests_only:
        items = items.filter(service__category=category)
    instance = get_object_or_404(items, pk=pk) if pk else None  # own records only
    form = ServicePriceForm(request.POST or None, hospital=hospital, categories=categories, instance=instance)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Price updated." if instance else "Service added.")
        return redirect("hospital:tests" if tests_only else "hospital:services")
    return render(request, "hospitals/services.html", {
        "active": "tests" if tests_only else "services", "items": items, "form": form, "editing": instance,
        "tests_only": tests_only, "categories": MedicalService.Category.choices, "category": category,
        "catalog": MedicalService.objects.filter(category__in=categories) if tests_only else MedicalService.objects.all(),
    })


@hospital_required
@require_POST
def service_delete(request, pk):
    get_object_or_404(ServicePrice, pk=pk, hospital=request.user.hospital_profile).delete()
    messages.success(request, "Service removed.")
    return redirect(request.POST.get("next") if request.POST.get("next") in ("/hospital/tests/", "/hospital/services/") else "hospital:services")


# ---------------------------------------------------------------- doctors & affiliation requests
@hospital_required
def doctors(request):
    hospital = request.user.hospital_profile
    rows = hospital.affiliations.filter(status=Status.APPROVED).select_related("doctor__user", "department")
    for aff in rows:
        aff.form = AffiliationDetailsForm(hospital=hospital, initial={"department": aff.department_id, "consultation_fee": aff.consultation_fee})
        for field in aff.form.fields.values():  # inputs live in table cells, the <form> is elsewhere
            field.widget.attrs["form"] = f"aff-{aff.pk}"
    return render(request, "hospitals/doctors.html", {"active": "doctors", "rows": rows})


@hospital_required
def doctor_visibility(request, pk, action):
    """Deactivate / reactivate one of THIS hospital's approved doctors. GET = confirmation page, POST = do it.

    Only `operational_status` of the affiliation changes: the doctor's account, approval status,
    documents and the affiliation record itself are untouched. The lookup is scoped to the logged-in
    hospital, so another hospital's affiliation id gives a 404.
    """
    hospital = request.user.hospital_profile
    aff = get_object_or_404(Affiliation.objects.select_related("doctor__user"), pk=pk, hospital=hospital, status=Status.APPROVED)
    deactivate = action == "deactivate"
    target = OperationalStatus.DEACTIVATED if deactivate else OperationalStatus.ACTIVE
    if aff.operational_status == target:
        messages.info(request, f"Dr. {aff.doctor.name} is already {aff.get_operational_status_display().lower()}.")
        return redirect("hospital:doctors")
    if request.method == "POST":
        with transaction.atomic():
            # Lock + re-check: only a genuine change notifies / e-mails the doctor (never on a repeated submit).
            aff = Affiliation.objects.select_for_update().select_related("doctor__user").get(pk=aff.pk)
            if aff.operational_status == target:
                messages.info(request, f"Dr. {aff.doctor.name} is already {aff.get_operational_status_display().lower()}.")
                return redirect("hospital:doctors")
            aff.operational_status = target
            aff.operational_changed_at, aff.operational_changed_by = timezone.now(), request.user
            aff.save(update_fields=["operational_status", "operational_changed_at", "operational_changed_by"])
            notify(aff.doctor.user,
                   f"{hospital.name} deactivated your affiliation. Patients no longer see you at this hospital."
                   if deactivate else f"{hospital.name} reactivated your affiliation.", "/doctor/affiliations/")
            (emails.affiliation_deactivated if deactivate else emails.affiliation_reactivated)(aff)
        messages.success(request, f"Dr. {aff.doctor.name} was {'deactivated' if deactivate else 'reactivated'}.")
        return redirect("hospital:doctors")
    if deactivate:
        lines = [f"Patients will no longer see Dr. {aff.doctor.name} at {hospital.name} (search results, your hospital page and doctor profile).",
                 "The doctor's account, verification and history are kept, and the affiliation is not deleted.",
                 "You can reactivate the doctor at any time."]
    else:
        lines = [f"Dr. {aff.doctor.name} becomes visible to patients again at {hospital.name}.",
                 "This works only while your hospital itself is active (the administrator controls that)."]
    return render(request, "confirm_action.html", {
        "active": "doctors", "title": f"{'Deactivate' if deactivate else 'Reactivate'} doctor",
        "heading": f"{'Deactivate' if deactivate else 'Reactivate'} Dr. {aff.doctor.name}?", "lines": lines,
        "confirm_label": "Yes, deactivate" if deactivate else "Yes, reactivate", "danger": deactivate,
        "cancel_url": reverse("hospital:doctors"),
    })


@hospital_required
@require_POST
def doctor_update(request, pk):
    hospital = request.user.hospital_profile
    aff = get_object_or_404(Affiliation, pk=pk, hospital=hospital, status=Status.APPROVED)
    form = AffiliationDetailsForm(request.POST, hospital=hospital)
    if form.is_valid():
        aff.department, aff.consultation_fee = form.cleaned_data["department"], form.cleaned_data["consultation_fee"]
        aff.save(update_fields=["department", "consultation_fee"])
        messages.success(request, f"Updated details for Dr. {aff.doctor.name}.")
    else:
        messages.error(request, "Enter a valid consultation fee.")
    return redirect("hospital:doctors")


@hospital_required
def affiliations(request):
    hospital = request.user.hospital_profile
    all_affs = hospital.affiliations.select_related("doctor__user").prefetch_related("doctor__documents")
    pending = list(all_affs.filter(status=Status.PENDING).order_by("applied_at"))
    for aff in pending:
        aff.approve_form = AffiliationDetailsForm(hospital=hospital)
        aff.reject_form = RejectForm()
    history = all_affs.exclude(status=Status.PENDING).order_by("-decided_at")
    return render(request, "hospitals/affiliations.html", {
        "active": "affiliations", "pending": pending, "history": history,
        "hospital_deactivated": hospital.operational_status == OperationalStatus.DEACTIVATED,
    })


DEACTIVATED_MESSAGE = ("Your hospital is currently deactivated. The administrator must reactivate it "
                       "before you can approve or reject doctor affiliation requests.")


@hospital_required
@require_POST
def affiliation_decide(request, pk, decision):
    """Only the hospital that received the request may decide it (lookup is scoped to this hospital).

    A DEACTIVATED hospital may see its requests but may not decide them. This is enforced here in the
    backend (not just by disabled buttons), both before and again inside the locked transaction.
    """
    hospital = request.user.hospital_profile
    aff = get_object_or_404(Affiliation.objects.select_related("doctor__user"), pk=pk, hospital=hospital)
    if hospital.operational_status == OperationalStatus.DEACTIVATED:
        messages.error(request, DEACTIVATED_MESSAGE)
        return redirect("hospital:affiliations")
    if aff.status != Status.PENDING:
        messages.info(request, "This request has already been decided.")
        return redirect("hospital:affiliations")
    doctor_user = aff.doctor.user
    details = reason = None
    if decision == "approve":
        details = AffiliationDetailsForm(request.POST, hospital=hospital)
        if not details.is_valid():
            messages.error(request, "Please enter a valid consultation fee.")
            return redirect("hospital:affiliations")
    else:
        form = RejectForm(request.POST)
        if not form.is_valid():
            messages.error(request, "A reason (at least 5 characters) is required to reject a request.")
            return redirect("hospital:affiliations")
        reason = form.cleaned_data["reason"]
    with transaction.atomic():
        # Lock order: hospital, then affiliation. Re-check both, so a concurrent admin deactivation or a
        # double submit cannot slip through (and nobody is notified / e-mailed twice).
        locked_hospital = HospitalProfile.objects.select_for_update().get(pk=hospital.pk)
        if locked_hospital.operational_status == OperationalStatus.DEACTIVATED:
            messages.error(request, DEACTIVATED_MESSAGE)
            return redirect("hospital:affiliations")
        aff = Affiliation.objects.select_for_update().select_related("doctor__user", "hospital").get(pk=aff.pk)
        if aff.status != Status.PENDING:
            messages.info(request, "This request has already been decided.")
            return redirect("hospital:affiliations")
        if decision == "approve":
            aff.status, aff.rejection_reason = Status.APPROVED, ""
            aff.department, aff.consultation_fee = details.cleaned_data["department"], details.cleaned_data["consultation_fee"]
            aff.decided_at, aff.decided_by = timezone.now(), request.user
            aff.save()
            log_action(request.user, ApprovalLog.Action.APPROVED, "DOCTOR_AFFILIATION", aff.pk, f"Dr. {doctor_user.full_name} @ {hospital.name}")
            notify(doctor_user, f"{hospital.name} approved your registration.", "/doctor/dashboard/")
            emails.affiliation_approved(aff)
        else:
            aff.status, aff.rejection_reason = Status.REJECTED, reason
            aff.decided_at, aff.decided_by = timezone.now(), request.user
            aff.save()
            log_action(request.user, ApprovalLog.Action.REJECTED, "DOCTOR_AFFILIATION", aff.pk, f"Dr. {doctor_user.full_name} @ {hospital.name}", aff.rejection_reason)
            notify(doctor_user, f"{hospital.name} rejected your request.", "/doctor/status/")
            emails.affiliation_rejected(aff)
    if decision == "approve":
        messages.success(request, f"Dr. {doctor_user.full_name} was approved and linked to your hospital.")
    else:
        messages.success(request, f"Request from Dr. {doctor_user.full_name} was rejected.")
    return redirect("hospital:affiliations")
