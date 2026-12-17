from django.urls import path

from accounts import password_views as pw
from accounts import views as account_views

from . import views

app_name = "doctor"

urlpatterns = [
    path("", account_views.portal_home, {"portal": "doctor"}, name="home"),
    path("login/", account_views.portal_login, {"portal": "doctor"}, name="login"),
    path("forgot-password/", pw.PortalPasswordResetView.as_view(), {"portal": "doctor"}, name="password_reset"),
    path("forgot-password/sent/", pw.PortalPasswordResetDoneView.as_view(), {"portal": "doctor"}, name="password_reset_done"),
    path("reset-password/done/", pw.PortalPasswordResetCompleteView.as_view(), {"portal": "doctor"}, name="password_reset_complete"),
    path("reset-password/<uidb64>/<token>/", pw.PortalPasswordResetConfirmView.as_view(), {"portal": "doctor"}, name="password_reset_confirm"),
    path("register/", views.register, name="register"),
    path("status/", views.status, name="status"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("profile/", views.profile, name="profile"),
    path("affiliations/", views.hospital_affiliations, name="affiliations"),
    path("requests/", views.requests, name="requests"),
]
