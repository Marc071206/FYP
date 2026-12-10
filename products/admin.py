from django.contrib import admin
from django.db import models
from django.utils.html import format_html

from .models import (
    Brand,
    Category,
    InventoryAlert,
    PriceHistory,
    Product,
    ProductImage,
    Review,
)

from pcbuilder.models import HardwareSpecification


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1
    fields = ("preview", "image_url", "alt_text", "position")
    readonly_fields = ("preview",)

    @admin.display(description="Preview")
    def preview(self, obj):
        if not obj or not obj.image_url:
            return "No image"

        return format_html(
            '<img src="{}" alt="" '
            'style="width:64px;height:48px;object-fit:cover;border-radius:6px;">',
            obj.image_url,
        )

    @admin.display(description="Preview")
    def preview(self, obj):
        if not obj or not obj.image or not obj.image.storage.exists(obj.image.name):
            return "No image"

        return format_html(
            '<img src="{}" alt="" style="width:64px;height:48px;object-fit:cover;border-radius:6px;">',
            obj.image.url,
        )


class HardwareSpecificationInline(admin.StackedInline):
    model = HardwareSpecification
    extra = 0
    max_num = 1
    can_delete = True


class StockStatusFilter(admin.SimpleListFilter):
    title = "stock status"
    parameter_name = "stock_status"

    def lookups(self, request, model_admin):
        return (
            ("out", "Out of stock"),
            ("low", "Low stock"),
            ("available", "Available"),
        )

    def queryset(self, request, queryset):
        if self.value() == "out":
            return queryset.filter(stock_quantity=0)
        if self.value() == "low":
            return queryset.filter(
                stock_quantity__gt=0,
                stock_quantity__lte=models.F("low_stock_threshold"),
            )
        if self.value() == "available":
            return queryset.filter(
                stock_quantity__gt=models.F("low_stock_threshold"),
            )
        return queryset


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        "image_preview",
        "name",
        "brand",
        "category",
        "price",
        "stock_quantity",
        "low_stock_status",
        "warranty_months",
        "is_active",
    )

    list_filter = ("category", "brand", "is_active", StockStatusFilter)
    search_fields = ("name", "brand__name", "description")
    list_editable = ("price", "stock_quantity", "is_active")
    readonly_fields = ("image_preview",)
    list_select_related = ("brand", "category")
    autocomplete_fields = ("brand", "category")
    list_per_page = 25

    inlines = [
        ProductImageInline,
        HardwareSpecificationInline,
    ]

    @admin.display(description="Image")
    def image_preview(self, obj):
        if not obj or not obj.image_url:
            return "No image"

        return format_html(
            '<img src="{}" alt="" '
            'style="width:64px;height:48px;object-fit:cover;border-radius:6px;">',
            obj.image_url,
        )

    @admin.display(description="Stock status", ordering="stock_quantity")
    def low_stock_status(self, obj):
        if obj.stock_quantity == 0:
            return format_html(
                '<strong style="color:#b42318;">{}</strong>',
                "Out of stock",
            )

        if obj.is_low_stock:
            return format_html(
                '<strong style="color:#b54708;">Low stock ({})</strong>',
                obj.stock_quantity,
            )

        return format_html(
            '<span style="color:#15803d;">{}</span>',
            "In stock",
        )


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("product", "user", "rating", "is_approved", "created_at")
    list_filter = ("is_approved", "rating", "created_at")
    search_fields = ("product__name", "user__username", "title", "comment")
    list_editable = ("is_approved",)
    list_select_related = ("product", "user", "moderated_by")
    list_per_page = 25

    readonly_fields = (
        "product",
        "user",
        "rating",
        "title",
        "comment",
        "created_at",
        "updated_at",
    )

    def save_model(self, request, obj, form, change):
        if obj.is_approved:
            obj.moderated_by = request.user
        else:
            obj.moderated_by = None

        super().save_model(request, obj, form, change)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    search_fields = ("name",)


@admin.register(Brand)
class BrandAdmin(admin.ModelAdmin):
    search_fields = ("name",)


@admin.register(PriceHistory)
class PriceHistoryAdmin(admin.ModelAdmin):
    list_display = ("product", "old_price", "new_price", "changed_at")
    readonly_fields = ("product", "old_price", "new_price", "changed_at")
    list_select_related = ("product",)
    date_hierarchy = "changed_at"


@admin.register(InventoryAlert)
class InventoryAlertAdmin(admin.ModelAdmin):
    list_display = ("product", "quantity", "created_at", "resolved_at")
    list_filter = ("resolved_at",)
    readonly_fields = ("product", "quantity", "created_at", "resolved_at")
    list_select_related = ("product",)
    date_hierarchy = "created_at"
