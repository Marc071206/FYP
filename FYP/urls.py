from django.contrib import admin
from django.urls import path, include
from core.views import home_view

urlpatterns = [
    path("", home_view, name="home"),
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("products/", include("products.urls")),
    path("pc-builder/", include("pcbuilder.urls")),
    path("discovery/", include("discovery.urls")),
    path("warranty/", include("warranty.urls")),
]