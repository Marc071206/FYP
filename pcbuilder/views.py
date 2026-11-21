
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.http import JsonResponse
from django.urls import reverse

from products.models import Product
from .models import PCBuild, BuildComponent
from .compatibility import check_build_compatibility


CATEGORY_MAPPING = {
    "cpu": "CPU",
    "motherboard": "Motherboard",
    "ram": "RAM",
    "gpu": "GPU",
    "storage": "Storage",
    "psu": "Power Supply",
    "case": "PC Case",
    "cpu_cooler": "CPU Cooler",
    "case_fan": "Case Fan",
}


SINGLE_COMPONENT_CATEGORIES = [
    "cpu",
    "motherboard",
    "psu",
    "case",
]


def get_valid_id(value):
    try:
        value = int(value)
        return value if value > 0 else None
    except (TypeError, ValueError):
        return None


def is_ajax_request(request):
    return request.headers.get("X-Requested-With") == "XMLHttpRequest"


def ajax_error(message, status=400):
    return JsonResponse(
        {
            "success": False,
            "message": message,
        },
        status=status
    )


@login_required
def my_builds_view(request):

    if request.method == "POST":

        action = request.POST.get("action", "create")

        # CREATE
        if action == "create":

            build_name = request.POST.get("name", "").strip()

            if not build_name:
                messages.error(request, "Please enter a PC build name.")

            elif len(build_name) > 150:
                messages.error(
                    request,
                    "Build name cannot exceed 150 characters."
                )

            else:
                build = PCBuild.objects.create(
                    user=request.user,
                    name=build_name
                )

                messages.success(
                    request,
                    f'"{build.name}" has been created successfully!'
                )

                return redirect("pcbuilder:my_builds")

        # EDIT
        elif action == "edit":

            build_id = get_valid_id(request.POST.get("build_id"))
            build_name = request.POST.get("name", "").strip()

            if not build_id:
                messages.error(request, "Invalid PC build ID.")

            else:
                build = get_object_or_404(
                    PCBuild,
                    id=build_id,
                    user=request.user
                )

                if not build_name:
                    messages.error(request, "Please enter a PC build name.")

                elif len(build_name) > 150:
                    messages.error(
                        request,
                        "Build name cannot exceed 150 characters."
                    )

                else:
                    build.name = build_name
                    build.save(update_fields=["name", "updated_at"])

                    messages.success(
                        request,
                        f'PC build name updated to "{build.name}".'
                    )

                    return redirect("pcbuilder:my_builds")

        # DELETE
        elif action == "delete":

            build_id = get_valid_id(request.POST.get("build_id"))

            if not build_id:
                messages.error(request, "Invalid PC build ID.")

            else:
                build = get_object_or_404(
                    PCBuild,
                    id=build_id,
                    user=request.user
                )

                build_name = build.name
                build.delete()

                messages.success(
                    request,
                    f'"{build_name}" has been deleted successfully.'
                )

                return redirect("pcbuilder:my_builds")

        else:
            messages.error(request, "Invalid request.")

    builds = PCBuild.objects.filter(
        user=request.user
    ).prefetch_related(
        "components__product"
    ).order_by("-updated_at")

    return render(
        request,
        "pcbuilder/my_builds.html",
        {
            "builds": builds,
        }
    )


@login_required
def build_detail_view(request, build_id):

    build = get_object_or_404(
        PCBuild,
        id=build_id,
        user=request.user
    )

    if request.method == "POST":

        action = request.POST.get("action", "")

        ajax = is_ajax_request(request)

        # ----------------------------------
        # ADD COMPONENT
        # ----------------------------------

        if action == "add":

            category = request.POST.get("category", "").strip()

            product_id = get_valid_id(request.POST.get("product"))

            quantity_input = request.POST.get("quantity", "1")

            if category not in CATEGORY_MAPPING:

                messages.error(
                    request,
                    "Invalid component category. Please select a valid category."
                )

            elif not product_id:

                messages.error(
                    request,
                    "Please select a product before adding a component."
                )

            else:

                try:
                    quantity = int(quantity_input)
                except (TypeError, ValueError):
                    quantity = 0

                if quantity < 1:

                    messages.error(
                        request,
                        "Quantity must be at least 1."
                    )

                elif (
                    category in SINGLE_COMPONENT_CATEGORIES
                    and quantity != 1
                ):

                    category_name = dict(
                        BuildComponent.CATEGORY_CHOICES
                    ).get(category, category)

                    messages.error(
                        request,
                        f"{category_name} only allows quantity 1. "
                        f"You entered {quantity}. Please change it to 1."
                    )

                else:

                    product = Product.objects.filter(
                        id=product_id,
                        is_active=True,
                        stock_quantity__gt=0,
                        category__name__iexact=CATEGORY_MAPPING[category]
                    ).select_related("category").first()

                    if not product:

                        messages.error(
                            request,
                            "The selected product does not belong to "
                            "this category, is unavailable, or is out of stock."
                        )

                    else:

                        existing_component = BuildComponent.objects.filter(
                            build=build,
                            product=product
                        ).first()

                        if existing_component:

                            messages.warning(
                                request,
                                f"{product.name} has already been added "
                                f"to your PC build."
                            )

                        else:

                            if category in SINGLE_COMPONENT_CATEGORIES:

                                another_component_exists = (
                                    BuildComponent.objects.filter(
                                        build=build,
                                        category=category
                                    ).exists()
                                )

                                if another_component_exists:

                                    category_name = dict(
                                        BuildComponent.CATEGORY_CHOICES
                                    ).get(category, category)

                                    messages.error(
                                        request,
                                        f"You already have a {category_name} "
                                        f"in this build. Remove it before "
                                        f"adding another one."
                                    )

                                elif quantity > product.stock_quantity:

                                    messages.error(
                                        request,
                                        f"Only {product.stock_quantity} unit(s) "
                                        f"of {product.name} are currently "
                                        f"available. You requested {quantity}."
                                    )

                                else:

                                    BuildComponent.objects.create(
                                        build=build,
                                        product=product,
                                        category=category,
                                        quantity=quantity
                                    )

                                    messages.success(
                                        request,
                                        f"{product.name} x {quantity} "
                                        f"has been added to your PC build."
                                    )

                                    return redirect(
                                        f"{reverse('pcbuilder:build_detail', kwargs={'build_id': build.id})}?added=1"
                                    )

                            elif quantity > product.stock_quantity:

                                messages.error(
                                    request,
                                    f"Only {product.stock_quantity} unit(s) "
                                    f"of {product.name} are currently "
                                    f"available. You requested {quantity}."
                                )

                            else:

                                BuildComponent.objects.create(
                                    build=build,
                                    product=product,
                                    category=category,
                                    quantity=quantity
                                )

                                messages.success(
                                    request,
                                    f"{product.name} x {quantity} "
                                    f"has been added to your PC build."
                                )

                                return redirect(
                                    f"{reverse('pcbuilder:build_detail', kwargs={'build_id': build.id})}?added=1"
                                )

            return redirect(
                "pcbuilder:build_detail",
                build_id=build.id
            )

        # ----------------------------------
        # UPDATE QUANTITY (AJAX SUPPORTED)
        # ----------------------------------

        elif action == "update":

            component_id = get_valid_id(
                request.POST.get("component_id")
            )

            quantity_input = request.POST.get("quantity", "")

            if not component_id:

                error_message = "Invalid component ID."

                if ajax:
                    return ajax_error(error_message)

                messages.error(request, error_message)

            else:

                component = BuildComponent.objects.filter(
                    id=component_id,
                    build=build
                ).select_related("product").first()

                if not component:

                    error_message = "Component not found."

                    if ajax:
                        return ajax_error(error_message, 404)

                    messages.error(request, error_message)

                else:

                    try:
                        quantity = int(quantity_input)
                    except (TypeError, ValueError):
                        quantity = 0

                    error_message = None

                    if quantity < 1:

                        error_message = "Quantity must be at least 1."

                    elif (
                        component.category in SINGLE_COMPONENT_CATEGORIES
                        and quantity != 1
                    ):

                        category_name = component.get_category_display()

                        error_message = (
                            f"{category_name} only allows quantity 1. "
                            f"You entered {quantity}. Please change it to 1."
                        )

                    elif quantity > component.product.stock_quantity:

                        error_message = (
                            f"Only {component.product.stock_quantity} unit(s) "
                            f"of {component.product.name} are available."
                        )

                    if error_message:

                        if ajax:
                            return ajax_error(error_message)

                        messages.error(request, error_message)

                    else:

                        component.quantity = quantity
                        component.save(update_fields=["quantity"])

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
                                "total_price": format(
                                    build.total_price, ".2f"
                                ),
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
        # REMOVE COMPONENT (AJAX SUPPORTED)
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
                ).select_related("product").first()

                if not component:

                    error_message = "Component not found."

                    if ajax:
                        return ajax_error(error_message, 404)

                    messages.error(request, error_message)

                else:

                    product_name = component.product.name

                    component.delete()

                    if ajax:

                        return JsonResponse({
                            "success": True,
                            "message": (
                                f"{product_name} has been removed "
                                f"from your PC build."
                            ),
                            "component_id": component_id,
                            "total_price": format(
                                build.total_price, ".2f"
                            ),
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

            messages.error(request, "Invalid request.")

    # ----------------------------------
    # PAGE DATA
    # ----------------------------------

    components = build.components.select_related(
        "product",
        "product__category"
    ).all()

    available_products = Product.objects.filter(
        is_active=True,
        stock_quantity__gt=0
    ).select_related(
        "category",
        "brand"
    ).order_by(
        "category__name",
        "name"
    )

    compatibility_report = check_build_compatibility(build)

    return render(
        request,
        "pcbuilder/build_detail.html",
        {
            "build": build,
            "components": components,
            "available_products": available_products,
            "category_mapping": CATEGORY_MAPPING,
            "compatibility_report": compatibility_report,
        }
    )
