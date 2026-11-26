
from decimal import Decimal, ROUND_FLOOR

from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):

    # User Roles
    ROLE_CHOICES = [
        ("customer", "Customer"),
        ("admin", "Admin"),
    ]

    # Membership Levels
    LEVEL_CHOICES = [
        ("bronze", "Bronze"),
        ("silver", "Silver"),
        ("gold", "Gold"),
        ("platinum", "Platinum"),
    ]

    role = models.CharField(
        max_length=10,
        choices=ROLE_CHOICES,
        default="customer"
    )

    phone = models.CharField(
        max_length=20,
        blank=True
    )

    membership_level = models.CharField(
        max_length=10,
        choices=LEVEL_CHOICES,
        default="bronze"
    )

    total_spending = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    points = models.PositiveIntegerField(default=0)

    # Update membership based on total spending
    def update_membership_level(self):

        if self.total_spending >= Decimal("6000"):
            new_level = "platinum"

        elif self.total_spending >= Decimal("3000"):
            new_level = "gold"

        elif self.total_spending >= Decimal("1000"):
            new_level = "silver"

        else:
            new_level = "bronze"

        if self.membership_level != new_level:
            self.membership_level = new_level
            self.save(update_fields=["membership_level"])

        return new_level

    # Get membership discount percentage
    def get_membership_discount(self):

        discount_rates = {
            "bronze": 0,
            "silver": 2,
            "gold": 5,
            "platinum": 8,
        }

        return discount_rates.get(self.membership_level, 0)

    # Add reward points (RM1 = 1 point)
    def add_points(self, amount):

        spending = Decimal(str(amount))

        if spending <= 0:
            return 0

        earned_points = int(
            spending.to_integral_value(rounding=ROUND_FLOOR)
        )

        self.points += earned_points
        self.save(update_fields=["points"])

        return earned_points

    # Get spending required for next membership level
    def get_next_membership_requirement(self):

        requirements = {
            "bronze": Decimal("1000"),
            "silver": Decimal("3000"),
            "gold": Decimal("6000"),
            "platinum": None,
        }

        return requirements.get(self.membership_level)

    # Calculate remaining spending for next level
    def get_spending_to_next_level(self):

        next_requirement = self.get_next_membership_requirement()

        if next_requirement is None:
            return Decimal("0")

        remaining = next_requirement - self.total_spending

        return max(remaining, Decimal("0"))

    def __str__(self):
        return self.username


class Voucher(models.Model):
    """
    Voucher Template:
    Created and managed by Admin.
    """

    code = models.CharField(
        max_length=30,
        unique=True
    )

    description = models.CharField(
        max_length=200,
        blank=True
    )

    discount_amount = models.DecimalField(
        max_digits=8,
        decimal_places=2
    )

    points_cost = models.PositiveIntegerField(default=0)

    expiry_date = models.DateField()

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.code


class UserVoucher(models.Model):
    """
    User Voucher:
    Created when a customer redeems a voucher.
    """

    STATUS_AVAILABLE = "available"
    STATUS_USED = "used"
    STATUS_CHOICES = [
        (STATUS_AVAILABLE, "Available"),
        (STATUS_USED, "Used"),
    ]

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="my_vouchers"
    )

    voucher = models.ForeignKey(
        Voucher,
        on_delete=models.PROTECT,
        related_name="redemptions"
    )

    status = models.CharField(
        max_length=10,
        choices=STATUS_CHOICES,
        default=STATUS_AVAILABLE
    )

    redeemed_at = models.DateTimeField(auto_now_add=True)

    used_at = models.DateTimeField(
        null=True,
        blank=True
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "voucher"],
                name="unique_user_voucher"
            )
        ]

    def __str__(self):
        return f"{self.user.username} - {self.voucher.code}"
