from django.conf import settings
from django.db import models

from products.models import Brand, Category, Product


class WishlistItem(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="wishlist_items",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="wishlisted_by",
    )
    target_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Optional target price for price drop alert.",
    )
    note = models.CharField(max_length=255, blank=True)
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-added_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "product"],
                name="unique_wishlist_product_per_user",
            ),
            models.CheckConstraint(
                condition=models.Q(target_price__isnull=True)
                | models.Q(target_price__gt=0),
                name="wishlist_target_price_positive",
            ),
        ]

    def __str__(self):
        return f"{self.user} - {self.product.name}"

    @property
    def is_price_dropped(self):
        if self.target_price is not None:
            return self.product.price <= self.target_price
        return False


class FinderPreference(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="finder_preferences",
    )
    category = models.ForeignKey(
        Category,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    brand = models.ForeignKey(
        Brand,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    use_case = models.CharField(max_length=50, blank=True)
    max_budget = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Finder search by {self.user} ({self.use_case or 'General'})"