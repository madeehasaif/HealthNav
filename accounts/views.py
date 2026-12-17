"""Portal landing pages and login views (one per portal, each checks the user's role)."""
from django.contrib import messages
from django.contrib.auth import authenticate, login
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme

from core.forms import LoginForm

from .models import User

Role = User.Role

PORTALS = {
    "patient": {
        "role": Role.PATIENT, "title": "Patient Portal", "icon": "user", "tone": "blue",
        "tagline": "Find hospitals, compare prices and book the right care.",
        "register": "patient:register",
        "points": ["Search hospitals by city and name", "Compare test and scan prices", "Read and write reviews"],
    },
    "hospital": {
        "role": Role.HOSPITAL, "title": "Hospital Portal", "icon": "hospital", "tone": "green",
        "tagline": "Manage your profile, services, prices and doctors.",
        "register": "hospital:register",
        "points": ["Verified by the HealthNav administrator", "Publish departments, facilities and prices", "Approve doctors who join your hospital"],
    },
    "doctor": {
        "role": Role.DOCTOR, "title": "Doctor Portal", "icon": "stethoscope", "tone": "purple",
        "tagline": "Join an approved hospital and manage your professional profile.",
        "register": "doctor:register",
        "points": ["Choose an approved hospital", "Hospital reviews your credentials", "Manage your affiliations"],
    },
    "admin": {
        "role": Role.ADMIN, "title": "Administrator Portal", "icon": "shield", "tone": "navy",
        "tagline": "Verify hospitals and monitor the platform.",
        "register": None,
        "points": ["Verify hospital credentials", "Approve or reject hospital requests", "Moderate reviews and view reports"],
    },
}


def portal_home(request, portal):
    cfg = PORTALS[portal]
    if request.user.is_authenticated and request.user.role == cfg["role"]:
        return redirect(request.user.home_url)
    return render(request, "accounts/portal_home.html", {"cfg": cfg, "portal": portal})


def _safe_next(request):
    target = request.POST.get("next") or request.GET.get("next") or ""
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return target
    return ""


def portal_login(request, portal):
    cfg = PORTALS[portal]
    if request.user.is_authenticated and request.user.role == cfg["role"]:
        return redirect(request.user.home_url)
    form = LoginForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = authenticate(request, username=form.cleaned_data["email"], password=form.cleaned_data["password"])
        if user is not None and user.role == cfg["role"]:
            login(request, user)
            return redirect(_safe_next(request) or user.home_url)
        # One generic message: do not reveal whether the email exists or belongs to another portal.
        form.add_error(None, f"Invalid email or password for the {cfg['title']}.")
    return render(request, "accounts/portal_login.html", {"cfg": cfg, "portal": portal, "form": form, "next": _safe_next(request)})
