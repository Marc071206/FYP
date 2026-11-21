
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from products.models import Product


class HardwareSpecification(models.Model):

    product = models.OneToOneField(
        Product,
        on_delete=models.CASCADE,
        related_name="hardware_spec"
    )

    # CPU
    cpu_socket = models.CharField(max_length=30, blank=True)

    # Motherboard
    motherboard_socket = models.CharField(max_length=30, blank=True)

    motherboard_form_factor = models.CharField(
        max_length=30,
        blank=True
    )

    # RAM
    ram_generation = models.CharField(
        max_length=10,
        blank=True,
        choices=[
            ("DDR4", "DDR4"),
            ("DDR5", "DDR5"),
        ]
    )

    ram_slots = models.PositiveIntegerField(null=True, blank=True)
    ram_capacity_gb = models.PositiveIntegerField(null=True, blank=True)

    # GPU
    gpu_length_mm = models.PositiveIntegerField(null=True, blank=True)
    gpu_slot_usage = models.DecimalField(
        max_digits=4,
        decimal_places=1,
        null=True,
        blank=True
    )

    # PCIe
    pcie_slots = models.PositiveIntegerField(null=True, blank=True)

    # Storage
    storage_interface = models.CharField(
        max_length=30,
        blank=True,
        choices=[
            ("M.2 NVMe", "M.2 NVMe"),
            ("M.2 SATA", "M.2 SATA"),
            ("SATA", "SATA"),
        ]
    )

    m2_slots = models.PositiveIntegerField(null=True, blank=True)
    sata_ports = models.PositiveIntegerField(null=True, blank=True)

    # PC Case
    case_max_gpu_length_mm = models.PositiveIntegerField(
        null=True,
        blank=True
    )

    case_supported_form_factors = models.JSONField(
        default=list,
        blank=True
    )

    case_max_cpu_cooler_height_mm = models.PositiveIntegerField(
        null=True,
        blank=True
    )

    # CPU Cooler
    cooler_supported_sockets = models.JSONField(
        default=list,
        blank=True
    )

    cooler_height_mm = models.PositiveIntegerField(
        null=True,
        blank=True
    )

    # Case Fan
    fan_size_mm = models.PositiveIntegerField(
        null=True,
        blank=True
    )

    # Power Supply
    psu_wattage = models.PositiveIntegerField(null=True, blank=True)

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

    @property
    def total_price(self):
        return sum(
            component.product.price * component.quantity
            for component in self.components.select_related("product").all()
        )


class BuildComponent(models.Model):

    CATEGORY_CHOICES = [
        ("cpu", "CPU"),
        ("motherboard", "Motherboard"),
        ("ram", "RAM"),
        ("gpu", "GPU"),
        ("storage", "Storage"),
        ("psu", "Power Supply"),
        ("case", "PC Case"),
        ("cpu_cooler", "CPU Cooler"),
        ("case_fan", "Case Fan"),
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

    quantity = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)]
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["build", "product"],
                name="unique_product_per_build"
            )
        ]

    def __str__(self):
        return f"{self.build.name} - {self.product.name} x {self.quantity}"
