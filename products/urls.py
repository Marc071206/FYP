from django.urls import path

from . import views

app_name = "products"

urlpatterns = [
    path("", views.shop, name="shop"),
    path("<int:product_id>/", views.shop_detail, name="shop_detail"),
]
