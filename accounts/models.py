from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    ROLE_CHOICES = [("customer", "Customer"), ("admin", "Admin")]
    LEVEL_CHOICES = [
        ("bronze", "Bronze"),
        ("silver", "Silver"),
        ("gold", "Gold"),
        ("platinum", "Platinum"),
    ]

    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default="customer")
    phone = models.CharField(max_length=20, blank=True)
    membership_level = models.CharField(max_length=10, choices=LEVEL_CHOICES, default="bronze")
    total_spending = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    points = models.PositiveIntegerField(default=0)

    def __str__(self):
        return self.username


class Voucher(models.Model):
    STATUS_CHOICES = [
        ("available", "Available"),
        ("used", "Used"),
        ("expired", "Expired"),
    ]

    code = models.CharField(max_length=30, unique=True)
    description = models.CharField(max_length=200, blank=True)
    discount_amount = models.DecimalField(max_digits=8, decimal_places=2)
    points_cost = models.PositiveIntegerField(default=0)
    expiry_date = models.DateField()
    owner = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="vouchers"
    )
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="available")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.code