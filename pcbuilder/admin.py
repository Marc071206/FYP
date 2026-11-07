
from django.contrib import admin
from .models import HardwareSpecification, PCBuild, BuildComponent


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


@admin.register(PCBuild)
class PCBuildAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "user",
        "created_at",
        "updated_at",
    )

    search_fields = ("name", "user__username")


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
