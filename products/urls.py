from django.urls import path

from . import views

app_name = "products"

urlpatterns = [
    path("", views.shop, name="shop"),
    path("compare/", views.compare_products_page, name="compare"),
    path("<int:product_id>/", views.shop_detail, name="shop_detail"),
    path("<int:product_id>/reviews/", views.submit_review_page, name="submit-review"),
]
