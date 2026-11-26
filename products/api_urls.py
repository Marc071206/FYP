from django.urls import path

from . import views

app_name = "products_api"

urlpatterns = [
    path("", views.product_list, name="list"),
    path("compare/", views.compare_products, name="compare"),
    path("<int:product_id>/", views.product_detail, name="detail"),
    path("<int:product_id>/reviews/", views.submit_review, name="review"),
]
