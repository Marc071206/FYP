import json
from decimal import Decimal, InvalidOperation

from django.core.paginator import Paginator
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import (
    Avg,
    Case,
    Count,
    IntegerField,
    OuterRef,
    Q,
    Subquery,
    Sum,
    Value,
    When,
)
from django.db.models.functions import Coalesce
from django.http import Http404
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods
from django.views.decorators.http import require_POST

from orders.models import Order, OrderItem
from discovery.models import WishlistItem

from .models import Brand, Category, PriceHistory, Product, Review


def shop(request):
    sold_count = (
        OrderItem.objects.filter(
            product_id=OuterRef("pk"),
            order__status__in=[
                Order.STATUS_PAID,
                Order.STATUS_PROCESSING,
                Order.STATUS_SHIPPED,
                Order.STATUS_DELIVERED,
            ],
        )
        .values("product_id")
        .annotate(total=Sum("quantity"))
        .values("total")[:1]
    )
    previous_price = (
        PriceHistory.objects.filter(product_id=OuterRef("pk"))
        .order_by("-changed_at")
        .values("old_price")[:1]
    )
    products = (
        Product.objects.filter(is_active=True, stock_quantity__gt=0)
        .select_related("brand", "category")
        .annotate(
            average_rating_value=Avg(
                "reviews__rating", filter=Q(reviews__is_approved=True)
            ),
            approved_review_count=Count(
                "reviews", filter=Q(reviews__is_approved=True), distinct=True
            ),
            sold_count=Coalesce(Subquery(sold_count), Value(0)),
            previous_price_value=Subquery(previous_price),
        )
    )
    categories = Category.objects.filter(
        products__is_active=True,
        products__stock_quantity__gt=0,
    ).distinct()
    brands = Brand.objects.filter(
        products__is_active=True,
        products__stock_quantity__gt=0,
    ).distinct()
    wishlisted_ids = set()
    if request.user.is_authenticated:
        wishlisted_ids = set(
            WishlistItem.objects.filter(user=request.user).values_list(
                "product_id", flat=True
            )
        )

    query = request.GET.get("q", "").strip()
    if query:
        products = products.filter(
            Q(name__icontains=query)
            | Q(brand__name__icontains=query)
            | Q(category__name__icontains=query)
            | Q(description__icontains=query)
        )
        products = products.annotate(
            relevance_score=Case(
                When(name__iexact=query, then=Value(4)),
                When(name__istartswith=query, then=Value(3)),
                When(brand__name__iexact=query, then=Value(2)),
                default=Value(1),
                output_field=IntegerField(),
            )
        )
    category = request.GET.get("category", "").strip()
    brand = request.GET.get("brand", "").strip()
    if category.lower() in {"all", "all categories", "none", "null", "undefined"}:
        category = ""
    if brand.lower() in {"all", "all brands", "none", "null", "undefined"}:
        brand = ""
    if category:
        products = (
            products.filter(category_id=category)
            if category.isdigit()
            else products.filter(category__name__iexact=category)
        )
    if brand:
        products = (
            products.filter(brand_id=brand)
            if brand.isdigit()
            else products.filter(brand__name__iexact=brand)
        )

    filter_error = None
    amounts = {}
    for key, lookup in (("min_price", "gte"), ("max_price", "lte")):
        raw_value = request.GET.get(key, "").strip()
        if raw_value.lower() in {"any", "any price", "none", "null", "undefined"}:
            raw_value = ""
        amounts[key] = raw_value
        if raw_value:
            try:
                amount = Decimal(raw_value)
                if not amount.is_finite() or amount < 0:
                    raise InvalidOperation
                products = products.filter(**{f"price__{lookup}": amount})
            except InvalidOperation:
                filter_error = "Enter finite, non-negative amounts for price filters."
                products = products.none()
                break

    if not filter_error and amounts["min_price"] and amounts["max_price"]:
        try:
            if Decimal(amounts["min_price"]) > Decimal(amounts["max_price"]):
                filter_error = "Minimum price cannot exceed maximum price."
                products = products.none()
        except InvalidOperation:
            pass

    rating_filter = request.GET.get("rating", "").strip()
    if rating_filter.lower() in {"any", "any rating", "none", "null", "undefined"}:
        rating_filter = ""
    if not filter_error and rating_filter:
        try:
            min_rating = Decimal(rating_filter)
            if not min_rating.is_finite() or not Decimal("1") <= min_rating <= Decimal(
                "5"
            ):
                raise InvalidOperation
            products = products.filter(average_rating_value__gte=min_rating)
        except InvalidOperation:
            filter_error = "Choose a minimum rating from 1 to 5."
            products = products.none()

    in_stock = request.GET.get("in_stock") == "1"
    if in_stock and not filter_error:
        products = products.filter(stock_quantity__gt=0)

    sort = request.GET.get("sort", "relevance")
    relevance_order = (
        ("-relevance_score", "-sold_count", "name")
        if query
        else ("-sold_count", "-approved_review_count", "-created_at", "name")
    )
    sort_fields = {
        "relevance": relevance_order,
        "featured": relevance_order,
        "newest": ("-created_at", "name"),
        "price_low": ("price", "name"),
        "price_high": ("-price", "name"),
        "top_rated": ("-average_rating_value", "-approved_review_count", "name"),
        "best_selling": ("-sold_count", "name"),
        "name": ("name",),
    }
    if sort not in sort_fields:
        sort = "featured"
    products = products.order_by(*sort_fields[sort])
    page_obj = Paginator(products, 12).get_page(request.GET.get("page"))
    for product in page_obj.object_list:
        product.discount_percent = None
        if (
            product.previous_price_value
            and product.previous_price_value > product.price
        ):
            product.discount_percent = int(
                (product.previous_price_value - product.price)
                * Decimal("100")
                / product.previous_price_value
            )

    return render(
        request,
        "products/product_list.html",
        {
            "products": page_obj.object_list,
            "page_obj": page_obj,
            "categories": categories,
            "brands": brands,
            "wishlisted_ids": wishlisted_ids,
            "search_query": query,
            "selected_category": category,
            "selected_brand": brand,
            "min_price": amounts["min_price"],
            "max_price": amounts["max_price"],
            "selected_rating": rating_filter,
            "in_stock": in_stock,
            "selected_sort": sort,
            "filter_error": filter_error,
        },
    )


def shop_detail(request, product_id):
    product = (
        Product.objects.select_related("brand", "category")
        .prefetch_related("images", "reviews__user", "price_history")
        .filter(pk=product_id, is_active=True)
        .first()
    )
    if product is None:
        raise Http404("Product not found.")

    related_products = (
        Product.objects.filter(
            is_active=True,
            category=product.category,
        )
        .exclude(pk=product.pk)
        .select_related("brand", "category")[:4]
    )
    approved_reviews = product.reviews.filter(is_approved=True).select_related("user")
    rating_counts = {
        row["rating"]: row["count"]
        for row in product.reviews.filter(is_approved=True)
        .values("rating")
        .annotate(count=Count("id"))
    }
    review_count = sum(rating_counts.values())
    return render(
        request,
        "products/product_detail.html",
        {
            "product": product,
            "related_products": related_products,
            "reviews": approved_reviews,
            "average_rating": product.average_rating,
            "review_count": review_count,
            "rating_breakdown": [
                {
                    "rating": rating,
                    "count": rating_counts.get(rating, 0),
                    "percent": (
                        rating_counts.get(rating, 0) * 100 // review_count
                        if review_count
                        else 0
                    ),
                }
                for rating in range(5, 0, -1)
            ],
            "user_review": (
                product.reviews.filter(user=request.user).first()
                if request.user.is_authenticated
                else None
            ),
        },
    )


@require_GET
def compare_products_page(request):
    raw_ids = request.GET.getlist("ids")
    if len(raw_ids) == 1 and "," in raw_ids[0]:
        raw_ids = raw_ids[0].split(",")
    try:
        product_ids = list(dict.fromkeys(int(value) for value in raw_ids if value))
    except ValueError:
        raise Http404("Invalid product selection.")
    if not 2 <= len(product_ids) <= 4:
        raise Http404("Choose between two and four products to compare.")
    products = list(
        Product.objects.filter(pk__in=product_ids, is_active=True)
        .select_related("brand", "category")
        .annotate(
            approved_average=Avg("reviews__rating", filter=Q(reviews__is_approved=True))
        )
    )
    if len(products) != len(product_ids):
        raise Http404("One or more selected products are unavailable.")

    min_price = min(product.price for product in products)
    top_pick = max(
        products,
        key=lambda product: (
            float(product.approved_average or 0) / 5 * 0.6
            + float(min_price / product.price) * 0.4,
            -product.pk,
        ),
    )
    spec_names = sorted({key for product in products for key in product.specifications})
    spec_rows = [
        {
            "name": name,
            "values": [
                {"value": product.specifications.get(name, "—")} for product in products
            ],
        }
        for name in spec_names
    ]
    highest_rating_value = max(product.approved_average or 0 for product in products)
    longest_warranty_value = max(product.warranty_months for product in products)
    for product in products:
        product.approved_rating = product.approved_average or 0
        product.is_lowest_price = product.price == min_price
        product.is_highest_rated = product.approved_rating == highest_rating_value
        product.is_longest_warranty = product.warranty_months == longest_warranty_value
    return render(
        request,
        "products/product_compare.html",
        {
            "products": products,
            "smart_pick": top_pick,
            "specification_rows": spec_rows,
            "lowest_price": min(products, key=lambda product: product.price),
            "highest_rated": max(
                products,
                key=lambda product: (product.approved_average or 0, -product.pk),
            ),
            "longest_warranty": max(
                products, key=lambda product: (product.warranty_months, -product.pk)
            ),
        },
    )


@login_required
@require_POST
def submit_review_page(request, product_id):
    product = get_object_or_404(Product, pk=product_id, is_active=True)
    if request.POST.get("action") == "delete":
        deleted, _ = Review.objects.filter(product=product, user=request.user).delete()
        if deleted:
            messages.success(request, "Your review has been deleted.")
        else:
            messages.error(request, "You have not reviewed this product.")
        return redirect("products:shop_detail", product_id=product.pk)

    try:
        rating = int(request.POST.get("rating", ""))
    except (TypeError, ValueError):
        rating = 0
    title = request.POST.get("title", "").strip()
    comment = request.POST.get("comment", "").strip()
    if not 1 <= rating <= 5:
        messages.error(request, "Choose a rating from 1 to 5.")
        return redirect("products:shop_detail", product_id=product.pk)
    if len(title) > 150:
        messages.error(request, "Review titles must be 150 characters or fewer.")
        return redirect("products:shop_detail", product_id=product.pk)

    Review.objects.update_or_create(
        product=product,
        user=request.user,
        defaults={
            "rating": rating,
            "title": title,
            "comment": comment,
            "is_approved": False,
            "moderated_by": None,
        },
    )
    messages.success(request, "Your review was submitted for moderation.")
    return redirect("products:shop_detail", product_id=product.pk)


def _product_data(product):
    return {
        "id": product.pk,
        "name": product.name,
        "brand": product.brand.name,
        "category": product.category.name,
        "description": product.description,
        "specifications": product.specifications,
        "price": str(product.price),
        "stock_quantity": product.stock_quantity,
        "is_low_stock": product.is_low_stock,
        "warranty_months": product.warranty_months,
        "image": product.image_url,
        "images": [
            {"url": image.image_url, "alt_text": image.alt_text}
            for image in product.images.all()
        ],
        "average_rating": product.average_rating,
        "review_count": product.reviews.filter(is_approved=True).count(),
    }


def _error(message, status=400):
    return JsonResponse({"error": message}, status=status)


@require_GET
def product_list(request):
    products = Product.objects.filter(is_active=True).select_related(
        "brand", "category"
    )
    query = request.GET.get("q", "").strip()
    if query:
        products = products.filter(
            Q(name__icontains=query)
            | Q(brand__name__icontains=query)
            | Q(category__name__icontains=query)
            | Q(description__icontains=query)
        )
    category = request.GET.get("category")
    brand = request.GET.get("brand")
    if category:
        products = products.filter(category__name__iexact=category)
    if brand:
        products = products.filter(brand__name__iexact=brand)
    try:
        for key, lookup in (("min_price", "gte"), ("max_price", "lte")):
            raw_value = request.GET.get(key)
            if raw_value:
                amount = Decimal(raw_value)
                if not amount.is_finite() or amount < 0:
                    return _error("Price filters must be finite non-negative amounts.")
                products = products.filter(**{f"price__{lookup}": amount})
    except (InvalidOperation, ValueError):
        return _error("Price filters must be valid decimal amounts.")
    if request.GET.get("in_stock") == "true":
        products = products.filter(stock_quantity__gt=0)
    return JsonResponse({"products": [_product_data(p) for p in products]})


@require_GET
def product_detail(request, product_id):
    try:
        product = (
            Product.objects.select_related("brand", "category")
            .prefetch_related("images", "reviews__user", "price_history")
            .get(pk=product_id, is_active=True)
        )
    except Product.DoesNotExist:
        return _error("Product not found.", 404)
    data = _product_data(product)
    data["reviews"] = [
        {
            "id": review.pk,
            "username": review.user.username,
            "rating": review.rating,
            "title": review.title,
            "comment": review.comment,
            "created_at": review.created_at.isoformat(),
        }
        for review in product.reviews.filter(is_approved=True).select_related("user")
    ]
    data["price_history"] = [
        {
            "old_price": str(item.old_price),
            "new_price": str(item.new_price),
            "changed_at": item.changed_at.isoformat(),
        }
        for item in product.price_history.all()
    ]
    return JsonResponse(data)


@require_GET
def compare_products(request):
    raw_ids = request.GET.get("ids", "")
    try:
        product_ids = list(
            dict.fromkeys(int(value) for value in raw_ids.split(",") if value)
        )
    except ValueError:
        return _error("Product IDs must be comma-separated integers.")
    if not 2 <= len(product_ids) <= 4:
        return _error("Compare between two and four products.")
    products = list(
        Product.objects.filter(pk__in=product_ids, is_active=True)
        .select_related("brand", "category")
        .annotate(
            approved_average=Avg("reviews__rating", filter=Q(reviews__is_approved=True))
        )
    )
    if len(products) != len(product_ids):
        return _error("One or more products are unavailable.", 404)

    min_price = min(product.price for product in products)
    scored = []
    for product in products:
        rating_score = float(product.approved_average or 0) / 5
        price_score = float(min_price / product.price) if product.price else 0
        scored.append((rating_score * 0.6 + price_score * 0.4, product))
    top_pick = max(scored, key=lambda entry: (entry[0], -entry[1].pk))[1]

    spec_names = sorted({key for product in products for key in product.specifications})
    differences = {
        name: {
            str(product.pk): product.specifications.get(name) for product in products
        }
        for name in spec_names
        if len({str(product.specifications.get(name)) for product in products}) > 1
    }
    return JsonResponse(
        {
            "products": [_product_data(product) for product in products],
            "specification_differences": differences,
            "smart_pick": {
                "product_id": top_pick.pk,
                "reason": "Balances customer rating (60%) and price competitiveness (40%).",
            },
            "lowest_price_product_id": min(
                products, key=lambda product: product.price
            ).pk,
            "highest_rated_product_id": max(
                products,
                key=lambda product: (product.approved_average or 0, -product.pk),
            ).pk,
        }
    )


@login_required
@require_http_methods(["POST", "DELETE"])
def submit_review(request, product_id):
    try:
        product = Product.objects.get(pk=product_id, is_active=True)
    except Product.DoesNotExist:
        return _error("Product not found.", 404)
    if request.method == "DELETE":
        deleted, _ = Review.objects.filter(product=product, user=request.user).delete()
        if not deleted:
            return _error("You have not reviewed this product.", 404)
        return JsonResponse({"deleted": True})
    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return _error("Request body must be valid JSON.")
    if not isinstance(payload, dict):
        return _error("Request body must be a JSON object.")
    rating = payload.get("rating")
    if isinstance(rating, bool) or not isinstance(rating, int) or not 1 <= rating <= 5:
        return _error("Rating must be an integer from 1 to 5.")
    title = payload.get("title", "")
    comment = payload.get("comment", "")
    if not isinstance(title, str) or not isinstance(comment, str):
        return _error("Review title and comment must be text.")
    review, _ = Review.objects.update_or_create(
        product=product,
        user=request.user,
        defaults={
            "rating": rating,
            "title": title[:150],
            "comment": comment,
            "is_approved": False,
            "moderated_by": None,
        },
    )
    return JsonResponse(
        {"review_id": review.pk, "status": "pending_moderation"},
        status=201,
    )
