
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
]
