from urllib.parse import unquote, urlsplit

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator, URLValidator
from django.db import models, transaction
from django.utils import timezone


def validate_product_image_url(value):
    try:
        parsed_url = urlsplit(value)
    except ValueError:
        URLValidator(schemes=["http", "https"])(value)
        return
    if (
        parsed_url.path.startswith("/static/")
        and not parsed_url.scheme
        and not parsed_url.netloc
        and "\\" not in parsed_url.path
        and not any(
            part in {".", ".."} for part in unquote(parsed_url.path).split("/")
        )
    ):
        return

    URLValidator(schemes=["http", "https"])(value)


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


class Brand(models.Model):
    name = models.CharField(max_length=100, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Product(models.Model):
    name = models.CharField(max_length=200)
    brand = models.ForeignKey(Brand, on_delete=models.PROTECT, related_name="products")
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, related_name="products"
    )
    description = models.TextField(blank=True)
    specifications = models.JSONField(default=dict, blank=True)
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )
    stock_quantity = models.PositiveIntegerField(default=0)
    low_stock_threshold = models.PositiveIntegerField(default=5)
    image_url = models.CharField(
        max_length=1000,
        blank=True,
        null=True,
        validators=[validate_product_image_url],
    )
    warranty_months = models.PositiveIntegerField(default=12)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(price__gte=0.01),
                name="product_price_at_least_one_cent",
            ),
            models.CheckConstraint(
                condition=models.Q(stock_quantity__gte=0),
                name="product_stock_not_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(low_stock_threshold__gte=0),
                name="product_low_stock_not_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(warranty_months__gte=0),
                name="product_warranty_not_negative",
            ),
        ]

    def __str__(self):
        return self.name

    @property
    def is_low_stock(self):
        return self.stock_quantity <= self.low_stock_threshold

    @property
    def average_rating(self):
        return self.reviews.filter(is_approved=True).aggregate(
            average=models.Avg("rating")
        )["average"]

    def save(self, *args, **kwargs):
        update_fields = kwargs.get("update_fields")
        writes_price = update_fields is None or "price" in update_fields
        writes_inventory = (
            update_fields is None
            or "stock_quantity" in update_fields
            or "low_stock_threshold" in update_fields
        )
        with transaction.atomic():
            old_price = None
            if self.pk and writes_price:
                old_price = (
                    type(self)
                    .objects.filter(pk=self.pk)
                    .values_list("price", flat=True)
                    .first()
                )
            super().save(*args, **kwargs)
            if old_price is not None and old_price != self.price:
                PriceHistory.objects.create(
                    product=self, old_price=old_price, new_price=self.price
                )
            if writes_inventory:
                if self.stock_quantity <= self.low_stock_threshold:
                    alert = (
                        self.inventory_alerts.filter(resolved_at__isnull=True)
                        .order_by("-created_at")
                        .first()
                    )
                    if alert:
                        if alert.quantity != self.stock_quantity:
                            alert.quantity = self.stock_quantity
                            alert.save(update_fields=["quantity"])
                    else:
                        InventoryAlert.objects.create(
                            product=self,
                            quantity=self.stock_quantity,
                        )
                else:
                    self.inventory_alerts.filter(resolved_at__isnull=True).update(
                        resolved_at=timezone.now()
                    )


class ProductImage(models.Model):
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="images"
    )
    image_url = models.CharField(
        max_length=1000,
        validators=[validate_product_image_url],
    )
    alt_text = models.CharField(max_length=200, blank=True)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return f"Image for {self.product}"

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return f"Image for {self.product}"


class PriceHistory(models.Model):
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="price_history"
    )
    old_price = models.DecimalField(max_digits=10, decimal_places=2)
    new_price = models.DecimalField(max_digits=10, decimal_places=2)
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-changed_at"]

    def __str__(self):
        return f"{self.product}: {self.old_price} -> {self.new_price}"


class Review(models.Model):
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="reviews"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="product_reviews",
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    title = models.CharField(max_length=150, blank=True)
    comment = models.TextField(blank=True)
    is_approved = models.BooleanField(default=False)
    moderated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="moderated_product_reviews",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["product", "user"], name="unique_review_per_product_user"
            ),
            models.CheckConstraint(
                condition=models.Q(rating__gte=1) & models.Q(rating__lte=5),
                name="review_rating_between_1_and_5",
            ),
        ]

    def __str__(self):
        return f"{self.user} review of {self.product}"


class InventoryAlert(models.Model):
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="inventory_alerts"
    )
    quantity = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Low stock: {self.product} ({self.quantity})"
