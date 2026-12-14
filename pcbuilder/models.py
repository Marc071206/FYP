from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from products.models import Product


# ==========================================
# Hardware Specification (per product)
# ==========================================

class HardwareSpecification(models.Model):
    """
    Specs the compatibility checker compares between parts.

    One row per product. Only the fields for that product's type are filled
    in (a CPU fills the CPU fields, a case fills the PC Case fields, ...).
    Edited in the admin under "Hardware specifications".
    """

    product = models.OneToOneField(
        Product,
        on_delete=models.CASCADE,
        related_name="hardware_spec"
    )

    # CPU
    cpu_socket = models.CharField(max_length=30, blank=True)

    # Leave empty when unknown; compatibility checks only warn on False.
    cpu_includes_cooler = models.BooleanField(
        null=True,
        blank=True,
        help_text="Does the CPU ship with a stock cooler?",
    )
    cpu_integrated_graphics = models.BooleanField(
        null=True,
        blank=True,
        help_text="Can the CPU output video without a graphics card?",
    )

    # Motherboard
    motherboard_socket = models.CharField(max_length=30, blank=True)
    motherboard_form_factor = models.CharField(max_length=30, blank=True)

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

    # Number of memory sticks in one RAM product (for example 2 for a 2 x 16GB kit).
    ram_module_count = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
    )

    # GPU
    gpu_length_mm = models.PositiveIntegerField(null=True, blank=True)

    # Physical thickness of the graphics card (for example, 2.5 slots).
    # This is separate from the motherboard's count of available PCIe slots.
    gpu_slot_usage = models.DecimalField(
        max_digits=4,
        decimal_places=1,
        null=True,
        blank=True
    )

    # Number of PCIe slots available for graphics cards.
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
    # case_supported_form_factors: e.g. ["ATX", "Micro-ATX"]
    # case_supported_fan_sizes:    e.g. [120, 140]
    # case_fan_mounts:             fan size -> how many fit, e.g. {"120": 6}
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

    case_supported_fan_sizes = models.JSONField(
        default=list,
        blank=True
    )

    case_fan_mounts = models.JSONField(
        default=dict,
        blank=True
    )

    # CPU Cooler
    # cooler_supported_sockets: e.g. ["AM5", "LGA1700"]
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
    # psu_wattage:             the PSU's output (filled in on PSU products)
    # recommended_psu_wattage: the PSU a part needs, e.g. 650 for a GPU
    psu_wattage = models.PositiveIntegerField(null=True, blank=True)

    recommended_psu_wattage = models.PositiveIntegerField(
        null=True,
        blank=True
    )

    def save(self, *args, **kwargs):
        """
        Prevent JSON fields from being saved as NULL.
        """

        changed_fields = []

        if self.case_supported_fan_sizes is None:
            self.case_supported_fan_sizes = []
            changed_fields.append("case_supported_fan_sizes")

        if self.case_fan_mounts is None:
            self.case_fan_mounts = {}
            changed_fields.append("case_fan_mounts")

        if self.case_supported_form_factors is None:
            self.case_supported_form_factors = []
            changed_fields.append("case_supported_form_factors")

        if self.cooler_supported_sockets is None:
            self.cooler_supported_sockets = []
            changed_fields.append("cooler_supported_sockets")

        if kwargs.get("update_fields") is not None:
            kwargs["update_fields"] = set(kwargs["update_fields"]) | set(
                changed_fields
            )

        super().save(*args, **kwargs)

    def __str__(self):
        return f"Specifications: {self.product.name}"


# ==========================================
# PC Build (a customer's saved build)
# ==========================================

class PCBuild(models.Model):
    """
    A saved PC build owned by one user, with a spending budget.

    The price and budget numbers on the build page come from the
    properties below (total_price, remaining_budget, ...).
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="pc_builds"
    )

    name = models.CharField(max_length=150)

    # Budget
    budget = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("3000.00"),
        validators=[MinValueValidator(Decimal("0.00"))]
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(budget__gte=0),
                name="pc_build_budget_not_negative",
            ),
        ]

    def __str__(self):
        return f"{self.name} - {self.user.username}"

    # Sum of (price x quantity) of every component.
    # Cached on the object; call clear_price_cache() after the
    # components change so it is recalculated.
    @property
    def total_price(self):
        cached = getattr(self, "_cached_total_price", None)
        if cached is not None:
            return cached

        total = sum(
            (
                component.product.price * component.quantity
                for component in self.components.all()
            ),
            start=Decimal("0.00"),
        )
        self._cached_total_price = total
        return total

    def clear_price_cache(self):
        if hasattr(self, "_cached_total_price"):
            delattr(self, "_cached_total_price")

    # Budget left (never below 0).
    @property
    def remaining_budget(self):
        remaining = self.budget - self.total_price
        return remaining if remaining > 0 else Decimal("0.00")

    # Same as remaining_budget (older name kept for templates).
    @property
    def budget_remaining(self):
        return self.remaining_budget

    @property
    def is_over_budget(self):
        return self.total_price > self.budget

    # How much the build is over budget (0 when within budget).
    @property
    def budget_exceeded(self):
        exceeded = self.total_price - self.budget
        return exceeded if exceeded > 0 else Decimal("0.00")

    # Percentage of the budget used, for the progress bar.
    @property
    def budget_usage_percentage(self):
        if self.budget <= 0:
            return Decimal("100.0") if self.total_price > 0 else Decimal("0.0")
        return (self.total_price / self.budget) * Decimal("100")


# ==========================================
# Build Component (one part in a build)
# ==========================================

class BuildComponent(models.Model):
    """
    One product added to a build.

    category decides which compatibility checks the part is used in
    (see compatibility.py). The same product can only be added once per
    build; use quantity for more (e.g. two RAM kits).
    """

    # Labels match the shop's category names.
    CATEGORY_CHOICES = [
        ("cpu", "Processors"),
        ("motherboard", "Motherboard"),
        ("ram", "Memory"),
        ("gpu", "Graphics Cards"),
        ("storage", "Storage"),
        ("psu", "Power Supply"),
        ("case", "PC Case"),
        ("cpu_cooler", "CPU Cooler"),
        ("case_fan", "Case Fan"),
        ("peripherals", "Peripherals"),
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
            ),
            models.CheckConstraint(
                condition=models.Q(quantity__gte=1),
                name="build_component_quantity_at_least_one",
            ),
        ]

    def __str__(self):
        return (
            f"{self.build.name} - "
            f"{self.product.name} x {self.quantity}"
        )

    # Price x quantity, shown on each component row.
    @property
    def subtotal(self):
        return self.product.price * self.quantity
