from django.contrib import admin
from django import forms

from .models import CartItem, DeliveryAddress, Order, OrderItem, PaymentRecord, Receipt


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = (
        "product",
        "product_name",
        "quantity",
        "unit_price",
        "line_total",
    )
    can_delete = False


class OrderAdminForm(forms.ModelForm):
    class Meta:
        model = Order
        fields = "__all__"

    def clean_status(self):
        status = self.cleaned_data["status"]
        allowed_next = {
            Order.STATUS_PAID: Order.STATUS_PROCESSING,
            Order.STATUS_PROCESSING: Order.STATUS_SHIPPED,
            Order.STATUS_SHIPPED: Order.STATUS_DELIVERED,
        }
        if self.instance.pk and status != self.instance.status:
            if allowed_next.get(self.instance.status) != status:
                raise forms.ValidationError(
                    f"Cannot change order status from {self.instance.status} to {status}."
                )
        return status


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    form = OrderAdminForm
    list_display = ("id", "user", "status", "total", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("id", "user__username")
    readonly_fields = (
        "user",
        "address",
        "voucher",
        "subtotal",
        "discount_amount",
        "membership_discount_amount",
        "voucher_discount_amount",
        "total",
        "points_awarded",
        "created_at",
        "updated_at",
    )
    list_select_related = ("user", "payment")
    list_per_page = 25
    date_hierarchy = "created_at"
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
    list_select_related = ("order", "order__user")
    list_per_page = 25
    date_hierarchy = "created_at"


@admin.register(Receipt)
class ReceiptAdmin(admin.ModelAdmin):
    list_display = ("receipt_number", "order", "issued_at")
    readonly_fields = ("order", "receipt_number", "issued_at")
    list_select_related = ("order",)
    date_hierarchy = "issued_at"


admin.site.register(CartItem)
admin.site.register(DeliveryAddress)
