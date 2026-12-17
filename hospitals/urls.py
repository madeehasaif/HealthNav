from django.urls import path

from accounts import password_views as pw
from accounts import views as account_views

from . import views

app_name = "hospital"

urlpatterns = [
    path("", account_views.portal_home, {"portal": "hospital"}, name="home"),
    path("login/", account_views.portal_login, {"portal": "hospital"}, name="login"),
    path("forgot-password/", pw.PortalPasswordResetView.as_view(), {"portal": "hospital"}, name="password_reset"),
    path("forgot-password/sent/", pw.PortalPasswordResetDoneView.as_view(), {"portal": "hospital"}, name="password_reset_done"),
    path("reset-password/done/", pw.PortalPasswordResetCompleteView.as_view(), {"portal": "hospital"}, name="password_reset_complete"),
    path("reset-password/<uidb64>/<token>/", pw.PortalPasswordResetConfirmView.as_view(), {"portal": "hospital"}, name="password_reset_confirm"),
    path("register/", views.register, name="register"),
    path("status/", views.status, name="status"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("profile/", views.profile, name="profile"),
    path("departments/", views.departments, name="departments"),
    path("departments/<int:pk>/edit/", views.departments, name="department_edit"),
    path("departments/<int:pk>/delete/", views.department_delete, name="department_delete"),
    path("facilities/", views.facilities, name="facilities"),
    path("facilities/<int:pk>/edit/", views.facilities, name="facility_edit"),
    path("facilities/<int:pk>/delete/", views.facility_delete, name="facility_delete"),
    path("services/", views.services, name="services"),
    path("services/<int:pk>/edit/", views.services, name="service_edit"),
    path("services/<int:pk>/delete/", views.service_delete, name="service_delete"),
    path("tests/", views.services, {"mode": "tests"}, name="tests"),
    path("tests/<int:pk>/edit/", views.services, {"mode": "tests"}, name="test_edit"),
    path("doctors/", views.doctors, name="doctors"),
    path("doctors/<int:pk>/update/", views.doctor_update, name="doctor_update"),
    path("doctors/<int:pk>/deactivate/", views.doctor_visibility, {"action": "deactivate"}, name="doctor_deactivate"),
    path("doctors/<int:pk>/reactivate/", views.doctor_visibility, {"action": "reactivate"}, name="doctor_reactivate"),
    path("affiliations/", views.affiliations, name="affiliations"),
    path("affiliations/<int:pk>/approve/", views.affiliation_decide, {"decision": "approve"}, name="affiliation_approve"),
    path("affiliations/<int:pk>/reject/", views.affiliation_decide, {"decision": "reject"}, name="affiliation_reject"),
]
