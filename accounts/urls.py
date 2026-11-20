
from django.urls import path
from django.contrib.auth import views as auth_views
from . import views
from .forms import LoginForm
from django.contrib.auth.views import PasswordChangeView

urlpatterns = [
    # Registration
    path("register/", views.register_view, name="register"),

    path(
    "change-password/",
    PasswordChangeView.as_view(
        template_name="accounts/change_password.html",
        success_url="/accounts/dashboard/"
    ),
    name="change_password"
),
    

    # Login
    path(
        "login/",
        auth_views.LoginView.as_view(
    template_name="accounts/login.html",
    authentication_form=LoginForm,
    next_page="dashboard"
),
        name="login"
    ),

    # Logout
    path(
        "logout/",
        auth_views.LogoutView.as_view(next_page="login"),
        name="logout"
    ),

    # Dashboard
    path("dashboard/", views.dashboard_view, name="dashboard"),

    path("profile/", views.profile_view, name="profile"),

    path(
    "deactivate/",
    views.deactivate_account_view,
    name="deactivate_account"
),

]
