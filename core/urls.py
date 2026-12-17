from django.contrib.auth.views import LogoutView
from django.urls import path

from . import views

urlpatterns = [
    path("", views.landing, name="landing"),
    path("about/", views.about, name="about"),
    path("welcome/", views.welcome, name="welcome"),
    path("search/", views.search, name="search"),
    path("hospitals/", views.hospital_list, name="hospital_list"),
    path("hospitals/<int:pk>/", views.hospital_detail, name="hospital_detail"),
    path("doctors/", views.doctor_list, name="doctor_list"),
    path("doctors/<int:pk>/", views.doctor_detail, name="doctor_detail"),
    path("compare/", views.compare, name="compare"),
    path("tests/", views.tests, name="tests"),
    path("notifications/", views.notifications, name="notifications"),
    path("documents/hospital/<int:pk>/", views.hospital_document, name="hospital_document"),
    path("documents/doctor/<int:pk>/", views.doctor_document, name="doctor_document"),
    path("logout/", LogoutView.as_view(), name="logout"),
]
