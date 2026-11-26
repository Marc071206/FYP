from django.contrib import admin

from .models import WarrantyClaim, WarrantyRegistration


@admin.register(WarrantyRegistration)
class WarrantyRegistrationAdmin(admin.ModelAdmin):
    list_display = (
        "warranty_code",
        "user",
        "product",
        "serial_number",
        "purchase_date",
        "expiry_date",
        "status",
    )
    list_filter = ("status", "purchase_date", "expiry_date")
    search_fields = (
        "warranty_code",
        "serial_number",
        "user__username",
        "user__email",
        "product__name",
    )
    readonly_fields = ("warranty_code", "created_at", "updated_at")


@admin.register(WarrantyClaim)
class WarrantyClaimAdmin(admin.ModelAdmin):
    list_display = (
        "claim_number",
        "warranty",
        "user",
        "issue_type",
        "status",
        "submitted_at",
    )
    list_filter = ("status", "issue_type", "submitted_at")
    search_fields = (
        "claim_number",
        "warranty__warranty_code",
        "warranty__serial_number",
        "user__username",
        "user__email",
    )
    readonly_fields = ("claim_number", "submitted_at", "updated_at")