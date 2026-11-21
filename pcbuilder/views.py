
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages

from products.models import Product
from .models import PCBuild, BuildComponent


# Maps Product Category names to BuildComponent category values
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


# These categories only allow one product in each PC build
SINGLE_COMPONENT_CATEGORIES = [
    "cpu",
    "motherboard",
    "psu",
    "case",
]


@login_required
def my_builds_view(request):

    if request.method == "POST":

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

    # Handle POST actions
    if request.method == "POST":

        action = request.POST.get("action", "")

        # ----------------------------------
        # ADD COMPONENT
        # ----------------------------------

        if action == "add":

            category = request.POST.get("category", "")
            product_id = request.POST.get("product_id", "")
            quantity_input = request.POST.get("quantity", "1")

            if category not in CATEGORY_MAPPING:

                messages.error(
                    request,
                    "Invalid component category."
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

                    messages.error(
                        request,
                        "This component category only allows quantity 1."
                    )

                else:

                    product = Product.objects.filter(
                        id=product_id,
                        is_active=True,
                        stock_quantity__gt=0,
                        category__name=CATEGORY_MAPPING[category]
                    ).first()

                    if not product:

                        messages.error(
                            request,
                            "Product not found or currently unavailable."
                        )

                    else:

                        existing_component = BuildComponent.objects.filter(
                            build=build,
                            product=product
                        ).first()

                        if category in SINGLE_COMPONENT_CATEGORIES:

                            another_component_exists = (
                                BuildComponent.objects.filter(
                                    build=build,
                                    category=category
                                ).exclude(
                                    product=product
                                ).exists()
                            )

                            if another_component_exists:

                                messages.error(
                                    request,
                                    "You can only select one product "
                                    "for this category."
                                )

                                return redirect(
                                    "pcbuilder:build_detail",
                                    build_id=build.id
                                )

                        if quantity > product.stock_quantity:

                            messages.error(
                                request,
                                f"Only {product.stock_quantity} "
                                "unit(s) are currently available."
                            )

                        else:

                            if existing_component:

                                existing_component.category = category
                                existing_component.quantity = quantity
                                existing_component.save()

                                messages.success(
                                    request,
                                    f"{product.name} quantity has been updated."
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
                                    f"{product.name} has been added "
                                    "to your PC build."
                                )

                            return redirect(
                                "pcbuilder:build_detail",
                                build_id=build.id
                            )

        # ----------------------------------
        # UPDATE COMPONENT QUANTITY
        # ----------------------------------

        elif action == "update":

            component_id = request.POST.get("component_id", "")
            quantity_input = request.POST.get("quantity", "")

            component = get_object_or_404(
                BuildComponent,
                id=component_id,
                build=build
            )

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
                component.category in SINGLE_COMPONENT_CATEGORIES
                and quantity != 1
            ):

                messages.error(
                    request,
                    "This component category only allows quantity 1."
                )

            elif quantity > component.product.stock_quantity:

                messages.error(
                    request,
                    f"Only {component.product.stock_quantity} "
                    "unit(s) are currently available."
                )

            else:

                component.quantity = quantity
                component.save()

                messages.success(
                    request,
                    f"{component.product.name} quantity updated successfully."
                )

            return redirect(
                "pcbuilder:build_detail",
                build_id=build.id
            )

        # ----------------------------------
        # REMOVE COMPONENT
        # ----------------------------------

        elif action == "remove":

            component_id = request.POST.get("component_id", "")

            component = get_object_or_404(
                BuildComponent,
                id=component_id,
                build=build
            )

            product_name = component.product.name

            component.delete()

            messages.success(
                request,
                f"{product_name} has been removed from your PC build."
            )

            return redirect(
                "pcbuilder:build_detail",
                build_id=build.id
            )

        else:

            messages.error(
                request,
                "Invalid request."
            )

            return redirect(
                "pcbuilder:build_detail",
                build_id=build.id
            )

    # Get selected components
    components = build.components.select_related(
        "product",
        "product__category"
    ).all()

    # Get available products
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

    return render(
        request,
        "pcbuilder/build_detail.html",
        {
            "build": build,
            "components": components,
            "available_products": available_products,
            "category_mapping": CATEGORY_MAPPING,
        }
    )
