import json

from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_http_methods, require_POST

from products.models import Product

from .models import CartItem, DeliveryAddress, Order, OrderItem
from .services import cancel_order, create_order, simulate_payment


def _payload(request):
    try:
        value = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError("Request body must be valid JSON.") from exc
    if not isinstance(value, dict):
        raise ValueError("Request body must be a JSON object.")
    return value


def _error(message, status=400):
    return JsonResponse({"error": message}, status=status)


def _service_error(error):
    if hasattr(error, "message_dict"):
        message = error.message_dict
    else:
        message = error.messages
    return JsonResponse({"error": message}, status=400)


def _address_data(address):
    return {
        "id": address.pk,
        "recipient_name": address.recipient_name,
        "phone": address.phone,
        "address_line": address.address_line,
        "city": address.city,
        "state": address.state,
        "postcode": address.postcode,
        "country": address.country,
        "is_default": address.is_default,
    }


def _order_data(order, include_items=True):
    data = {
        "id": order.pk,
        "status": order.status,
        "subtotal": str(order.subtotal),
        "discount_amount": str(order.discount_amount),
        "total": str(order.total),
        "points_awarded": order.points_awarded,
        "created_at": order.created_at.isoformat(),
        "address": order.address_snapshot or (
            _address_data(order.address) if order.address else None
        ),
        "payment_status": order.payment.status,
        "receipt_number": order.receipt.receipt_number if hasattr(order, "receipt") else None,
    }
    if include_items:
        data["items"] = [
            {
                "product_id": item.product_id,
                "name": item.product_name,
                "quantity": item.quantity,
                "unit_price": str(item.unit_price),
                "line_total": str(item.line_total),
            }
            for item in order.items.all()
        ]
    return data


@login_required
@require_http_methods(["GET", "POST"])
def cart(request):
    if request.method == "GET":
        items = CartItem.objects.filter(user=request.user).select_related(
            "product", "product__brand", "product__category"
        )
        return JsonResponse(
            {
                "items": [
                    {
                        "id": item.pk,
                        "product_id": item.product_id,
                        "name": item.product.name,
                        "price": str(item.product.price),
                        "quantity": item.quantity,
                        "line_total": str(item.product.price * item.quantity),
                        "stock_quantity": item.product.stock_quantity,
                    }
                    for item in items
                ]
            }
        )

    try:
        payload = _payload(request)
    except ValueError as exc:
        return _error(str(exc))
    product_id = payload.get("product_id")
    quantity = payload.get("quantity", 1)
    if isinstance(product_id, bool) or not isinstance(product_id, int):
        return _error("product_id must be an integer.")
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
        return _error("quantity must be a positive integer.")
    try:
        product = Product.objects.get(pk=product_id, is_active=True)
    except Product.DoesNotExist:
        return _error("Product not found.", 404)
    if quantity > product.stock_quantity:
        return _error(f"Only {product.stock_quantity} of this product are available.")

    with transaction.atomic():
        item, created = CartItem.objects.get_or_create(
            user=request.user, product=product, defaults={"quantity": quantity}
        )
        if not created:
            new_quantity = item.quantity + quantity
            if new_quantity > product.stock_quantity:
                return _error(f"Only {product.stock_quantity} of this product are available.")
            item.quantity = new_quantity
            item.save(update_fields=["quantity", "updated_at"])
    return JsonResponse({"cart_item_id": item.pk, "quantity": item.quantity}, status=201)


@login_required
@require_http_methods(["PATCH", "DELETE"])
def cart_item(request, item_id):
    item = get_object_or_404(CartItem, pk=item_id, user=request.user)
    if request.method == "DELETE":
        item.delete()
        return JsonResponse({"deleted": True})

    try:
        payload = _payload(request)
    except ValueError as exc:
        return _error(str(exc))
    quantity = payload.get("quantity")
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
        return _error("quantity must be a positive integer.")
    if quantity > item.product.stock_quantity:
        return _error(f"Only {item.product.stock_quantity} of this product are available.")
    item.quantity = quantity
    item.save(update_fields=["quantity", "updated_at"])
    return JsonResponse({"cart_item_id": item.pk, "quantity": item.quantity})


@login_required
@require_http_methods(["GET", "POST", "PATCH", "DELETE"])
def addresses(request, address_id=None):
    if request.method == "GET":
        queryset = DeliveryAddress.objects.filter(user=request.user)
        if address_id is not None:
            address = get_object_or_404(queryset, pk=address_id)
            return JsonResponse(_address_data(address))
        return JsonResponse({"addresses": [_address_data(item) for item in queryset]})

    if request.method == "DELETE":
        address = get_object_or_404(DeliveryAddress, pk=address_id, user=request.user)
        address.delete()
        return JsonResponse({"deleted": True})

    try:
        payload = _payload(request)
    except ValueError as exc:
        return _error(str(exc))
    if request.method == "PATCH":
        address = get_object_or_404(DeliveryAddress, pk=address_id, user=request.user)
        allowed_fields = {
            "recipient_name",
            "phone",
            "address_line",
            "city",
            "state",
            "postcode",
            "country",
        }
        for field in allowed_fields.intersection(payload):
            value = payload[field]
            if not isinstance(value, str) or not value.strip():
                return _error(f"{field} must be non-empty text.")
            setattr(address, field, value.strip())
        if "is_default" in payload:
            if not isinstance(payload["is_default"], bool):
                return _error("is_default must be true or false.")
            address.is_default = payload["is_default"]
        with transaction.atomic():
            if address.is_default:
                DeliveryAddress.objects.filter(user=request.user).exclude(pk=address.pk).update(
                    is_default=False
                )
            address.save()
        return JsonResponse(_address_data(address))

    required = ("recipient_name", "phone", "address_line", "city", "state", "postcode")
    if any(not isinstance(payload.get(key), str) or not payload[key].strip() for key in required):
        return _error("Recipient, phone, street, city, state, and postcode are required.")
    country = payload.get("country", "Malaysia")
    if not isinstance(country, str) or not country.strip():
        return _error("country must be non-empty text.")
    make_default = payload.get("is_default", False)
    if not isinstance(make_default, bool):
        return _error("is_default must be true or false.")
    with transaction.atomic():
        if make_default:
            DeliveryAddress.objects.filter(user=request.user).update(is_default=False)
        address = DeliveryAddress.objects.create(
            user=request.user,
            recipient_name=payload["recipient_name"].strip(),
            phone=payload["phone"].strip(),
            address_line=payload["address_line"].strip(),
            city=payload["city"].strip(),
            state=payload["state"].strip(),
            postcode=payload["postcode"].strip(),
            country=country.strip(),
            is_default=make_default,
        )
    return JsonResponse(_address_data(address), status=201)


@login_required
@require_POST
def checkout(request):
    try:
        payload = _payload(request)
    except ValueError as exc:
        return _error(str(exc))
    address_id = payload.get("address_id")
    if isinstance(address_id, bool) or not isinstance(address_id, int):
        return _error("address_id must be an integer.")
    voucher_code = payload.get("voucher_code")
    if voucher_code is not None and not isinstance(voucher_code, str):
        return _error("voucher_code must be text.")
    try:
        order = create_order(
            request.user,
            address_id,
            voucher_code=voucher_code,
            selected_items=payload.get("items"),
        )
    except ValidationError as exc:
        return _service_error(exc)
    return JsonResponse(_order_data(order), status=201)


@login_required
@require_http_methods(["GET"])
def order_list(request):
    orders = (
        Order.objects.filter(user=request.user)
        .select_related("payment", "address")
        .prefetch_related("items", "receipt")
    )
    return JsonResponse({"orders": [_order_data(order) for order in orders]})


@login_required
@require_http_methods(["GET"])
def order_detail(request, order_id):
    order = get_object_or_404(
        Order.objects.select_related("payment", "address").prefetch_related("items", "receipt"),
        pk=order_id,
        user=request.user,
    )
    return JsonResponse(_order_data(order))


@login_required
@require_POST
def pay_order(request, order_id):
    try:
        payload = _payload(request)
    except ValueError as exc:
        return _error(str(exc))
    succeeded = payload.get("succeeded")
    if not isinstance(succeeded, bool):
        return _error("succeeded must be true or false.")
    try:
        order = simulate_payment(request.user, order_id, succeeded)
    except ValidationError as exc:
        return _service_error(exc)
    order = Order.objects.select_related("payment", "address").prefetch_related(
        "items", "receipt"
    ).get(pk=order.pk)
    return JsonResponse(_order_data(order))


@login_required
@require_POST
def cancel(request, order_id):
    try:
        order = cancel_order(request.user, order_id)
    except ValidationError as exc:
        return _service_error(exc)
    order = Order.objects.select_related("payment", "address").prefetch_related(
        "items", "receipt"
    ).get(pk=order.pk)
    return JsonResponse(_order_data(order))


@login_required
@require_POST
def update_order_status(request, order_id):
    if not request.user.is_staff:
        return _error("Administrator access is required.", 403)
    try:
        payload = _payload(request)
    except ValueError as exc:
        return _error(str(exc))
    status = payload.get("status")
    allowed = {
        Order.STATUS_PROCESSING,
        Order.STATUS_SHIPPED,
        Order.STATUS_DELIVERED,
    }
    if not isinstance(status, str) or status not in allowed:
        return _error("Status must be processing, shipped, or delivered.")
    order = get_object_or_404(Order.objects.select_related("payment"), pk=order_id)
    valid_next = {
        Order.STATUS_PAID: Order.STATUS_PROCESSING,
        Order.STATUS_PROCESSING: Order.STATUS_SHIPPED,
        Order.STATUS_SHIPPED: Order.STATUS_DELIVERED,
    }
    if valid_next.get(order.status) != status:
        return _error(f"Cannot change order status from {order.status} to {status}.")
    order.status = status
    order.save(update_fields=["status", "updated_at"])
    return JsonResponse(_order_data(order, include_items=False))
