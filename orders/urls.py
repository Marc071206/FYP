from django.urls import path

from . import views

app_name = "orders"

urlpatterns = [
    path("cart/", views.cart, name="cart"),
    path("cart/<int:item_id>/", views.cart_item, name="cart-item"),
    path("addresses/", views.addresses, name="addresses"),
    path("addresses/<int:address_id>/", views.addresses, name="address-detail"),
    path("checkout/", views.checkout, name="checkout"),
    path("", views.order_list, name="list"),
    path("<int:order_id>/", views.order_detail, name="detail"),
    path("<int:order_id>/pay/", views.pay_order, name="pay"),
    path("<int:order_id>/cancel/", views.cancel, name="cancel"),
    path("<int:order_id>/status/", views.update_order_status, name="status"),
]
