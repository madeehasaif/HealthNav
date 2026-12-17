from django.urls import path

from . import views

urlpatterns = [
    path("hospital/<int:pk>/", views.review_hospital, name="review_hospital"),
    path("doctor/<int:pk>/", views.review_doctor, name="review_doctor"),
    path("<int:pk>/delete/", views.delete_review, name="review_delete"),
    path("<int:pk>/report/", views.report_review, name="review_report"),
]
