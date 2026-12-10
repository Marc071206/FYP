from django.urls import path

from . import views

app_name = "orders"

urlpatterns = [
    path("bag/", views.cart_page, name="cart-page"),
    path("bag/add/", views.cart_add, name="cart-add"),
    path("bag/item/<int:item_id>/", views.cart_item_page, name="cart-item-page"),
    path("bag/voucher/", views.apply_cart_voucher, name="apply-cart-voucher"),
    path("checkout-page/", views.checkout_page, name="checkout-page"),
    path("history/", views.order_history_page, name="history"),
    path("purchase/<int:order_id>/", views.purchase_page, name="purchase"),
    path("purchase/<int:order_id>/stripe-checkout/", views.stripe_checkout, name="stripe-checkout"),
    path("purchase/<int:order_id>/receipt/", views.receipt_page, name="receipt"),
    path("purchase/<int:order_id>/cancel/", views.cancel_order_page, name="cancel-page"),
    path("address-book/", views.address_book, name="address-book"),
    path(
        "address-book/<int:address_id>/delete/",
        views.delete_address_page,
        name="delete-address-page",
    ),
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
    path("stripe/webhook/", views.stripe_webhook, name="stripe-webhook"),
]
