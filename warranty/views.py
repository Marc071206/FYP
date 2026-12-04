from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from orders.models import Order, OrderItem
from products.models import Product

from .models import WarrantyClaim, WarrantyRegistration

REGISTERABLE_ORDER_STATUSES = (
    Order.STATUS_PAID,
    Order.STATUS_PROCESSING,
    Order.STATUS_SHIPPED,
    Order.STATUS_DELIVERED,
)


@login_required
def warranty_dashboard(request):
    warranties = WarrantyRegistration.objects.filter(user=request.user).select_related(
        "product", "order_item__order"
    )
    # 刷新过期状态
    today = timezone.localdate()
    for w in warranties:
        if w.status == WarrantyRegistration.STATUS_ACTIVE and w.expiry_date < today:
            w.status = WarrantyRegistration.STATUS_EXPIRED
            w.save(update_fields=["status", "updated_at"])

    # 查找用户已支付/已发货/已送达但尚未登记保修的订单商品
    unregistered_items = OrderItem.objects.filter(
        order__user=request.user,
        order__status__in=REGISTERABLE_ORDER_STATUSES,
        warranty_registration__isnull=True,
    ).select_related("order", "product")

    claims = WarrantyClaim.objects.filter(user=request.user).select_related(
        "warranty", "warranty__product"
    )

    active_count = sum(1 for w in warranties if w.is_valid)
    open_claims_count = claims.exclude(
        status__in=[WarrantyClaim.STATUS_COMPLETED, WarrantyClaim.STATUS_REJECTED]
    ).count()

    context = {
        "warranties": warranties,
        "unregistered_items": unregistered_items,
        "claims": claims,
        "active_count": active_count,
        "open_claims_count": open_claims_count,
    }
    return render(request, "warranty/dashboard.html", context)


@login_required
def register_warranty(request):
    products = Product.objects.filter(is_active=True).select_related("brand")
    selected_item = None
    item_id = request.GET.get("order_item") or request.POST.get("order_item_id")

    if item_id:
        selected_item = OrderItem.objects.filter(
            pk=item_id,
            order__user=request.user,
            order__status__in=REGISTERABLE_ORDER_STATUSES,
            warranty_registration__isnull=True,
        ).select_related("order", "product").first()

    if request.method == "POST":
        serial_number = request.POST.get("serial_number", "").strip()
        purchase_date_str = request.POST.get("purchase_date", "").strip()
        receipt_proof = request.FILES.get("receipt_proof")

        if not serial_number:
            messages.error(request, "Please enter the device serial number.")
            return redirect(request.get_full_path())
        if len(serial_number) > 100:
            messages.error(request, "Serial numbers must be 100 characters or fewer.")
            return redirect(request.get_full_path())

        if selected_item:
            product = selected_item.product
            purchase_date = selected_item.order.created_at.date()
        else:
            product_id = request.POST.get("product")
            product = get_object_or_404(Product, pk=product_id, is_active=True)
            if purchase_date_str:
                try:
                    purchase_date = date.fromisoformat(purchase_date_str)
                except ValueError:
                    messages.error(request, "Enter a valid purchase date.")
                    return redirect(request.get_full_path())
                if purchase_date > timezone.localdate():
                    messages.error(request, "Purchase date cannot be in the future.")
                    return redirect(request.get_full_path())
            else:
                purchase_date = timezone.localdate()

        warranty = WarrantyRegistration.objects.create(
            user=request.user,
            product=product,
            order_item=selected_item,
            serial_number=serial_number,
            purchase_date=purchase_date,
            warranty_months=product.warranty_months,
            receipt_proof=receipt_proof,
        )
        messages.success(
            request,
            f"Warranty {warranty.warranty_code} registered for {product.name}.",
        )
        return redirect("warranty:dashboard")

    context = {
        "products": products,
        "selected_item": selected_item,
        "today": timezone.localdate().isoformat(),
    }
    return render(request, "warranty/register.html", context)


def warranty_lookup(request):
    query = request.GET.get("q", "").strip()
    result = None
    searched = False

    if query:
        searched = True
        result = (
            WarrantyRegistration.objects.select_related("product", "product__brand")
            .filter(warranty_code__iexact=query)
            .first()
        )
        if not result:
            result = (
                WarrantyRegistration.objects.select_related("product", "product__brand")
                .filter(serial_number__iexact=query)
                .first()
            )

    context = {
        "query": query,
        "result": result,
        "searched": searched,
    }
    return render(request, "warranty/lookup.html", context)


@login_required
def submit_claim(request, warranty_id):
    warranty = get_object_or_404(WarrantyRegistration, pk=warranty_id, user=request.user)

    if not warranty.is_valid:
        messages.error(request, "This warranty has expired or is void and cannot be claimed.")
        return redirect("warranty:dashboard")

    if request.method == "POST":
        issue_type = request.POST.get("issue_type", WarrantyClaim.ISSUE_HARDWARE)
        if issue_type not in dict(WarrantyClaim.ISSUE_CHOICES):
            messages.error(request, "Choose a valid issue category.")
            return redirect("warranty:submit_claim", warranty_id=warranty.id)
        description = request.POST.get("description", "").strip()
        evidence_image = request.FILES.get("evidence_image")

        if not description:
            messages.error(request, "Please describe the issue with your device.")
            return redirect("warranty:submit_claim", warranty_id=warranty.id)

        claim = WarrantyClaim.objects.create(
            warranty=warranty,
            user=request.user,
            issue_type=issue_type,
            description=description,
            evidence_image=evidence_image,
        )
        messages.success(
            request,
            f"Claim {claim.claim_number} submitted. Our service team will review it shortly.",
        )
        return redirect("warranty:dashboard")

    context = {
        "warranty": warranty,
        "issue_choices": WarrantyClaim.ISSUE_CHOICES,
    }
    return render(request, "warranty/claim_form.html", context)
