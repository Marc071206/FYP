
from django.conf import settings
from django.db import models
from products.models import Product


class HardwareSpecification(models.Model):

    product = models.OneToOneField(
        Product,
        on_delete=models.CASCADE,
        related_name="hardware_spec"
    )

    # CPU and Motherboard
    cpu_socket = models.CharField(max_length=30, blank=True)

    motherboard_socket = models.CharField(
        max_length=30,
        blank=True
    )

    # RAM compatibility
    ram_generation = models.CharField(
        max_length=10,
        blank=True,
        choices=[
            ("DDR4", "DDR4"),
            ("DDR5", "DDR5"),
        ]
    )

    # GPU and Case compatibility
    gpu_length_mm = models.PositiveIntegerField(
        null=True,
        blank=True
    )

    case_max_gpu_length_mm = models.PositiveIntegerField(
        null=True,
        blank=True
    )

    # Motherboard and Case compatibility
    motherboard_form_factor = models.CharField(
        max_length=30,
        blank=True
    )

    case_supported_form_factors = models.JSONField(
        default=list,
        blank=True
    )

    # Power Supply
    psu_wattage = models.PositiveIntegerField(
        null=True,
        blank=True
    )

    recommended_psu_wattage = models.PositiveIntegerField(
        null=True,
        blank=True
    )

    def __str__(self):
        return f"Specifications: {self.product.name}"


class PCBuild(models.Model):

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="pc_builds"
    )

    name = models.CharField(max_length=150)

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.name} - {self.user.username}"


class BuildComponent(models.Model):

    CATEGORY_CHOICES = [
        ("cpu", "CPU"),
        ("motherboard", "Motherboard"),
        ("ram", "RAM"),
        ("gpu", "GPU"),
        ("storage", "Storage"),
        ("psu", "Power Supply"),
        ("case", "PC Case"),
    ]

    build = models.ForeignKey(
        PCBuild,
        on_delete=models.CASCADE,
        related_name="components"
    )

    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT
    )

    category = models.CharField(
        max_length=20,
        choices=CATEGORY_CHOICES
    )

    quantity = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["build", "category"],
                name="unique_component_category_per_build"
            )
        ]

    def __str__(self):
        return f"{self.build.name} - {self.product.name}"
