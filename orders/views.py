import json
from decimal import Decimal, ROUND_HALF_UP
from urllib.parse import urlencode

from accounts.models import UserVoucher
import stripe
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods, require_POST

from products.models import Product

from .forms import DeliveryAddressForm
from .models import CartItem, DeliveryAddress, Order, OrderItem
from .services import (
    cancel_order,
    create_order,
    simulate_payment,
    validate_voucher,
)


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


def _checkout_return_url(product_id=None, quantity=None, cart_item_ids=None):
    checkout_url = reverse("orders:checkout-page")
    if product_id:
        return f"{checkout_url}?{urlencode({'product_id': product_id, 'quantity': quantity})}"
    return f"{checkout_url}?{urlencode([('item_id', item_id) for item_id in cart_item_ids])}"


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
        "membership_discount_amount": str(order.membership_discount_amount),
        "voucher_discount_amount": str(order.voucher_discount_amount),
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
@require_POST
def cart_add(request):
    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"

    def ajax_error(message, status=400):
        return JsonResponse({"ok": False, "message": message}, status=status)

    try:
        product_id = int(request.POST.get("product_id", ""))
        quantity = int(request.POST.get("quantity", "1"))
    except (TypeError, ValueError):
        if is_ajax:
            return ajax_error("Choose a valid product and quantity.")
        messages.error(request, "Choose a valid product and quantity.")
        return redirect("products:shop")
    if product_id < 1:
        if is_ajax:
            return ajax_error("Choose a valid product.")
        messages.error(request, "Choose a valid product.")
        return redirect("products:shop")
    if quantity < 1:
        if is_ajax:
            return ajax_error("Quantity must be at least one.")
        messages.error(request, "Quantity must be at least one.")
        return redirect("products:shop_detail", product_id=product_id)

    with transaction.atomic():
        product = get_object_or_404(
            Product.objects.select_for_update(),
            pk=product_id,
            is_active=True,
        )
        item = CartItem.objects.select_for_update().filter(
            user=request.user, product=product
        ).first()
        new_quantity = quantity + (item.quantity if item else 0)
        if new_quantity > product.stock_quantity:
            if is_ajax:
                return ajax_error(
                    f"Only {product.stock_quantity} of {product.name} are available."
                )
            messages.error(
                request,
                f"Only {product.stock_quantity} of {product.name} are available.",
            )
            return redirect("products:shop_detail", product_id=product.pk)
        if item:
            item.quantity = new_quantity
            item.save(update_fields=["quantity", "updated_at"])
        else:
            CartItem.objects.create(
                user=request.user, product=product, quantity=quantity
            )
    if is_ajax:
        cart_quantity = (
            CartItem.objects.filter(user=request.user).aggregate(total=Sum("quantity"))[
                "total"
            ]
            or 0
        )
        return JsonResponse(
            {
                "ok": True,
                "message": "Product added to your cart.",
                "cart_quantity": cart_quantity,
            }
        )
    messages.success(request, "Product added to your cart.")
    return redirect("orders:cart-page")


@login_required
@require_http_methods(["GET"])
def cart_page(request):
    items = list(
        CartItem.objects.filter(user=request.user)
        .select_related("product", "product__brand", "product__category")
    )
    for item in items:
        item.line_total = item.product.price * item.quantity
    subtotal = sum(
        (item.product.price * item.quantity for item in items),
        start=Decimal("0.00"),
    )
    voucher_code = request.session.get("cart_voucher_code", "")
    applied_voucher = None
    if voucher_code:
        applied_voucher = UserVoucher.objects.filter(
            user=request.user,
            voucher__code=voucher_code,
            status=UserVoucher.STATUS_AVAILABLE,
            voucher__is_active=True,
            voucher__expiry_date__gte=timezone.localdate(),
        ).select_related("voucher").first()
        if not applied_voucher:
            request.session.pop("cart_voucher_code", None)
            voucher_code = ""
    membership_rate = Decimal(str(request.user.get_membership_discount()))
    membership_discount = (subtotal * membership_rate / Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    voucher_discount = (
        min(applied_voucher.voucher.discount_amount, max(subtotal - membership_discount, Decimal("0.00")))
        if applied_voucher
        else Decimal("0.00")
    )
    return render(
        request,
        "orders/cart.html",
        {
            "items": items,
            "subtotal": subtotal,
            "applied_voucher": applied_voucher,
            "voucher_code": voucher_code,
            "membership_discount": membership_discount,
            "voucher_discount": voucher_discount,
            "estimated_total": max(subtotal - membership_discount - voucher_discount, Decimal("0.00")),
            "stock_changed": any(
                item.quantity > item.product.stock_quantity for item in items
            ),
        },
    )


@login_required
@require_POST
def cart_item_page(request, item_id):
    if request.POST.get("action") == "delete":
        get_object_or_404(
            CartItem, pk=item_id, user=request.user
        ).delete()
        messages.success(request, "Cart item removed.")
        return redirect("orders:cart-page")
    if request.POST.get("action") == "remove_one":
        with transaction.atomic():
            item = get_object_or_404(
                CartItem.objects.select_for_update(),
                pk=item_id,
                user=request.user,
            )
            if item.quantity > 1:
                item.quantity -= 1
                item.save(update_fields=["quantity", "updated_at"])
                messages.success(request, "One item removed from your cart.")
            else:
                item.delete()
                messages.success(request, "Cart item removed.")
        return redirect("orders:cart-page")
    try:
        quantity = int(request.POST.get("quantity", ""))
    except (TypeError, ValueError):
        messages.error(request, "Enter a valid quantity.")
        return redirect("orders:cart-page")
    if quantity < 1:
        messages.error(request, "Quantity must be at least one.")
        return redirect("orders:cart-page")
    with transaction.atomic():
        item = get_object_or_404(
            CartItem.objects.select_for_update().select_related("product"),
            pk=item_id,
            user=request.user,
        )
        product = Product.objects.select_for_update().get(pk=item.product_id)
        if quantity > product.stock_quantity:
            messages.error(
                request,
                f"Only {product.stock_quantity} of {product.name} are available.",
            )
        else:
            item.quantity = quantity
            item.save(update_fields=["quantity", "updated_at"])
            messages.success(request, "Cart quantity updated.")
    return redirect("orders:cart-page")


@login_required
@require_POST
@transaction.atomic
def apply_cart_voucher(request):
    code = request.POST.get("voucher_code", "").strip()
    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
    if not code:
        request.session.pop("cart_voucher_code", None)
        if is_ajax:
            return JsonResponse(
                {
                    "ok": True,
                    "applied": False,
                    "message": "No voucher applied.",
                    "voucher_code": "",
                    "voucher_discount": "0.00",
                    "estimated_total": None,
                }
            )
        messages.info(request, "No voucher applied.")
        return redirect("orders:cart-page")
    try:
        voucher = validate_voucher(request.user, code)
    except ValidationError as exc:
        error_message = "; ".join(exc.messages)
        if is_ajax:
            return JsonResponse(
                {"ok": False, "message": error_message},
                status=400,
            )
        messages.error(request, error_message)
    else:
        request.session["cart_voucher_code"] = voucher.code
        if is_ajax:
            subtotal = sum(
                (
                    item.product.price * item.quantity
                    for item in CartItem.objects.filter(user=request.user).select_related(
                        "product"
                    )
                ),
                start=Decimal("0.00"),
            )
            membership_rate = Decimal(str(request.user.get_membership_discount()))
            membership_discount = (
                subtotal * membership_rate / Decimal("100")
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            voucher_discount = min(
                voucher.discount_amount,
                max(subtotal - membership_discount, Decimal("0.00")),
            )
            estimated_total = max(
                subtotal - membership_discount - voucher_discount,
                Decimal("0.00"),
            )
            return JsonResponse(
                {
                    "ok": True,
                    "applied": True,
                    "message": f"Voucher {voucher.code} is ready for checkout.",
                    "voucher_code": voucher.code,
                    "voucher_discount": str(voucher_discount),
                    "estimated_total": str(estimated_total),
                }
            )
        messages.success(request, f"Voucher {voucher.code} is ready for checkout.")
    return redirect("orders:cart-page")


@login_required
@require_http_methods(["GET", "POST"])
def checkout_page(request):
    product_id = request.GET.get("product_id") or request.POST.get("product_id")
    quantity = request.GET.get("quantity", "1") if request.method == "GET" else request.POST.get("quantity", "1")
    selected_items = None
    cart_item_ids = None
    buy_now_product = None
    checkout_items = []
    if product_id:
        cart_item_ids = []
        try:
            product_id = int(product_id)
            quantity = int(quantity)
        except (TypeError, ValueError):
            messages.error(request, "Choose a valid product and quantity.")
            return redirect("products:shop")
        if quantity < 1:
            messages.error(request, "Quantity must be at least one.")
            return redirect("products:shop_detail", product_id=product_id)
        try:
            buy_now_product = Product.objects.get(pk=product_id, is_active=True)
        except Product.DoesNotExist:
            messages.error(request, "This product is no longer available.")
            return redirect("products:shop")
        selected_items = [{"product_id": product_id, "quantity": quantity}]
        checkout_items = [{"product": buy_now_product, "quantity": quantity}]
        checkout_items[0]["line_total"] = buy_now_product.price * quantity
        if quantity > buy_now_product.stock_quantity:
            messages.error(
                request,
                f"Only {buy_now_product.stock_quantity} of {buy_now_product.name} are available.",
            )
    else:
        item_ids = (
            request.GET.getlist("item_id")
            if request.method == "GET"
            else request.POST.getlist("item_id")
        )
        cart_items = CartItem.objects.filter(user=request.user).select_related(
            "product", "product__brand", "product__category"
        )
        if item_ids:
            try:
                parsed_ids = [int(value) for value in item_ids]
            except (TypeError, ValueError):
                messages.error(request, "Choose valid cart items for checkout.")
                return redirect("orders:cart-page")
            if len(set(parsed_ids)) != len(parsed_ids):
                messages.error(request, "Duplicate cart items cannot be checked out.")
                return redirect("orders:cart-page")
            cart_items = cart_items.filter(pk__in=parsed_ids)
            if cart_items.count() != len(parsed_ids):
                messages.error(request, "One or more selected cart items are unavailable.")
                return redirect("orders:cart-page")
        else:
            item_ids = list(cart_items.values_list("pk", flat=True))
            cart_items = CartItem.objects.filter(
                user=request.user, pk__in=item_ids
            ).select_related("product", "product__brand", "product__category")
        checkout_items = [
            {
                "cart_item_id": item.pk,
                "product": item.product,
                "quantity": item.quantity,
                "line_total": item.product.price * item.quantity,
            }
            for item in cart_items
        ]
        cart_item_ids = [item["cart_item_id"] for item in checkout_items]
        selected_items = [
            {"product_id": item["product"].pk, "quantity": item["quantity"]}
            for item in checkout_items
        ]
        if not checkout_items:
            messages.error(request, "Your cart is empty.")
            return redirect("orders:cart-page")

    if request.method == "POST":
        try:
            address_id = int(request.POST.get("address_id", ""))
        except (TypeError, ValueError):
            messages.error(request, "Choose a delivery address.")
        else:
            try:
                order = create_order(
                    request.user,
                    address_id,
                    voucher_code=(
                        request.POST.get("voucher_code")
                        or request.session.get("cart_voucher_code")
                        or None
                    ),
                    selected_items=selected_items,
                    cart_item_ids=cart_item_ids,
                )
            except ValidationError as exc:
                messages.error(request, "; ".join(exc.messages))
            else:
                request.session.pop("cart_voucher_code", None)
                return redirect("orders:purchase", order_id=order.pk)

    addresses = DeliveryAddress.objects.filter(user=request.user)
    if not addresses.exists():
        messages.info(request, "Add a delivery address before checking out.")
    vouchers = UserVoucher.objects.filter(
        user=request.user,
        status=UserVoucher.STATUS_AVAILABLE,
        voucher__is_active=True,
        voucher__expiry_date__gte=timezone.localdate(),
    ).select_related("voucher")
    subtotal = sum(
        (item["product"].price * item["quantity"] for item in checkout_items),
        start=Decimal("0.00"),
    )
    selected_voucher = request.POST.get(
        "voucher_code", request.session.get("cart_voucher_code", "")
    )
    selected_voucher_record = next(
        (
            item
            for item in vouchers
            if item.voucher.code == selected_voucher
        ),
        None,
    )
    membership_rate = Decimal(str(request.user.get_membership_discount()))
    membership_discount = (subtotal * membership_rate / Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    voucher_discount = (
        min(
            selected_voucher_record.voucher.discount_amount,
            max(subtotal - membership_discount, Decimal("0.00")),
        )
        if selected_voucher_record
        else Decimal("0.00")
    )
    discount = membership_discount + voucher_discount
    checkout_return_url = _checkout_return_url(
        product_id=buy_now_product.pk if buy_now_product else None,
        quantity=quantity,
        cart_item_ids=cart_item_ids,
    )
    return render(
        request,
        "orders/checkout.html",
        {
            "addresses": addresses,
            "vouchers": vouchers,
            "buy_now_product": buy_now_product,
            "quantity": quantity,
            "checkout_items": checkout_items,
            "subtotal": subtotal,
            "discount": discount,
            "membership_discount": membership_discount,
            "voucher_discount": voucher_discount,
            "selected_voucher": selected_voucher,
            "checkout_return_url": checkout_return_url,
            "shipping": Decimal("0.00"),
            "total": max(subtotal - discount, Decimal("0.00")),
        },
    )


@login_required
@require_http_methods(["GET"])
def order_history_page(request):
    orders = (
        Order.objects.filter(user=request.user)
        .select_related("payment")
        .prefetch_related("items", "receipt")
    )
    selected_status = request.GET.get("status", "all")
    statuses = {
        "to-pay": [Order.STATUS_PENDING],
        "to-ship": [Order.STATUS_PAID, Order.STATUS_PROCESSING],
        "to-receive": [Order.STATUS_SHIPPED],
        "completed": [Order.STATUS_DELIVERED],
        "cancelled": [Order.STATUS_CANCELLED],
    }
    if selected_status in statuses:
        orders = orders.filter(status__in=statuses[selected_status])
    return render(
        request,
        "orders/order_history.html",
        {"orders": orders, "selected_status": selected_status},
    )


@login_required
@require_http_methods(["GET"])
def purchase_page(request, order_id):
    order = get_object_or_404(
        Order.objects.select_related("payment", "address").prefetch_related(
            "items", "receipt"
        ),
        pk=order_id,
        user=request.user,
    )
    return render(request, "orders/purchase.html", {"order": order})


@login_required
@require_POST
def stripe_checkout(request, order_id):
    order = get_object_or_404(
        Order.objects.select_related("payment"),
        pk=order_id,
        user=request.user,
    )
    if order.status != Order.STATUS_PENDING:
        messages.error(request, "This order is no longer awaiting payment.")
        return redirect("orders:purchase", order_id=order.pk)
    if not settings.STRIPE_SECRET_KEY:
        messages.error(request, "Stripe is not configured yet. Add STRIPE_SECRET_KEY to .env.")
        return redirect("orders:purchase", order_id=order.pk)

    stripe.api_key = settings.STRIPE_SECRET_KEY
    session_data = {
        "mode": "payment",
        "line_items": [{
            "price_data": {
                "currency": settings.STRIPE_CURRENCY,
                "product_data": {"name": f"TECHSTORE Order #{order.pk}"},
                "unit_amount": int(order.total * 100),
            },
            "quantity": 1,
        }],
        "metadata": {"order_id": str(order.pk), "user_id": str(request.user.pk)},
        "success_url": request.build_absolute_uri(
            reverse("orders:purchase", args=[order.pk])
        ) + "?stripe_session_id={CHECKOUT_SESSION_ID}",
        "cancel_url": request.build_absolute_uri(
            reverse("orders:purchase", args=[order.pk])
        ),
    }
    if request.user.email:
        session_data["customer_email"] = request.user.email
    try:
        session = stripe.checkout.Session.create(**session_data)
    except stripe.error.StripeError as exc:
        messages.error(request, f"Stripe could not start checkout: {exc.user_message or str(exc)}")
        return redirect("orders:purchase", order_id=order.pk)
    return redirect(session.url)


@csrf_exempt
@require_POST
def stripe_webhook(request):
    if not settings.STRIPE_WEBHOOK_SECRET:
        return HttpResponse("Stripe webhook is not configured.", status=503)
    signature = request.META.get("HTTP_STRIPE_SIGNATURE", "")
    try:
        event = stripe.Webhook.construct_event(
            request.body, signature, settings.STRIPE_WEBHOOK_SECRET
        )
    except (ValueError, stripe.error.SignatureVerificationError):
        return HttpResponse("Invalid Stripe webhook.", status=400)

    if event["type"] in {
        "checkout.session.completed",
        "checkout.session.async_payment_succeeded",
    }:
        event_data = event.to_dict()
        session = event_data["data"]["object"]
        order_id = (session.get("metadata") or {}).get("order_id")
        if order_id and (
            event["type"] != "checkout.session.completed"
            or session.get("payment_status") == "paid"
        ):
            try:
                order = Order.objects.select_related("user").get(pk=int(order_id))
                simulate_payment(
                    order.user,
                    order.pk,
                    succeeded=True,
                    provider="stripe",
                    transaction_id=session.get("id"),
                )
            except (Order.DoesNotExist, TypeError, ValueError, ValidationError):
                return HttpResponse("Unable to fulfil Stripe order.", status=400)
    return HttpResponse(status=200)


@login_required
@require_http_methods(["GET"])
def receipt_page(request, order_id):
    order = get_object_or_404(
        Order.objects.select_related("payment").prefetch_related("items", "receipt"),
        pk=order_id,
        user=request.user,
    )
    if order.status in (Order.STATUS_PENDING, Order.STATUS_CANCELLED):
        messages.error(request, "A receipt is available after successful payment.")
        return redirect("orders:purchase", order_id=order.pk)
    if not hasattr(order, "receipt"):
        messages.error(request, "The receipt for this order is not available.")
        return redirect("orders:purchase", order_id=order.pk)
    return render(request, "orders/receipt.html", {"order": order})


@login_required
@require_POST
def cancel_order_page(request, order_id):
    try:
        cancel_order(request.user, order_id)
    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages))
    else:
        messages.success(request, "Your order has been cancelled.")
    return redirect("orders:purchase", order_id=order_id)


@login_required
@require_http_methods(["GET", "POST"])
def address_book(request):
    next_url = request.POST.get("next") or request.GET.get("next")
    if next_url and not url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        next_url = None
    if request.method == "POST":
        address_id = request.POST.get("address_id")
        address = None
        if address_id:
            address = get_object_or_404(
                DeliveryAddress, pk=address_id, user=request.user
            )

        form = DeliveryAddressForm(request.POST, instance=address)
        if form.is_valid():
            saved_address = form.save(commit=False)
            saved_address.user = request.user
            is_default = form.cleaned_data["is_default"]
            has_addresses = DeliveryAddress.objects.filter(user=request.user).exists()

            if is_default or not has_addresses:
                DeliveryAddress.objects.filter(user=request.user).exclude(
                    pk=address.pk if address else None
                ).update(is_default=False)

            saved_address.is_default = is_default or not has_addresses
            saved_address.save()
            messages.success(
                request,
                "Delivery address updated." if address else "Delivery address saved.",
            )
            return redirect(next_url or "orders:address-book")

        messages.error(request, " ".join(form.non_field_errors()) or "Please correct the delivery address details.")
        for errors in form.errors.values():
            messages.error(request, " ".join(errors))
    addresses = DeliveryAddress.objects.filter(user=request.user)
    return render(
        request,
        "orders/address_book.html",
        {"addresses": addresses, "next_url": next_url},
    )


@login_required
@require_POST
def delete_address_page(request, address_id):
    address = get_object_or_404(DeliveryAddress, pk=address_id, user=request.user)
    was_default = address.is_default
    address.delete()
    if was_default:
        replacement = DeliveryAddress.objects.filter(user=request.user).first()
        if replacement:
            replacement.is_default = True
            replacement.save(update_fields=["is_default"])
    messages.success(request, "Delivery address deleted.")
    return redirect("orders:address-book")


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
    with transaction.atomic():
        try:
            product = Product.objects.select_for_update().get(
                pk=product_id, is_active=True
            )
        except Product.DoesNotExist:
            return _error("Product not found.", 404)
        item = CartItem.objects.select_for_update().filter(
            user=request.user, product=product
        ).first()
        created = item is None
        if created:
            if quantity > product.stock_quantity:
                return _error(f"Only {product.stock_quantity} of this product are available.")
            item = CartItem.objects.create(
                user=request.user, product=product, quantity=quantity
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
    if request.method == "DELETE":
        get_object_or_404(CartItem, pk=item_id, user=request.user).delete()
        return JsonResponse({"deleted": True})

    try:
        payload = _payload(request)
    except ValueError as exc:
        return _error(str(exc))
    quantity = payload.get("quantity")
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
        return _error("quantity must be a positive integer.")
    with transaction.atomic():
        item = get_object_or_404(
            CartItem.objects.select_for_update().select_related("product"),
            pk=item_id,
            user=request.user,
        )
        product = Product.objects.select_for_update().get(pk=item.product_id)
        if quantity > product.stock_quantity:
            return _error(f"Only {product.stock_quantity} of this product are available.")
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
            cart_item_ids=payload.get("cart_item_ids"),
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
    return _error(
        "Direct payment is disabled. Create a Stripe Checkout Session instead.",
        status=410,
    )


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
