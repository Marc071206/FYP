from django.db import models


class Product(models.Model):

    CATEGORY_CHOICES = [
        ("cpu", "CPU"),
        ("motherboard", "Motherboard"),
        ("ram", "RAM"),
        ("gpu", "GPU"),
        ("storage", "Storage"),
        ("psu", "Power Supply"),
        ("case", "PC Case"),
        ("monitor", "Monitor"),
        ("peripheral", "Peripheral"),
        ("other", "Other"),
    ]

    name = models.CharField(max_length=200)

    brand = models.CharField(max_length=100)

    category = models.CharField(
        max_length=20,
        choices=CATEGORY_CHOICES
    )

    description = models.TextField(blank=True)

    price = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    stock_quantity = models.PositiveIntegerField(default=0)

    image = models.ImageField(
        upload_to="products/",
        blank=True,
        null=True
    )

    warranty_months = models.PositiveIntegerField(default=12)

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name