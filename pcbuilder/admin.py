from django.contrib import admin
from .models import HardwareSpecification, PCBuild, BuildComponent


# Shows a build's components as a table inside the PC build edit page.
class BuildComponentInline(admin.TabularInline):
    model = BuildComponent
    extra = 0
    autocomplete_fields = ("product",)


@admin.register(HardwareSpecification)
class HardwareSpecificationAdmin(admin.ModelAdmin):
    list_display = (
        "product",
        "cpu_socket",
        "motherboard_socket",
        "ram_generation",
        "gpu_length_mm",
        "psu_wattage",
    )

    search_fields = ("product__name",)
    autocomplete_fields = ("product",)

    # Group the spec fields by part type so they are easy to find.
    fieldsets = (
        (None, {
            "fields": ("product",),
        }),
        ("CPU", {
            "fields": (
                "cpu_socket",
                "cpu_includes_cooler",
                "cpu_integrated_graphics",
            ),
        }),
        ("Motherboard", {
            "fields": (
                "motherboard_socket",
                "motherboard_form_factor",
                "pcie_slots",
                "m2_slots",
                "sata_ports",
            ),
        }),
        ("RAM", {
            "fields": (
                "ram_generation",
                "ram_slots",
                "ram_capacity_gb",
                "ram_module_count",
            ),
        }),
        ("GPU", {
            "fields": (
                "gpu_length_mm",
                "gpu_slot_usage",
            ),
        }),
        ("Storage", {
            "fields": ("storage_interface",),
        }),
        ("Power Supply", {
            "fields": (
                "psu_wattage",
                "recommended_psu_wattage",
            ),
        }),
        ("PC Case", {
            "fields": (
                "case_max_gpu_length_mm",
                "case_supported_form_factors",
                "case_max_cpu_cooler_height_mm",
                "case_supported_fan_sizes",
                "case_fan_mounts",
            ),
        }),
        ("CPU Cooler", {
            "fields": (
                "cooler_supported_sockets",
                "cooler_height_mm",
            ),
        }),
        ("Case Fan", {
            "fields": ("fan_size_mm",),
        }),
    )


@admin.register(PCBuild)
class PCBuildAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "user",
        "budget",
        "created_at",
        "updated_at",
    )

    search_fields = ("name", "user__username")
    list_filter = ("created_at",)
    inlines = [BuildComponentInline]


@admin.register(BuildComponent)
class BuildComponentAdmin(admin.ModelAdmin):
    list_display = (
        "build",
        "product",
        "category",
        "quantity",
    )

    list_filter = ("category",)
    search_fields = ("build__name", "product__name")
    autocomplete_fields = ("product",)
