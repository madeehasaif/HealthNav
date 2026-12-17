"""Role-based access control. Every protected view goes through one of these."""
from functools import wraps
from urllib.parse import quote

from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.urls import reverse

from .models import User

Role = User.Role

_LOGIN = {
    Role.PATIENT: "patient:login",
    Role.DOCTOR: "doctor:login",
    Role.HOSPITAL: "hospital:login",
    Role.ADMIN: "adminportal:login",
}
_STATUS = {Role.HOSPITAL: "hospital:status", Role.DOCTOR: "doctor:status"}


def role_required(role, approved=False):
    """Allow only `role`. With approved=True, pending/rejected accounts are sent to their status page."""

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            user = request.user
            if not user.is_authenticated:
                return redirect(f"{reverse(_LOGIN[role])}?next={quote(request.get_full_path())}")
            if user.role != role or not user.is_active:
                raise PermissionDenied("This area belongs to a different portal.")
            if approved and not user.dashboard_ready:
                return redirect(_STATUS[role])
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


patient_required = role_required(Role.PATIENT)
admin_required = role_required(Role.ADMIN)
hospital_required = role_required(Role.HOSPITAL, approved=True)  # approved hospitals only
hospital_any = role_required(Role.HOSPITAL)  # any status (registration status page)
doctor_required = role_required(Role.DOCTOR, approved=True)  # approved doctors only
doctor_any = role_required(Role.DOCTOR)
