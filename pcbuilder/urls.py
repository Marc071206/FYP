
from django.urls import path

from . import views

app_name = "pcbuilder"

urlpatterns = [
    path("", views.my_builds_view, name="my_builds"),

    path(
        "build/<int:build_id>/",
        views.build_detail_view,
        name="build_detail"
    ),
    path(
        "build/<int:build_id>/add-to-cart/",
        views.add_build_to_cart_view,
        name="add-build-to-cart"
    ),
]
