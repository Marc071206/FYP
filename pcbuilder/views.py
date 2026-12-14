from decimal import Decimal, InvalidOperation

from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.http import JsonResponse
from django.template.loader import render_to_string
from django.urls import reverse
from django.views.decorators.http import require_POST

from products.models import Product
from orders.models import CartItem
from .models import PCBuild, BuildComponent
from .compatibility import check_build_compatibility


# ==========================================
# CATEGORY SETUP
# ==========================================

# Builder category key -> the shop category it uses (same names as the shop).
CATEGORY_MAPPING = {
    "cpu": "Processors",
    "motherboard": "Motherboard",
    "ram": "Memory",
    "gpu": "Graphics Cards",
    "storage": "Storage",
    "psu": "Power Supply",
    "case": "PC Case",
    "cpu_cooler": "CPU Cooler",
    "case_fan": "Case Fan",
    "peripherals": "Peripherals",
}


# Older category names that hold the same kind of part.
CATEGORY_ALIASES = {
    "cpu": ["CPU"],
    "gpu": ["GPU"],
    "ram": ["RAM"],
    "peripherals": ["Monitor", "Keyboard", "Mouse"],
}


def get_category_names(category):
    """Return every shop category name that belongs to a builder category."""
    return [CATEGORY_MAPPING[category], *CATEGORY_ALIASES.get(category, [])]


def get_builder_category_lookup():
    """Map lower-case shop category names to builder category keys."""
    return {
        name.lower(): key
        for key in CATEGORY_MAPPING
        for name in get_category_names(key)
    }


# A build can only have ONE of these parts (quantity must be 1).
SINGLE_COMPONENT_CATEGORIES = [
    "cpu",
    "motherboard",
    "psu",
    "case",
]


# ==========================================
# HELPERS
# ==========================================

def get_valid_id(value):
    """Return value as a positive int, or None if it is not a valid ID."""
    try:
        value = int(value)
        return value if value > 0 else None
    except (TypeError, ValueError):
        return None


def get_valid_budget(value):
    """
    Return the budget as a Decimal, or None when it is invalid.

    Valid: a number >= 0, at most 2 decimal places, at most 99,999,999.99.
    """
    try:
        budget = Decimal(str(value).strip())

        if not budget.is_finite() or budget < 0:
            return None

        if budget.as_tuple().exponent < -2:
            return None

        if budget > Decimal("99999999.99"):
            return None

        return budget

    except (InvalidOperation, TypeError, ValueError):
        return None


def is_ajax_request(request):
    """True when the page's JavaScript sent the request (expects JSON back)."""
    return request.headers.get("X-Requested-With") == "XMLHttpRequest"


def ajax_error(message, status=400):
    """JSON error reply; the page shows `message` in a red toast."""
    return JsonResponse(
        {
            "success": False,
            "message": message,
        },
        status=status
    )


def get_budget_data(build):
    """
    Budget numbers sent back to the page after every AJAX change.

    The JavaScript uses them to update the Budget Management card,
    Build Summary and the "Add Build to Cart" button (component_count).
    """
    build.clear_price_cache()

    remaining = format(build.remaining_budget, ".2f")

    return {
        "budget": format(build.budget, ".2f"),
        "total_price": format(build.total_price, ".2f"),
        "remaining_budget": remaining,
        "budget_remaining": remaining,
        "is_over_budget": build.is_over_budget,
        "budget_exceeded": format(build.budget_exceeded, ".2f"),
        "budget_usage_percentage": format(
            build.budget_usage_percentage, ".1f"
        ),
        "component_count": build.components.count(),
    }


def get_compatibility_data(build):
    """
    Recalculate the latest hardware compatibility report.
    """

    return check_build_compatibility(build)


WHOLE_NUMBER_MESSAGE = "Please enter a whole number for the quantity."


def parse_quantity(value):
    """Return the quantity as an int, or None when it is not a whole number."""
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def validate_component_stock(product, quantity):
    """
    Check whether the requested component quantity
    is within the available stock.

    This function does NOT deduct stock.
    """

    if quantity < 1:
        return False, "Quantity must be at least 1."

    if product.stock_quantity <= 0:
        return False, f"{product.name} is currently out of stock."

    if quantity > product.stock_quantity:
        return False, (
            f"Only {product.stock_quantity} unit(s) of "
            f"{product.name} are currently available. "
            f"You requested {quantity}."
        )

    return True, None


# ==========================================
# MY BUILDS PAGE
# ==========================================

@login_required
def my_builds_view(request):
    """
    List the user's PC builds, and create / edit / delete them.

    Every form on my_builds.html posts here with a hidden "action" field:
        create   new build with a name and budget
        edit     rename a build or change its budget
        delete   delete a build (and its components)
    A user can only see and change their own builds (user=request.user).
    """

    if request.method == "POST":

        action = request.POST.get("action", "create")

        # ----------------------------------
        # CREATE BUILD
        # ----------------------------------

        if action == "create":

            build_name = request.POST.get("name", "").strip()
            budget_input = request.POST.get("budget", "3000.00")
            budget = get_valid_budget(budget_input)

            if not build_name:

                messages.error(
                    request,
                    "Please enter a PC build name."
                )

            elif len(build_name) > 150:

                messages.error(
                    request,
                    "Build name cannot exceed 150 characters."
                )

            elif budget is None:

                messages.error(
                    request,
                    "Please enter a valid budget with up to 2 decimal places."
                )

            else:

                build = PCBuild.objects.create(
                    user=request.user,
                    name=build_name,
                    budget=budget
                )

                messages.success(
                    request,
                    f'"{build.name}" has been created successfully!'
                )

                return redirect("pcbuilder:my_builds")

        # ----------------------------------
        # EDIT BUILD
        # ----------------------------------

        elif action == "edit":

            build_id = get_valid_id(
                request.POST.get("build_id")
            )

            build_name = request.POST.get("name", "").strip()

            budget = get_valid_budget(
                request.POST.get("budget", "")
            )

            if not build_id:

                messages.error(
                    request,
                    "Invalid PC build ID."
                )

            else:

                build = get_object_or_404(
                    PCBuild,
                    id=build_id,
                    user=request.user
                )

                if not build_name:

                    messages.error(
                        request,
                        "Please enter a PC build name."
                    )

                elif len(build_name) > 150:

                    messages.error(
                        request,
                        "Build name cannot exceed 150 characters."
                    )

                elif budget is None:

                    messages.error(
                        request,
                        "Please enter a valid budget with up to 2 decimal places."
                    )

                else:

                    build.name = build_name
                    build.budget = budget

                    build.save(
                        update_fields=[
                            "name",
                            "budget",
                            "updated_at"
                        ]
                    )

                    messages.success(
                        request,
                        f'PC build "{build.name}" updated successfully.'
                    )

                    return redirect("pcbuilder:my_builds")

        # ----------------------------------
        # DELETE BUILD
        # ----------------------------------

        elif action == "delete":

            build_id = get_valid_id(
                request.POST.get("build_id")
            )

            if not build_id:

                messages.error(
                    request,
                    "Invalid PC build ID."
                )

            else:

                build = PCBuild.objects.filter(
                    id=build_id,
                    user=request.user
                ).first()

                if build is None:
                    messages.info(request, "This PC build was already deleted.")
                    return redirect("pcbuilder:my_builds")

                build_name = build.name
                build.delete()

                messages.success(
                    request,
                    f'"{build_name}" has been deleted successfully.'
                )

                return redirect("pcbuilder:my_builds")

        else:

            messages.error(
                request,
                "Invalid request."
            )

    builds = PCBuild.objects.filter(
        user=request.user
    ).prefetch_related(
        "components__product"
    ).annotate(
        component_count=Count("components")
    ).order_by("-updated_at")

    return render(
        request,
        "pcbuilder/my_builds.html",
        {
            "builds": builds,
        }
    )


# ==========================================
# BUILD DETAIL PAGE
# ==========================================

@login_required
def build_detail_view(request, build_id):
    """
    Show one build, and handle every change made on that page.

    POST "action" values:
        update_budget   save a new budget
        add             add a product as a component
        update          change a component's quantity
        remove          remove a component
    Each action answers with JSON for AJAX requests, or redirects back to
    this page with a message for normal form posts.

    GET: render the page with the components, the products that can be
    added, and the compatibility report.
    """

    build = get_object_or_404(
        PCBuild,
        id=build_id,
        user=request.user
    )

    if request.method == "POST":

        action = request.POST.get("action", "")
        ajax = is_ajax_request(request)

        # ----------------------------------
        # UPDATE BUDGET
        # ----------------------------------

        if action == "update_budget":

            budget = get_valid_budget(
                request.POST.get("budget", "")
            )

            if budget is None:

                error_message = (
                    "Please enter a valid budget with "
                    "up to 2 decimal places."
                )

                if ajax:
                    return ajax_error(error_message)

                messages.error(request, error_message)

            else:

                build.budget = budget

                build.save(
                    update_fields=["budget", "updated_at"]
                )

                if ajax:

                    return JsonResponse({
                        "success": True,
                        "message": "Budget updated successfully.",
                        **get_budget_data(build),
                    })

                messages.success(
                    request,
                    "PC build budget updated successfully."
                )

            return redirect(
                "pcbuilder:build_detail",
                build_id=build.id
            )

        # ----------------------------------
        # ADD COMPONENT
        # ----------------------------------

        # Checks, in order: valid category, product chosen, whole-number
        # quantity >= 1, single-part categories only allow quantity 1,
        # product is active and in that category, enough stock, not already
        # in the build, and no second CPU / motherboard / PSU / case.
        elif action == "add":

            category = request.POST.get(
                "category", ""
            ).strip()

            product_id = get_valid_id(
                request.POST.get("product")
            )

            quantity_input = request.POST.get(
                "quantity", "1"
            )

            error_message = None
            error_level = messages.ERROR
            component = None
            product = None
            quantity = parse_quantity(quantity_input)

            if category not in CATEGORY_MAPPING:

                error_message = (
                    "Invalid component category. "
                    "Please select a valid category."
                )

            elif not product_id:

                error_message = (
                    "Please select a product before adding a component."
                )

            elif quantity is None:

                error_message = WHOLE_NUMBER_MESSAGE

            elif quantity < 1:

                error_message = "Quantity must be at least 1."

            elif (
                category in SINGLE_COMPONENT_CATEGORIES
                and quantity != 1
            ):

                category_name = dict(
                    BuildComponent.CATEGORY_CHOICES
                ).get(category, category)

                error_message = (
                    f"Only 1 item is allowed for {category_name}. "
                    f"You entered {quantity}. Please change it to 1."
                )

            else:

                product = Product.objects.filter(
                    id=product_id,
                    is_active=True,
                    category__name__in=get_category_names(category)
                ).select_related(
                    "category"
                ).first()

                if not product:

                    error_message = (
                        "The selected product does not belong to "
                        "this category or is unavailable."
                    )

                else:

                    stock_valid, stock_error = validate_component_stock(
                        product,
                        quantity
                    )

                    if not stock_valid:

                        error_message = stock_error

                    else:

                        try:

                            # Lock so two quick clicks cannot add the
                            # same part (or two CPUs) at the same time.
                            with transaction.atomic():

                                if BuildComponent.objects.filter(
                                    build=build,
                                    product=product
                                ).exists():
                                    raise ValueError("duplicate")

                                if category in SINGLE_COMPONENT_CATEGORIES:

                                    another_component_exists = (
                                        BuildComponent.objects.select_for_update()
                                        .filter(
                                            build=build,
                                            category=category
                                        )
                                        .exists()
                                    )

                                    if another_component_exists:
                                        raise ValueError("single")

                                component = BuildComponent.objects.create(
                                    build=build,
                                    product=product,
                                    category=category,
                                    quantity=quantity
                                )

                                build.save(update_fields=["updated_at"])

                        except ValueError as exc:

                            if str(exc) == "duplicate":

                                error_level = messages.WARNING
                                error_message = (
                                    f"{product.name} has already been "
                                    f"added to your PC build."
                                )

                            else:

                                category_name = dict(
                                    BuildComponent.CATEGORY_CHOICES
                                ).get(category, category)

                                error_message = (
                                    f"You already have a {category_name} "
                                    f"in this build. Remove it before "
                                    f"adding another one."
                                )

                        except IntegrityError:

                            error_level = messages.WARNING
                            error_message = (
                                f"{product.name} has already been added "
                                f"to your PC build."
                            )

            if error_message:

                if ajax:
                    return ajax_error(error_message)

                messages.add_message(request, error_level, error_message)

                return redirect(
                    "pcbuilder:build_detail",
                    build_id=build.id
                )

            success_message = (
                f"{product.name} x {quantity} "
                "has been added to your PC build."
            )

            # AJAX: send back the new component row (rendered from
            # _component_item.html) so the page can insert it.
            if ajax:

                component_html = render_to_string(
                    "pcbuilder/_component_item.html",
                    {"component": component},
                    request=request,
                )

                return JsonResponse({
                    "success": True,
                    "message": success_message,
                    "component_html": component_html,
                    **get_budget_data(build),
                    "compatibility_report": get_compatibility_data(build),
                })

            messages.success(request, success_message)

            return redirect(
                f"{reverse('pcbuilder:build_detail', kwargs={'build_id': build.id})}?added=1"
            )

        # ----------------------------------
        # UPDATE QUANTITY (AJAX)
        # ----------------------------------

        elif action == "update":

            component_id = get_valid_id(
                request.POST.get("component_id")
            )

            quantity_input = request.POST.get(
                "quantity", ""
            )

            if not component_id:

                error_message = "Invalid component ID."

                if ajax:
                    return ajax_error(error_message)

                messages.error(request, error_message)

            else:

                component = BuildComponent.objects.filter(
                    id=component_id,
                    build=build
                ).select_related(
                    "product"
                ).first()

                if not component:

                    error_message = "Component not found."

                    if ajax:
                        return ajax_error(error_message, 404)

                    messages.error(request, error_message)

                else:

                    quantity = parse_quantity(quantity_input)

                    error_message = None

                    if quantity is None:

                        error_message = WHOLE_NUMBER_MESSAGE

                    elif not component.product.is_active:

                        error_message = (
                            f"{component.product.name} is no longer "
                            f"available and cannot be updated."
                        )

                    elif (
                        component.category in SINGLE_COMPONENT_CATEGORIES
                        and quantity != 1
                    ):

                        category_name = component.get_category_display()

                        error_message = (
                            f"Only 1 item is allowed for {category_name}. "
                            f"You entered {quantity}. Please change it to 1."
                        )

                    else:

                        stock_valid, stock_error = (
                            validate_component_stock(
                                component.product,
                                quantity
                            )
                        )

                        if not stock_valid:
                            error_message = stock_error

                    if error_message:

                        if ajax:
                            return ajax_error(error_message)

                        messages.error(request, error_message)

                    else:

                        component.quantity = quantity

                        component.save(
                            update_fields=["quantity"]
                        )

                        build.save(update_fields=["updated_at"])

                        if ajax:

                            return JsonResponse({
                                "success": True,
                                "message": (
                                    f"{component.product.name} quantity "
                                    f"updated to {quantity}."
                                ),
                                "component_id": component.id,
                                "quantity": component.quantity,
                                "subtotal": format(
                                    component.subtotal, ".2f"
                                ),
                                "compatibility_report": (
                                    get_compatibility_data(build)
                                ),
                                **get_budget_data(build),
                            })

                        messages.success(
                            request,
                            f"{component.product.name} quantity updated "
                            f"to {quantity}."
                        )

            if ajax:
                return ajax_error("Unable to update component.")

            return redirect(
                "pcbuilder:build_detail",
                build_id=build.id
            )

        # ----------------------------------
        # REMOVE COMPONENT (AJAX)
        # ----------------------------------

        elif action == "remove":

            component_id = get_valid_id(
                request.POST.get("component_id")
            )

            if not component_id:

                error_message = "Invalid component ID."

                if ajax:
                    return ajax_error(error_message)

                messages.error(request, error_message)

            else:

                component = BuildComponent.objects.filter(
                    id=component_id,
                    build=build
                ).select_related(
                    "product"
                ).first()

                if not component:

                    error_message = "Component not found."

                    if ajax:
                        return ajax_error(error_message, 404)

                    messages.error(request, error_message)

                else:

                    product_name = component.product.name

                    component.delete()

                    build.save(update_fields=["updated_at"])

                    if ajax:

                        return JsonResponse({
                            "success": True,
                            "message": (
                                f"{product_name} has been removed "
                                f"from your PC build."
                            ),
                            "component_id": component_id,
                            "compatibility_report": (
                                get_compatibility_data(build)
                            ),
                            **get_budget_data(build),
                        })

                    messages.success(
                        request,
                        f"{product_name} has been removed "
                        f"from your PC build."
                    )

            if ajax:
                return ajax_error("Unable to remove component.")

            return redirect(
                "pcbuilder:build_detail",
                build_id=build.id
            )

        else:

            if ajax:
                return ajax_error("Invalid request.")

            messages.error(
                request,
                "Invalid request."
            )

    # ----------------------------------
    # PAGE DATA
    # ----------------------------------

    components = build.components.select_related(
        "product",
        "product__category"
    ).all()

    builder_category_names = [
        name
        for key in CATEGORY_MAPPING
        for name in get_category_names(key)
    ]

    available_products = Product.objects.filter(
        is_active=True,
        stock_quantity__gt=0,
        category__name__in=builder_category_names
    ).select_related(
        "category",
        "brand"
    ).order_by(
        "category__name",
        "name"
    )

    compatibility_report = get_compatibility_data(build)

    return render(
        request,
        "pcbuilder/build_detail.html",
        {
            "build": build,
            "components": components,
            "available_products": available_products,
            "category_mapping": CATEGORY_MAPPING,
            "category_options": BuildComponent.CATEGORY_CHOICES,
            "builder_category_lookup": get_builder_category_lookup(),
            "compatibility_report": compatibility_report,
        }
    )


# ==========================================
# ADD BUILD TO CART
# ==========================================

@login_required
@require_POST
@transaction.atomic
def add_build_to_cart_view(request, build_id):
    """
    Add the selected build components as one build purchase to the cart.

    Needs at least one component. Every product must still be active and
    have enough stock (counting what is already in the cart). If any check
    fails, nothing is added. Compatibility is NOT required here.
    """
    build = get_object_or_404(PCBuild, pk=build_id, user=request.user)
    components = list(
        build.components.select_related("product").order_by("product_id")
    )

    if not components:
        messages.error(request, "Add at least one component before ordering this build.")
        return redirect("pcbuilder:build_detail", build_id=build.id)

    quantities = {}
    for component in components:
        quantities[component.product_id] = (
            quantities.get(component.product_id, 0) + component.quantity
        )

    for product_id, quantity in quantities.items():
        product = Product.objects.select_for_update().filter(
            pk=product_id,
            is_active=True,
        ).first()
        if product is None:
            messages.error(
                request,
                "A component in this build is no longer available. Remove it before ordering.",
            )
            return redirect("pcbuilder:build_detail", build_id=build.id)
        existing = CartItem.objects.select_for_update().filter(
            user=request.user,
            product=product,
        ).first()
        existing_quantity = existing.quantity if existing else 0

        if existing_quantity + quantity > product.stock_quantity:
            messages.error(
                request,
                f"Only {product.stock_quantity} of {product.name} are available.",
            )
            return redirect("pcbuilder:build_detail", build_id=build.id)

        if existing:
            existing.quantity = existing_quantity + quantity
            existing.save(update_fields=["quantity", "updated_at"])
        else:
            CartItem.objects.create(
                user=request.user,
                product=product,
                quantity=quantity,
            )

    messages.success(
        request,
        f"{build.name} was added to your cart as a build package.",
    )
    return redirect("orders:cart-page")
