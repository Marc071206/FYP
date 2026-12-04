
from django.urls import path
from django.contrib.auth import views as auth_views

from . import views
from .forms import LoginForm


urlpatterns = [

    # ======================================
    # Registration
    # ======================================

    path(
        "register/",
        views.register_view,
        name="register"
    ),


    # ======================================
    # Login
    # ======================================

    path(
        "login/",
        views.RememberMeLoginView.as_view(
            template_name="accounts/login.html",
            authentication_form=LoginForm,
            next_page="dashboard"
        ),
        name="login"
    ),


    # ======================================
    # Logout
    # ======================================

    path(
        "logout/",
        auth_views.LogoutView.as_view(
            next_page="login"
        ),
        name="logout"
    ),


    # ======================================
    # Dashboard
    # ======================================

    path(
        "dashboard/",
        views.dashboard_view,
        name="dashboard"
    ),


    # ======================================
    # Profile
    # ======================================

    path(
        "profile/",
        views.profile_view,
        name="profile"
    ),


    # ======================================
    # Change Password
    # ======================================

    path(
        "change-password/",
        views.CustomPasswordChangeView.as_view(),
        name="change_password"
    ),


    # ======================================
    # Deactivate Account
    # ======================================

    path(
        "deactivate/",
        views.deactivate_account_view,
        name="deactivate_account"
    ),


    # ======================================
    # Available Vouchers
    # ======================================

    path(
        "vouchers/",
        views.available_vouchers_view,
        name="available_vouchers"
    ),


    # ======================================
    # Redeem Voucher
    # ======================================

    path(
        "vouchers/redeem/<int:voucher_id>/",
        views.redeem_voucher_view,
        name="redeem_voucher"
    ),


    # ======================================
    # My Vouchers
    # ======================================

    path(
        "my-vouchers/",
        views.my_vouchers_view,
        name="my_vouchers"
    ),

]
