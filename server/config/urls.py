from django.urls import path

from climate import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("api/readings", views.readings, name="readings"),
    path("api/status", views.status, name="status"),
    path("health", views.health, name="health"),
]
