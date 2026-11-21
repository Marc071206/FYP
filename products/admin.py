
from django.contrib import admin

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


class HardwareSpecificationInline(admin.StackedInline):
    model = HardwareSpecification
    extra = 0
    max_num = 1
    can_delete = True


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "brand",
        "category",
        "price",
        "stock_quantity",
        "is_low_stock",
        "warranty_months",
        "is_active",
    )

    list_filter = ("category", "brand", "is_active")
    search_fields = ("name", "brand__name", "description")
    list_editable = ("price", "stock_quantity", "is_active")

    inlines = [
        ProductImageInline,
        HardwareSpecificationInline,
    ]


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("product", "user", "rating", "is_approved", "created_at")
    list_filter = ("is_approved", "rating", "created_at")
    search_fields = ("product__name", "user__username", "title", "comment")
    list_editable = ("is_approved",)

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


@admin.register(InventoryAlert)
class InventoryAlertAdmin(admin.ModelAdmin):
    list_display = ("product", "quantity", "created_at", "resolved_at")
    list_filter = ("resolved_at",)
    readonly_fields = ("product", "quantity", "created_at", "resolved_at")
