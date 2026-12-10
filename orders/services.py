from decimal import Decimal, ROUND_HALF_UP
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from accounts.models import UserVoucher, Voucher
from products.models import InventoryAlert, Product

from .models import (
    CartItem,
    DeliveryAddress,
    Order,
    OrderItem,
    PaymentRecord,
    Receipt,
)


def validate_voucher(user, code):
    if not code:
        return None
    try:
        voucher = Voucher.objects.get(code=code)
    except Voucher.DoesNotExist as exc:
        raise ValidationError({"voucher": "Voucher not found."}) from exc
    if not voucher.is_active or voucher.expiry_date < timezone.localdate():
        raise ValidationError({"voucher": "Voucher is unavailable or expired."})
    try:
        UserVoucher.objects.select_for_update().get(
            user=user,
            voucher=voucher,
            status=UserVoucher.STATUS_AVAILABLE,
        )
    except UserVoucher.DoesNotExist as exc:
        raise ValidationError(
            {"voucher": "This voucher is not available in your account."}
        ) from exc
    if voucher.discount_amount <= 0:
        raise ValidationError({"voucher": "Voucher discount must be greater than zero."})
    return voucher


@transaction.atomic
def create_order(user, address_id, voucher_code=None, selected_items=None, cart_item_ids=None):
    try:
        address = DeliveryAddress.objects.get(pk=address_id, user=user)
    except DeliveryAddress.DoesNotExist as exc:
        raise ValidationError({"address": "Choose one of your saved delivery addresses."}) from exc

    # Lock and read the current membership tier so the order uses a consistent rate.
    locked_user = get_user_model().objects.select_for_update().get(pk=user.pk)
    voucher = validate_voucher(locked_user, voucher_code)
    cart_item_snapshots = {}
    if selected_items is None:
        cart_items = list(
            CartItem.objects.select_for_update()
            .filter(user=user)
            .select_related("product")
            .order_by("id")
        )
        requested = [(item.product, item.quantity) for item in cart_items]
        cart_item_snapshots = {
            item.product_id: item.pk for item in cart_items
        }
    else:
        if not isinstance(selected_items, list) or not selected_items:
            raise ValidationError({"items": "Provide at least one product and quantity."})
        requested = []
        for item in selected_items:
            if not isinstance(item, dict):
                raise ValidationError({"items": "Each item must contain product_id and quantity."})
            product_id = item.get("product_id")
            quantity = item.get("quantity")
            if (
                isinstance(product_id, bool)
                or not isinstance(product_id, int)
                or isinstance(quantity, bool)
                or not isinstance(quantity, int)
                or quantity < 1
            ):
                raise ValidationError({"items": "Product IDs and positive quantities are required."})
            try:
                product = Product.objects.get(pk=product_id, is_active=True)
            except Product.DoesNotExist as exc:
                raise ValidationError({"items": f"Product {product_id} is unavailable."}) from exc
            requested.append((product, quantity))

    if not requested:
        raise ValidationError({"cart": "Your cart is empty."})

    requested_quantities = {}
    for product, quantity in requested:
        if not product.is_active:
            raise ValidationError({"items": f"{product.name} is unavailable."})
        requested_quantities[product.pk] = (
            requested_quantities.get(product.pk, 0) + quantity
        )

    if cart_item_ids:
        if (
            not isinstance(cart_item_ids, list)
            or any(
                isinstance(item_id, bool)
                or not isinstance(item_id, int)
                or item_id < 1
                for item_id in cart_item_ids
            )
            or len(set(cart_item_ids)) != len(cart_item_ids)
        ):
            raise ValidationError({"items": "Cart item IDs must be a list of unique positive integers."})

        selected_cart_items = list(
            CartItem.objects.select_for_update()
            .filter(user=user, pk__in=cart_item_ids)
            .order_by("pk")
        )
        if len(selected_cart_items) != len(cart_item_ids):
            raise ValidationError({"items": "One or more selected cart items are unavailable."})

        cart_quantities = {
            item.product_id: item.quantity for item in selected_cart_items
        }
        if cart_quantities != requested_quantities:
            raise ValidationError({"items": "Selected cart items changed. Refresh checkout and try again."})
        cart_item_snapshots = {
            item.product_id: item.pk for item in selected_cart_items
        }

    products = {
        product.pk: product
        for product in Product.objects.select_for_update()
        .filter(pk__in=requested_quantities, is_active=True)
        .order_by("pk")
    }
    if len(products) != len(requested_quantities):
        raise ValidationError({"items": "One or more products are unavailable."})

    subtotal = Decimal("0.00")
    order_lines = []
    for product_id, quantity in requested_quantities.items():
        product = products[product_id]
        if quantity > product.stock_quantity:
            raise ValidationError({"stock": f"Only {product.stock_quantity} of {product.name} are available."})
        line_total = product.price * quantity
        subtotal += line_total
        order_lines.append((product, quantity, line_total))

    membership_rate = Decimal(str(locked_user.get_membership_discount()))
    membership_discount = (subtotal * membership_rate / Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    remaining_after_membership = max(subtotal - membership_discount, Decimal("0.00"))
    voucher_discount = (
        min(voucher.discount_amount, remaining_after_membership)
        if voucher else Decimal("0.00")
    )
    discount = membership_discount + voucher_discount
    order = Order.objects.create(
        user=locked_user,
        address=address,
        voucher=voucher,
        subtotal=subtotal,
        discount_amount=discount,
        membership_discount_amount=membership_discount,
        voucher_discount_amount=voucher_discount,
        total=max(subtotal - discount, Decimal("0.00")),
        address_snapshot={
            "recipient_name": address.recipient_name,
            "phone": address.phone,
            "address_line": address.address_line,
            "city": address.city,
            "state": address.state,
            "postcode": address.postcode,
            "country": address.country,
        },
    )
    OrderItem.objects.bulk_create(
        [
            OrderItem(
                order=order,
                product=product,
                product_name=product.name,
                quantity=quantity,
                unit_price=product.price,
                line_total=line_total,
                cart_item_id_snapshot=cart_item_snapshots.get(product.pk),
            )
            for product, quantity, line_total in order_lines
        ]
    )
    PaymentRecord.objects.create(order=order, amount=order.total)
    return order


def _update_inventory_alert(product):
    if product.stock_quantity <= product.low_stock_threshold:
        alert = product.inventory_alerts.filter(
            resolved_at__isnull=True
        ).order_by("-created_at").first()
        if alert:
            alert.quantity = product.stock_quantity
            alert.save(update_fields=["quantity"])
        else:
            InventoryAlert.objects.create(product=product, quantity=product.stock_quantity)
    else:
        product.inventory_alerts.filter(resolved_at__isnull=True).update(
            resolved_at=timezone.now()
        )


@transaction.atomic
def simulate_payment(
    user,
    order_id,
    succeeded,
    payment_method=None,
    provider=None,
    transaction_id=None,
):
    payment_providers = {
        "card": "simulated-card",
        "online_banking": "simulated-online-banking",
        "e_wallet": "simulated-e-wallet",
    }
    if payment_method is not None and payment_method not in payment_providers:
        raise ValidationError({"payment_method": "Choose a supported simulated payment method."})

    try:
        order = Order.objects.select_for_update().get(pk=order_id, user=user)
    except Order.DoesNotExist as exc:
        raise ValidationError({"order": "Order not found."}) from exc

    if order.status == Order.STATUS_PAID:
        return order
    if order.status != Order.STATUS_PENDING:
        raise ValidationError({"order": "This order is no longer awaiting payment."})

    payment = PaymentRecord.objects.select_for_update().get(order=order)
    if not succeeded:
        payment.status = PaymentRecord.STATUS_FAILED
        payment.save(update_fields=["status", "updated_at"])
        return order

    locked_items = list(
        OrderItem.objects.filter(order=order).select_related("product").order_by("product_id")
    )
    product_ids = [item.product_id for item in locked_items]
    products = {
        product.pk: product
        for product in Product.objects.select_for_update().filter(pk__in=product_ids).order_by("pk")
    }
    for item in locked_items:
        product = products[item.product_id]
        if not product.is_active or product.stock_quantity < item.quantity:
            raise ValidationError({"stock": f"{product.name} no longer has enough stock."})

    voucher = None
    if order.voucher_id:
        voucher = validate_voucher(user, order.voucher.code)

    for item in locked_items:
        product = products[item.product_id]
        product.stock_quantity -= item.quantity
        product.save(update_fields=["stock_quantity", "updated_at"])
        _update_inventory_alert(product)

    payment.status = PaymentRecord.STATUS_SUCCEEDED
    if payment_method:
        payment.provider = payment_providers[payment_method]
    elif provider:
        payment.provider = provider
    payment.transaction_id = transaction_id or f"SIM-{uuid4().hex}"
    payment.save(
        update_fields=["status", "provider", "transaction_id", "updated_at"]
    )
    order.status = Order.STATUS_PAID
    order.points_awarded = int(order.total)
    order.save(update_fields=["status", "points_awarded", "updated_at"])
    if voucher:
        redemption = UserVoucher.objects.select_for_update().get(
            user=user,
            voucher=voucher,
            status=UserVoucher.STATUS_AVAILABLE,
        )
        redemption.status = UserVoucher.STATUS_USED
        redemption.used_at = timezone.now()
        redemption.save(update_fields=["status", "used_at"])

    locked_user = get_user_model().objects.select_for_update().get(pk=user.pk)
    locked_user.points += order.points_awarded
    locked_user.total_spending += order.total
    locked_user.save(update_fields=["points", "total_spending"])
    locked_user.update_membership_level()
    for item in locked_items:
        if item.cart_item_id_snapshot is None:
            continue
        cart_item = CartItem.objects.select_for_update().filter(
            pk=item.cart_item_id_snapshot,
            user=user,
            product_id=item.product_id,
        ).first()
        if cart_item:
            if cart_item.quantity <= item.quantity:
                cart_item.delete()
            else:
                cart_item.quantity -= item.quantity
                cart_item.save(update_fields=["quantity", "updated_at"])
    Receipt.objects.create(order=order, receipt_number=f"R-{uuid4().hex[:16].upper()}")
    return order


@transaction.atomic
def cancel_order(user, order_id):
    try:
        order = Order.objects.select_for_update().get(pk=order_id, user=user)
    except Order.DoesNotExist as exc:
        raise ValidationError({"order": "Order not found."}) from exc

    if order.status == Order.STATUS_CANCELLED:
        return order
    if order.status not in (Order.STATUS_PENDING, Order.STATUS_PAID):
        raise ValidationError({"order": "Only pending or paid orders can be cancelled."})

    if order.status == Order.STATUS_PAID:
        items = list(OrderItem.objects.filter(order=order).order_by("product_id"))
        products = {
            product.pk: product
            for product in Product.objects.select_for_update()
            .filter(pk__in=[item.product_id for item in items])
            .order_by("pk")
        }
        for item in items:
            product = products[item.product_id]
            Product.objects.filter(pk=product.pk).update(
                stock_quantity=F("stock_quantity") + item.quantity
            )
            product.refresh_from_db(fields=["stock_quantity"])
            _update_inventory_alert(product)

        locked_user = get_user_model().objects.select_for_update().get(pk=order.user_id)
        locked_user.points = max(0, locked_user.points - order.points_awarded)
        locked_user.total_spending = max(
            Decimal("0.00"),
            locked_user.total_spending - order.total,
        )
        locked_user.save(update_fields=["points", "total_spending"])
        payment = PaymentRecord.objects.select_for_update().get(order=order)
        payment.status = PaymentRecord.STATUS_REFUNDED
        payment.save(update_fields=["status", "updated_at"])
        if order.voucher_id:
            UserVoucher.objects.filter(
                user=order.user,
                voucher_id=order.voucher_id,
                status=UserVoucher.STATUS_USED,
            ).update(status=UserVoucher.STATUS_AVAILABLE, used_at=None)
        locked_user.update_membership_level()
    else:
        PaymentRecord.objects.filter(order=order).update(
            status=PaymentRecord.STATUS_FAILED,
            updated_at=timezone.now(),
        )

    order.status = Order.STATUS_CANCELLED
    order.save(update_fields=["status", "updated_at"])
    return order
