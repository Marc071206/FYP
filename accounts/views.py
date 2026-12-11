
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth import logout, get_user_model
from django.contrib.auth.decorators import login_required
from django.conf import settings
from django.contrib.auth.views import LoginView, PasswordChangeView
from django.contrib.messages.views import SuccessMessageMixin
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.urls import reverse_lazy
from django.views.decorators.http import require_POST

from .forms import RegistrationForm, ProfileForm
from .models import Voucher, UserVoucher


User = get_user_model()


class RememberMeLoginView(LoginView):
    """Use a browser-session cookie unless the user opts into remembering it."""

    def form_valid(self, form):
        response = super().form_valid(form)
        if form.cleaned_data.get("remember_me"):
            self.request.session.set_expiry(settings.SESSION_COOKIE_AGE)
            self.request.session["session_tab_guard"] = False
        else:
            # End at browser close, and also once every tab of the site is
            # closed (see static/js/session-tab-guard.js).
            self.request.session.set_expiry(0)
            self.request.session["session_tab_guard"] = True
        return response


# ==========================================
# Dashboard
# ==========================================

@login_required
def dashboard_view(request):

    return render(
        request,
        "accounts/dashboard.html"
    )


# ==========================================
# Registration
# ==========================================

def register_view(request):

    if request.method == "POST":

        form = RegistrationForm(request.POST)

        if form.is_valid():

            form.save()

            messages.success(
                request,
                "Your account has been created successfully!"
            )

            return redirect("login")

    else:

        form = RegistrationForm()

    return render(
        request,
        "accounts/register.html",
        {"form": form}
    )


# ==========================================
# Profile Management
# ==========================================

@login_required
def profile_view(request):

    if request.method == "POST":

        form = ProfileForm(
            request.POST,
            instance=request.user
        )

        if form.is_valid():

            form.save()

            messages.success(
                request,
                "Your profile has been updated successfully!"
            )

            return redirect("profile")

    else:

        form = ProfileForm(
            instance=request.user
        )

    return render(
        request,
        "accounts/profile.html",
        {"form": form}
    )


# ==========================================
# Change Password
# ==========================================

class CustomPasswordChangeView(
    SuccessMessageMixin,
    PasswordChangeView
):

    template_name = "accounts/change_password.html"

    success_url = reverse_lazy("dashboard")

    success_message = (
        "Your password has been changed successfully!"
    )


# ==========================================
# Account Deactivation
# ==========================================

@login_required
def deactivate_account_view(request):

    user = request.user

    if user.is_staff or user.is_superuser or user.role == "admin":

        messages.error(
            request,
            "Admin accounts cannot be deactivated here."
        )

        return redirect("dashboard")

    if request.method == "POST":

        user.is_active = False

        user.save(
            update_fields=["is_active"]
        )

        logout(request)

        messages.success(
            request,
            "Your account has been deactivated successfully."
        )

        return redirect("login")

    return render(
        request,
        "accounts/deactivate_account.html"
    )


# ==========================================
# Available Vouchers
# ==========================================

@login_required
def available_vouchers_view(request):

    vouchers = Voucher.objects.filter(
        Q(membership_level__isnull=True)
        | Q(membership_level=request.user.membership_level),
        is_active=True,
        expiry_date__gte=timezone.localdate(),
    ).order_by("points_cost")

    return render(
        request,
        "accounts/available_vouchers.html",
        {"vouchers": vouchers}
    )


# ==========================================
# Redeem Voucher
# ==========================================

@login_required
@require_POST
def redeem_voucher_view(request, voucher_id):

    if request.user.role != "customer":

        messages.error(
            request,
            "Only customers can redeem vouchers."
        )

        return redirect("available_vouchers")

    with transaction.atomic():

        # Lock the customer account
        user = User.objects.select_for_update().get(
            pk=request.user.pk
        )

        # Lock the voucher
        voucher = get_object_or_404(
            Voucher.objects.select_for_update(),
            pk=voucher_id
        )

        # Check whether voucher is active
        if not voucher.is_active:

            messages.error(
                request,
                "This voucher is currently unavailable."
            )

            return redirect("available_vouchers")

        # Check expiry date
        if voucher.expiry_date < timezone.localdate():

            messages.error(
                request,
                "This voucher has expired."
            )

            return redirect("available_vouchers")

        if (
            voucher.membership_level
            and voucher.membership_level != user.membership_level
        ):
            messages.error(
                request,
                f"This voucher is only for {voucher.get_membership_level_display()} members.",
            )
            return redirect("available_vouchers")

        # Check duplicate redemption
        already_redeemed = UserVoucher.objects.filter(
            user=user,
            voucher=voucher
        ).exists()

        if already_redeemed:

            messages.error(
                request,
                "You have already redeemed this voucher."
            )

            return redirect("available_vouchers")

        # Check points balance
        if user.points < voucher.points_cost:

            messages.error(
                request,
                "You do not have enough points to redeem this voucher."
            )

            return redirect("available_vouchers")

        # Deduct points
        user.points -= voucher.points_cost

        user.save(
            update_fields=["points"]
        )

        # Create customer's voucher
        UserVoucher.objects.create(
            user=user,
            voucher=voucher
        )

        messages.success(
            request,
            f"Voucher {voucher.code} redeemed successfully!"
        )

    return redirect("my_vouchers")


# ==========================================
# My Vouchers
# ==========================================

@login_required
def my_vouchers_view(request):

    user_vouchers = UserVoucher.objects.filter(
        user=request.user
    ).select_related(
        "voucher"
    ).order_by("-redeemed_at")

    return render(
        request,
        "accounts/my_vouchers.html",
        {
            "user_vouchers": user_vouchers,
            "today": timezone.localdate()
        }
    )
