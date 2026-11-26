from django.urls import path

from . import views

app_name = "discovery"

urlpatterns = [
    path("", views.device_finder, name="finder"),
    path("wishlist/", views.wishlist_view, name="wishlist"),
    path("wishlist/toggle/<int:product_id>/", views.toggle_wishlist, name="toggle_wishlist"),
    path("wishlist/update/<int:item_id>/", views.update_wishlist_item, name="update_wishlist"),
    path("price-history/", views.price_history_view, name="price_history_index"),
    path("price-history/<int:product_id>/", views.price_history_view, name="price_history"),
]