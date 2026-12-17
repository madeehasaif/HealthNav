from django.urls import path

from accounts import password_views as pw
from accounts import views as account_views

from . import views

app_name = "patient"

urlpatterns = [
    path("", account_views.portal_home, {"portal": "patient"}, name="home"),
    path("login/", account_views.portal_login, {"portal": "patient"}, name="login"),
    path("forgot-password/", pw.PortalPasswordResetView.as_view(), {"portal": "patient"}, name="password_reset"),
    path("forgot-password/sent/", pw.PortalPasswordResetDoneView.as_view(), {"portal": "patient"}, name="password_reset_done"),
    path("reset-password/done/", pw.PortalPasswordResetCompleteView.as_view(), {"portal": "patient"}, name="password_reset_complete"),
    path("reset-password/<uidb64>/<token>/", pw.PortalPasswordResetConfirmView.as_view(), {"portal": "patient"}, name="password_reset_confirm"),
    path("register/", views.register, name="register"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("profile/", views.profile, name="profile"),
]
