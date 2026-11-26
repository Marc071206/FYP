from django.urls import path

from . import views

app_name = "warranty"

urlpatterns = [
    path("", views.warranty_dashboard, name="dashboard"),
    path("register/", views.register_warranty, name="register"),
    path("lookup/", views.warranty_lookup, name="lookup"),
    path("claim/<int:warranty_id>/", views.submit_claim, name="submit_claim"),
]