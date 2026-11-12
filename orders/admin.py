from django.contrib import admin

from .models import CartItem, DeliveryAddress, Order, OrderItem, PaymentRecord, Receipt


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ("product", "product_name", "quantity", "unit_price", "line_total")
    can_delete = False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "status", "total", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("id", "user__username")
    readonly_fields = (
        "user",
        "address",
        "voucher",
        "status",
        "subtotal",
        "discount_amount",
        "total",
        "points_awarded",
        "created_at",
        "updated_at",
    )
    inlines = [OrderItemInline]


@admin.register(PaymentRecord)
class PaymentRecordAdmin(admin.ModelAdmin):
    list_display = ("order", "amount", "provider", "status", "created_at")
    readonly_fields = (
        "order",
        "provider",
        "transaction_id",
        "amount",
        "status",
        "created_at",
        "updated_at",
    )


@admin.register(Receipt)
class ReceiptAdmin(admin.ModelAdmin):
    list_display = ("receipt_number", "order", "issued_at")
    readonly_fields = ("order", "receipt_number", "issued_at")


admin.site.register(CartItem)
admin.site.register(DeliveryAddress)
