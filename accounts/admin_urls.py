from django.urls import path

from . import admin_views as v
from . import password_views as pw
from . import views

app_name = "adminportal"

urlpatterns = [
    path("", views.portal_home, {"portal": "admin"}, name="home"),
    path("login/", views.portal_login, {"portal": "admin"}, name="login"),
    path("forgot-password/", pw.PortalPasswordResetView.as_view(), {"portal": "admin"}, name="password_reset"),
    path("forgot-password/sent/", pw.PortalPasswordResetDoneView.as_view(), {"portal": "admin"}, name="password_reset_done"),
    path("reset-password/done/", pw.PortalPasswordResetCompleteView.as_view(), {"portal": "admin"}, name="password_reset_complete"),
    path("reset-password/<uidb64>/<token>/", pw.PortalPasswordResetConfirmView.as_view(), {"portal": "admin"}, name="password_reset_confirm"),
    path("dashboard/", v.dashboard, name="dashboard"),
    path("hospital-requests/", v.hospital_requests, name="hospital_requests"),
    path("hospitals/", v.hospitals, name="hospitals"),
    path("hospitals/<int:pk>/", v.hospital_detail, name="hospital_detail"),
    path("hospitals/<int:pk>/approve/", v.hospital_decide, {"decision": "approve"}, name="hospital_approve"),
    path("hospitals/<int:pk>/reject/", v.hospital_decide, {"decision": "reject"}, name="hospital_reject"),
    path("hospitals/<int:pk>/deactivate/", v.hospital_visibility, {"action": "deactivate"}, name="hospital_deactivate"),
    path("hospitals/<int:pk>/reactivate/", v.hospital_visibility, {"action": "reactivate"}, name="hospital_reactivate"),
    path("doctors/", v.doctors, name="doctors"),
    path("patients/", v.patients, name="patients"),
    path("reviews/", v.reviews, name="reviews"),
    path("reviews/<int:pk>/dismiss/", v.review_action, {"action": "dismiss"}, name="review_dismiss"),
    path("reviews/<int:pk>/hide/", v.review_action, {"action": "hide"}, name="review_hide"),
    path("reviews/<int:pk>/restore/", v.review_action, {"action": "restore"}, name="review_restore"),
    path("reports/", v.reports, name="reports"),
    path("settings/", v.settings_page, name="settings"),
]
