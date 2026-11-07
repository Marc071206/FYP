
from django.contrib import admin
from .models import Product


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "brand",
        "category",
        "price",
        "stock_quantity",
        "warranty_months",
        "is_active",
    )

    list_filter = ("category", "brand", "is_active")

    search_fields = ("name", "brand", "description")

    list_editable = ("price", "stock_quantity", "is_active")
