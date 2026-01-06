"""URL definitions for core application."""
from __future__ import annotations

from django.urls import path

from . import views

urlpatterns = [
    path("health/", views.health_check, name="health"),
    path("data/", views.BatchDataView.as_view(), name="batch-data"),
    path("submit/", views.SubmitBatchView.as_view(), name="submit"),
    path("validate/", views.ValidatePayloadView.as_view(), name="validate"),
]
