import mimetypes
import os

from django.contrib import messages
from django.contrib.auth import authenticate, login
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Exists, F, Max, Min, OuterRef, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render

from accounts.models import RegistrationStatus, User
from doctors.models import Affiliation, DoctorDocument, DoctorProfile
from hospitals.models import HospitalDocument, HospitalProfile, OperationalStatus
from reviews.forms import ReportForm, ReviewForm
from reviews.models import Review
from reviews.utils import rating_annotations
from services.models import TEST_CATEGORIES, MedicalService, ServicePrice

from .forms import LoginForm
from .utils import paginate

APPROVED = RegistrationStatus.APPROVED
ACTIVE = OperationalStatus.ACTIVE


# ------------------------------------------------------------------ public pages
def landing(request):
    return render(request, "core/landing.html", {
        "hospital_total": HospitalProfile.objects.listed().count(),
        "doctor_total": DoctorProfile.objects.public().count(),
    })


def about(request):
    return render(request, "core/about.html")


def welcome(request):
    """Join / login chooser (second screen of the design)."""
    if request.user.is_authenticated:
        return redirect(request.user.home_url)
    form = LoginForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = authenticate(request, username=form.cleaned_data["email"], password=form.cleaned_data["password"])
        if user is not None and user.role != User.Role.ADMIN:  # administrators use their own portal
            login(request, user)
            return redirect(user.home_url)
        form.add_error(None, "Invalid email or password.")
    return render(request, "core/welcome.html", {"form": form})


def error_403(request, exception=None):
    return render(request, "core/error.html", {"code": 403, "title": "You can’t open this page", "message": "This area belongs to a different portal or account type."}, status=403)


def error_404(request, exception=None):
    return render(request, "core/error.html", {"code": 404, "title": "Page not found", "message": "The page you’re looking for doesn’t exist or is no longer available."}, status=404)


@login_required
def notifications(request):
    items = list(request.user.notifications.all()[:50])
    request.user.notifications.filter(is_read=False).update(is_read=True)
    return render(request, "core/notifications.html", {"items": items, "active": ""})


# ------------------------------------------------------------------ discovery (real database queries)
def search(request):
    q = request.GET.get("q", "").strip()
    hospitals = doctors = services = []
    if q:
        hospitals = HospitalProfile.objects.public().filter(
            Q(name__icontains=q) | Q(city__icontains=q) | Q(departments__name__icontains=q)
            | Q(facilities__name__icontains=q) | Q(service_prices__service__name__icontains=q)
        ).distinct()[:8]
        doctors = DoctorProfile.objects.public().filter(
            Q(user__full_name__icontains=q) | Q(specialization__icontains=q) | Q(treatments__icontains=q)
        )[:8]
        services = MedicalService.objects.filter(name__icontains=q, prices__hospital__status=APPROVED, prices__hospital__operational_status=ACTIVE).annotate(
            low=Min("prices__price"), high=Max("prices__price"), n=Count("prices")).distinct()[:10]
    return render(request, "core/search.html", {"q": q, "hospitals": hospitals, "doctors": doctors, "services": services, "active": "dashboard"})


def hospital_list(request):
    qs = HospitalProfile.objects.public().prefetch_related("departments")
    q, city, dept, sort = (request.GET.get(k, "").strip() for k in ("q", "city", "department", "sort"))
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(departments__name__icontains=q) | Q(facilities__name__icontains=q)).distinct()
    if city:
        qs = qs.filter(city__iexact=city)
    if dept:
        qs = qs.filter(departments__name__iexact=dept).distinct()
    if sort == "name":
        qs = qs.order_by("name")
    elif sort == "doctors":
        qs = qs.annotate(doctor_count=Count("affiliations", filter=Q(affiliations__status=APPROVED, affiliations__operational_status=ACTIVE), distinct=True)).order_by("-doctor_count", "name")
    else:
        qs = qs.order_by(F("avg_rating").desc(nulls_last=True), "name")
    page, qstring = paginate(request, qs)
    approved = HospitalProfile.objects.listed()
    from hospitals.models import Department
    return render(request, "core/hospital_list.html", {
        "page": page, "qstring": qstring, "q": q, "city": city, "dept": dept, "sort": sort, "active": "hospitals",
        "cities": approved.order_by("city").values_list("city", flat=True).distinct(),
        "departments": Department.objects.filter(hospital__status=APPROVED, hospital__operational_status=ACTIVE).order_by("name").values_list("name", flat=True).distinct(),
    })


def hospital_detail(request, pk):
    hospital = get_object_or_404(HospitalProfile.objects.public(), pk=pk)
    reviews = hospital.reviews.filter(is_hidden=False).select_related("patient")
    my_review = reviews.filter(patient=request.user).first() if request.user.is_authenticated and request.user.role == User.Role.PATIENT else None
    affs = hospital.affiliations.visible().select_related("doctor__user", "department")
    prices = hospital.service_prices.select_related("service").order_by("service__category", "service__name")
    grouped = {}
    for p in prices:
        grouped.setdefault(p.service.get_category_display(), []).append(p)
    return render(request, "core/hospital_detail.html", {
        "hospital": hospital, "reviews": reviews, "my_review": my_review, "affs": affs, "grouped": grouped,
        "departments": hospital.departments.all(), "facilities": hospital.facilities.all(),
        "review_form": ReviewForm(initial={"rating": my_review.rating if my_review else None, "comment": my_review.comment if my_review else ""}),
        "report_form": ReportForm(), "active": "hospitals",
        "is_owner": request.user.is_authenticated and hospital.user_id == request.user.id,
    })


def doctor_list(request):
    qs = DoctorProfile.objects.public().select_related("user")
    q, spec, city, hosp, sort = (request.GET.get(k, "").strip() for k in ("q", "specialization", "city", "hospital", "sort"))
    if q:
        qs = qs.filter(Q(user__full_name__icontains=q) | Q(specialization__icontains=q) | Q(treatments__icontains=q) | Q(qualifications__icontains=q))
    if spec:
        qs = qs.filter(specialization__iexact=spec)
    if city or hosp:
        aff = Affiliation.objects.visible().filter(doctor=OuterRef("pk"))
        if city:
            aff = aff.filter(hospital__city__iexact=city)
        if hosp.isdigit():
            aff = aff.filter(hospital_id=int(hosp))
        qs = qs.filter(Exists(aff))
    order = {"experience": [F("experience_years").desc(), "user__full_name"], "fee": [F("min_fee").asc(nulls_last=True), "user__full_name"], "name": ["user__full_name"]}
    qs = qs.order_by(*order.get(sort, [F("avg_rating").desc(nulls_last=True), "-experience_years"]))
    qs = qs.prefetch_related("affiliations__hospital")
    page, qstring = paginate(request, qs)
    return render(request, "core/doctor_list.html", {
        "page": page, "qstring": qstring, "q": q, "spec": spec, "city": city, "hosp": hosp, "sort": sort, "active": "doctors",
        "specializations": DoctorProfile.objects.public().order_by("specialization").values_list("specialization", flat=True).distinct(),
        "cities": HospitalProfile.objects.listed().order_by("city").values_list("city", flat=True).distinct(),
        "hospitals": HospitalProfile.objects.listed().order_by("name"),
    })


def doctor_detail(request, pk):
    doctor = get_object_or_404(DoctorProfile.objects.public().select_related("user"), pk=pk)
    affs = doctor.affiliations.visible().select_related("hospital", "department")
    reviews = doctor.reviews.filter(is_hidden=False).select_related("patient")
    my_review = reviews.filter(patient=request.user).first() if request.user.is_authenticated and request.user.role == User.Role.PATIENT else None
    return render(request, "core/doctor_detail.html", {
        "doctor": doctor, "affs": affs, "reviews": reviews, "my_review": my_review, "active": "doctors",
        "review_form": ReviewForm(initial={"rating": my_review.rating if my_review else None, "comment": my_review.comment if my_review else ""}),
        "report_form": ReportForm(),
    })


def _service_overview(request, categories, active, title, intro):
    """Shared by 'Compare Services' (all categories) and 'Diagnostic Tests' (tests & scans only)."""
    q, city, category = (request.GET.get(k, "").strip() for k in ("q", "city", "category"))
    base = ServicePrice.objects.filter(hospital__status=APPROVED, hospital__operational_status=ACTIVE)
    if categories:
        base = base.filter(service__category__in=categories)
    elif category == "TESTS":  # "All tests & scans" option of Compare Services
        base = base.filter(service__category__in=[c.value for c in TEST_CATEGORIES])
    elif category:
        base = base.filter(service__category=category)
    if city:
        base = base.filter(hospital__city__iexact=city)
    if q:
        base = base.filter(service__name__icontains=q)
    selected = None
    sid = request.GET.get("service", "")
    if sid.isdigit():
        selected = MedicalService.objects.filter(pk=int(sid)).first()
        if selected and categories and selected.category not in categories:
            selected = None
    ctx = {"q": q, "city": city, "category": category, "active": active, "title": title, "intro": intro,
           "restrict": bool(categories), "categories": MedicalService.Category.choices,
           "cities": HospitalProfile.objects.listed().order_by("city").values_list("city", flat=True).distinct(),
           "selected": selected}
    if selected:
        rows = list(base.filter(service=selected).select_related("hospital").annotate(**rating_annotations("hospital", outer="hospital_id")).order_by("price", "hospital__name"))
        prices = [r.price for r in rows]
        if prices:
            lo, hi = min(prices), max(prices)
            for r in rows:
                r.is_cheapest = r.price == lo
            ctx.update(low=lo, high=hi, avg=sum(prices) / len(prices), savings=hi - lo)
        ctx["rows"] = rows
    else:
        overview = (base.values("service_id", "service__name", "service__category")
                    .annotate(low=Min("price"), high=Max("price"), n=Count("hospital", distinct=True))
                    .order_by("service__category", "service__name"))
        ctx["page"], ctx["qstring"] = paginate(request, overview, 15)
    return ctx


def compare(request):
    ctx = _service_overview(request, None, "compare", "Compare Services", "Compare consultation fees, tests, scans and procedures across hospitals.")
    return render(request, "core/compare.html", ctx)


def tests(request):
    ctx = _service_overview(request, [c.value for c in TEST_CATEGORIES], "tests", "Diagnostic Tests", "Blood tests, scans and imaging prices from hospitals near you.")
    return render(request, "core/compare.html", ctx)


# ------------------------------------------------------------------ protected document downloads
def _send(field_file, original_name):
    if not field_file or not os.path.exists(field_file.path):
        raise Http404
    ctype = mimetypes.guess_type(original_name)[0] or "application/octet-stream"
    resp = FileResponse(open(field_file.path, "rb"), content_type=ctype)
    resp["Content-Disposition"] = f'inline; filename="{os.path.basename(original_name)}"'
    return resp


@login_required
def hospital_document(request, pk):
    doc = get_object_or_404(HospitalDocument.objects.select_related("hospital"), pk=pk)
    user = request.user
    if not (user.role == User.Role.ADMIN or (user.role == User.Role.HOSPITAL and doc.hospital.user_id == user.id)):
        raise PermissionDenied
    return _send(doc.file, doc.original_name)


@login_required
def doctor_document(request, pk):
    """Visible to the doctor and to hospitals the doctor applied to; never to the administrator."""
    doc = get_object_or_404(DoctorDocument.objects.select_related("doctor"), pk=pk)
    user = request.user
    allowed = (user.role == User.Role.DOCTOR and doc.doctor.user_id == user.id) or (
        user.role == User.Role.HOSPITAL and Affiliation.objects.filter(doctor=doc.doctor, hospital__user=user).exists()
    )
    if not allowed:
        raise PermissionDenied
    return _send(doc.file, doc.original_name)
