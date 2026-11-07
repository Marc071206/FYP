from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User, Voucher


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
        ("Account Information", {
            "fields": ("role", "phone")
        }),
        ("Membership Information", {
            "fields": (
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
        "discount_amount",
        "points_cost",
        "expiry_date",
        "owner",
        "status",
    )

    list_filter = ("status", "expiry_date")

    search_fields = ("code", "description")