
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User, Voucher, UserVoucher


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


@admin.register(Voucher)
class VoucherAdmin(admin.ModelAdmin):

    list_display = (
        "code",
        "description",
        "discount_amount",
        "points_cost",
        "expiry_date",
        "is_active",
        "created_at",
    )

    list_filter = (
        "is_active",
        "expiry_date",
    )

    search_fields = (
        "code",
        "description",
    )

    readonly_fields = (
        "created_at",
    )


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
