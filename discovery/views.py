import json
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils import timezone
from django.views.decorators.http import require_POST

from products.models import Brand, Category, Product

from .models import FinderPreference, WishlistItem


USE_CASE_KEYWORDS = {
    "gaming": {
        "label": "Gaming & High Performance",
        "keywords": ["gaming", "rtx", "gtx", "radeon", "ryzen 7", "ryzen 9", "i7", "i9", "144hz", "165hz", "240hz", "rgb", "mechanical", "gpu", "fps"],
    },
    "work": {
        "label": "Office & Productivity",
        "keywords": ["office", "business", "productivity", "ergonomic", "wireless", "ultrabook", "thinkpad", "dock", "quiet", "compact", "usb-c"],
    },
    "creative": {
        "label": "Content Creation & Design",
        "keywords": ["creator", "4k", "oled", "ips", "color", "32gb", "64gb", "studio", "render", "editing", "thunderbolt", "stylus"],
    },
    "student": {
        "label": "Student & Everyday Study",
        "keywords": ["student", "lightweight", "portable", "battery", "value", "budget", "essential", "everyday", "wifi", "webcam"],
    },
}


def _parse_decimal(value):
    if not value:
        return None
    try:
        parsed = Decimal(str(value).strip())
        return parsed if parsed > 0 else None
    except (InvalidOperation, ValueError):
        return None


def device_finder(request):
    categories = Category.objects.all()
    brands = Brand.objects.all()

    selected_category = request.GET.get("category", "").strip()
    selected_brand = request.GET.get("brand", "").strip()
    selected_use_case = request.GET.get("use_case", "").strip()
    max_budget_raw = request.GET.get("max_budget", "").strip()
    in_stock_only = request.GET.get("in_stock") == "1"

    max_budget = _parse_decimal(max_budget_raw)

    products_qs = (
        Product.objects.filter(is_active=True)
        .select_related("brand", "category")
        .prefetch_related("reviews", "price_history")
    )

    if selected_category.isdigit():
        products_qs = products_qs.filter(category_id=int(selected_category))
    if selected_brand.isdigit():
        products_qs = products_qs.filter(brand_id=int(selected_brand))
    if max_budget is not None:
        products_qs = products_qs.filter(price__lte=max_budget)
    if in_stock_only:
        products_qs = products_qs.filter(stock_quantity__gt=0)

    # Save search preference for logged-in users when filters are actively submitted
    has_searched = any([selected_category, selected_brand, selected_use_case, max_budget_raw, in_stock_only])
    if request.user.is_authenticated and has_searched:
        FinderPreference.objects.create(
            user=request.user,
            category_id=int(selected_category) if selected_category.isdigit() else None,
            brand_id=int(selected_brand) if selected_brand.isdigit() else None,
            use_case=selected_use_case if selected_use_case in USE_CASE_KEYWORDS else "",
            max_budget=max_budget,
        )

    wishlisted_ids = set()
    if request.user.is_authenticated:
        wishlisted_ids = set(
            WishlistItem.objects.filter(user=request.user).values_list("product_id", flat=True)
        )

    use_case_info = USE_CASE_KEYWORDS.get(selected_use_case)
    keywords = use_case_info["keywords"] if use_case_info else []

    recommendations = []
    for product in products_qs:
        score = 50  # Base score
        reasons = []

        # Inspect name, description, category, and JSON specifications
        specs_text = json.dumps(product.specifications or {}).lower()
        searchable_blob = f"{product.name} {product.description} {product.category.name} {specs_text}".lower()

        if keywords:
            matched_terms = [kw for kw in keywords if kw in searchable_blob]
            if matched_terms:
                score += min(35, len(matched_terms) * 10)
                reasons.append(f"Optimized for {use_case_info['label']}")
            else:
                score -= 10

        if max_budget is not None and product.price <= max_budget:
            savings = max_budget - product.price
            if savings > 0:
                score += 10
                reasons.append(f"RM {savings:.2f} under your budget")
            else:
                reasons.append("Exact budget match")

        avg_rating = product.average_rating
        if avg_rating:
            score += int(round(avg_rating * 2))
            if avg_rating >= 4.0:
                reasons.append(f"Top rated ({avg_rating:.1f}★)")

        if product.stock_quantity > 0:
            score += 5
            reasons.append("Ready to ship")
        else:
            score -= 15

        # Extract up to 4 clean spec highlights from JSONField
        spec_highlights = []
        if isinstance(product.specifications, dict):
            for k, v in list(product.specifications.items())[:4]:
                spec_highlights.append(f"{k}: {v}")

        if not reasons:
            reasons.append("Popular catalog pick")

        recommendations.append(
            {
                "product": product,
                "score": max(10, min(99, score)),
                "reasons": reasons[:3],
                "spec_highlights": spec_highlights,
                "is_wishlisted": product.id in wishlisted_ids,
            }
        )

    recommendations.sort(key=lambda item: (item["score"], -float(item["product"].price)), reverse=True)

    context = {
        "categories": categories,
        "brands": brands,
        "use_cases": USE_CASE_KEYWORDS,
        "selected_category": selected_category,
        "selected_brand": selected_brand,
        "selected_use_case": selected_use_case,
        "max_budget": max_budget_raw,
        "in_stock_only": in_stock_only,
        "has_searched": has_searched,
        "recommendations": recommendations,
        "wishlist_count": len(wishlisted_ids),
    }
    return render(request, "discovery/finder.html", context)


@login_required
def wishlist_view(request):
    items = (
        WishlistItem.objects.filter(user=request.user)
        .select_related("product", "product__brand", "product__category")
        .prefetch_related("product__price_history")
    )
    dropped_count = sum(1 for item in items if item.is_price_dropped)
    context = {
        "wishlist_items": items,
        "dropped_count": dropped_count,
    }
    return render(request, "discovery/wishlist.html", context)


@login_required
@require_POST
def toggle_wishlist(request, product_id):
    product = get_object_or_404(Product, pk=product_id, is_active=True)
    existing = WishlistItem.objects.filter(user=request.user, product=product).first()

    if existing:
        existing.delete()
        added = False
        msg = f"Removed {product.name} from your wishlist."
    else:
        raw_target = request.POST.get("target_price", "").strip()
        target_price = _parse_decimal(raw_target) if raw_target else None
        if raw_target and target_price is None:
            messages.error(request, "Enter a valid target price greater than zero.")
            return redirect(reverse("discovery:wishlist"))
        note = request.POST.get("note", "").strip()[:255]
        WishlistItem.objects.create(
            user=request.user,
            product=product,
            target_price=target_price,
            note=note,
        )
        added = True
        msg = f"Saved {product.name} to your wishlist."

    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        count = WishlistItem.objects.filter(user=request.user).count()
        return JsonResponse({"added": added, "message": msg, "wishlist_count": count})

    messages.success(request, msg)
    next_url = request.POST.get("next") or request.META.get("HTTP_REFERER")
    if not next_url or not url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        next_url = reverse("discovery:wishlist")
    return redirect(next_url)


@login_required
@require_POST
def update_wishlist_item(request, item_id):
    item = get_object_or_404(WishlistItem, pk=item_id, user=request.user)
    raw_target = request.POST.get("target_price", "").strip()
    target_price = _parse_decimal(raw_target) if raw_target else None
    if raw_target and target_price is None:
        messages.error(request, "Enter a valid target price greater than zero.")
        return redirect("discovery:wishlist")
    item.target_price = target_price
    item.note = request.POST.get("note", "").strip()[:255]
    item.save(update_fields=["target_price", "note"])
    messages.success(request, f"Updated alert settings for {item.product.name}.")
    return redirect("discovery:wishlist")


def price_history_view(request, product_id=None):
    all_products = Product.objects.filter(is_active=True).select_related("brand", "category").order_by("name")

    if not all_products.exists():
        return render(request, "discovery/price_history.html", {"all_products": [], "product": None})

    query_product_id = request.GET.get("product")
    target_id = product_id or (int(query_product_id) if query_product_id and query_product_id.isdigit() else None)

    if target_id:
        product = get_object_or_404(Product, pk=target_id, is_active=True)
    else:
        product = all_products.first()

    history_records = list(product.price_history.all().order_by("changed_at"))

    labels = []
    prices = []

    if history_records:
        # Start chart with the initial price before the first recorded change
        first_record = history_records[0]
        labels.append(product.created_at.strftime("%d %b %Y"))
        prices.append(float(first_record.old_price))

        for record in history_records:
            labels.append(record.changed_at.strftime("%d %b %Y %H:%M"))
            prices.append(float(record.new_price))

        # Ensure latest current price is represented
        if float(product.price) != prices[-1]:
            labels.append(timezone.now().strftime("%d %b %Y (Now)"))
            prices.append(float(product.price))
    else:
        # No price changes yet: plot clean baseline from creation date to today
        labels = [
            product.created_at.strftime("%d %b %Y"),
            timezone.now().strftime("%d %b %Y (Current)"),
        ]
        prices = [float(product.price), float(product.price)]

    lowest_price = min(prices)
    highest_price = max(prices)
    current_price = float(product.price)
    first_price = prices[0]

    change_percent = 0.0
    if first_price > 0:
        change_percent = round(((current_price - first_price) / first_price) * 100, 1)

    if len(history_records) == 0:
        buying_advice = "Stable pricing — no price fluctuations recorded since launch."
        advice_tone = "neutral"
    elif current_price <= lowest_price:
        buying_advice = "Great time to buy — currently at its all-time recorded lowest price."
        advice_tone = "good"
    elif current_price >= highest_price:
        buying_advice = "Currently at peak price — consider saving to your Wishlist with a target price alert."
        advice_tone = "warn"
    else:
        buying_advice = f"Priced RM {(highest_price - current_price):.2f} below its historical high."
        advice_tone = "good"

    is_wishlisted = False
    if request.user.is_authenticated:
        is_wishlisted = WishlistItem.objects.filter(user=request.user, product=product).exists()

    context = {
        "all_products": all_products,
        "product": product,
        "history_records": list(reversed(history_records)),
        "chart_labels": labels,
        "chart_prices": prices,
        "lowest_price": f"{lowest_price:.2f}",
        "highest_price": f"{highest_price:.2f}",
        "change_percent": change_percent,
        "buying_advice": buying_advice,
        "advice_tone": advice_tone,
        "is_wishlisted": is_wishlisted,
    }
    return render(request, "discovery/price_history.html", context)
