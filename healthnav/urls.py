from django.urls import include, path

handler403 = "core.views.error_403"
handler404 = "core.views.error_404"

urlpatterns = [
    path("", include("core.urls")),
    path("patient/", include("patients.urls")),
    path("doctor/", include("doctors.urls")),
    path("hospital/", include("hospitals.urls")),
    path("admin-portal/", include("accounts.admin_urls")),
    path("reviews/", include("reviews.urls")),
]
