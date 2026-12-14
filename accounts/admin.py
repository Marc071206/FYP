from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User, Voucher, UserVoucher


# ==========================================
# User Administration
# ==========================================

@admin.register(User)
class CustomUserAdmin(UserAdmin):

    list_display = (
        "username",
        "email",
        "role",
        "membership_level",
        "total_spending",
        "points",
        "is_active",
    )

    list_filter = (
        "role",
        "membership_level",
        "is_active",
    )

    search_fields = (
        "username",
        "email",
        "phone",
    )

    # Add the store's extra fields to the edit page ...
    fieldsets = UserAdmin.fieldsets + (
        ("Additional Information", {
            "fields": (
                "role",
                "phone",
                "membership_level",
                "total_spending",
                "points",
            )
        }),
    )

    # ... and to the "Add user" page.
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("Additional Information", {
            "fields": (
                "role",
                "phone",
                "membership_level",
                "total_spending",
                "points",
            )
        }),
    )


# ==========================================
# Voucher Administration
# ==========================================

@admin.register(Voucher)
class VoucherAdmin(admin.ModelAdmin):

    list_display = (
        "code",
        "description",
        "discount_amount",
        "points_cost",
        "membership_level",
        "expiry_date",
        "is_active",
        "redemption_count",
        "created_at",
    )

    list_filter = (
        "is_active",
        "expiry_date",
        "membership_level",
    )

    search_fields = (
        "code",
        "description",
    )

    readonly_fields = (
        "created_at",
    )

    actions = [
        "activate_vouchers",
        "deactivate_vouchers",
    ]

    # How many customers have redeemed this voucher.
    @admin.display(description="Redemptions")
    def redemption_count(self, obj):
        return obj.redemptions.count()

    # Bulk actions in the "Action" dropdown on the voucher list.
    @admin.action(description="Activate selected vouchers")
    def activate_vouchers(self, request, queryset):
        queryset.update(is_active=True)

    @admin.action(description="Deactivate selected vouchers")
    def deactivate_vouchers(self, request, queryset):
        queryset.update(is_active=False)


# ==========================================
# User Voucher Administration
# ==========================================

@admin.register(UserVoucher)
class UserVoucherAdmin(admin.ModelAdmin):

    list_display = (
        "user",
        "voucher",
        "status",
        "redeemed_at",
        "used_at",
    )

    list_filter = (
        "status",
        "redeemed_at",
    )

    search_fields = (
        "user__username",
        "voucher__code",
    )

    readonly_fields = (
        "redeemed_at",
        "used_at",
    )
