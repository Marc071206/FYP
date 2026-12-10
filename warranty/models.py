import calendar
import uuid
from datetime import date

from django.conf import settings
from django.db import models
from django.utils import timezone

from orders.models import OrderItem
from products.models import Product


def add_months(start_date, months):
    month = start_date.month - 1 + months
    year = start_date.year + month // 12
    month = month % 12 + 1
    last_day = calendar.monthrange(year, month)[1]
    day = min(start_date.day, last_day)
    return date(year, month, day)


class WarrantyRegistration(models.Model):
    STATUS_ACTIVE = "active"
    STATUS_EXPIRED = "expired"
    STATUS_VOID = "void"
    STATUS_CHOICES = [
        (STATUS_ACTIVE, "Active"),
        (STATUS_EXPIRED, "Expired"),
        (STATUS_VOID, "Void"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="warranties",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name="warranties",
    )
    order_item = models.OneToOneField(
        OrderItem,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="warranty_registration",
    )
    warranty_code = models.CharField(max_length=24, unique=True, editable=False)
    serial_number = models.CharField(max_length=100, unique=True)
    purchase_date = models.DateField(default=timezone.localdate)
    warranty_months = models.PositiveIntegerField(default=12)
    expiry_date = models.DateField(blank=True)
    receipt_proof = models.FileField(upload_to="warranties/receipts/", blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(warranty_months__gte=0),
                name="warranty_months_not_negative",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self.warranty_code:
            self.warranty_code = f"WRN-{uuid.uuid4().hex[:8].upper()}"
        if not self.warranty_months and self.product_id:
            self.warranty_months = self.product.warranty_months
        if not self.expiry_date and self.purchase_date:
            self.expiry_date = add_months(self.purchase_date, self.warranty_months)
        if self.status != self.STATUS_VOID and self.expiry_date:
            if self.expiry_date < timezone.localdate():
                self.status = self.STATUS_EXPIRED
            else:
                self.status = self.STATUS_ACTIVE
        super().save(*args, **kwargs)

    @property
    def is_valid(self):
        return self.status == self.STATUS_ACTIVE and self.expiry_date >= timezone.localdate()

    @property
    def days_remaining(self):
        if not self.expiry_date:
            return 0
        delta = (self.expiry_date - timezone.localdate()).days
        return max(0, delta)

    def __str__(self):
        return f"{self.warranty_code} - {self.product.name}"


class WarrantyClaim(models.Model):
    ISSUE_HARDWARE = "hardware"
    ISSUE_POWER = "power"
    ISSUE_DISPLAY = "display"
    ISSUE_BATTERY = "battery"
    ISSUE_OTHER = "other"
    ISSUE_CHOICES = [
        (ISSUE_HARDWARE, "Hardware Malfunction"),
        (ISSUE_POWER, "Power / Charging Issue"),
        (ISSUE_DISPLAY, "Screen / Display Defect"),
        (ISSUE_BATTERY, "Battery Degradation"),
        (ISSUE_OTHER, "Other Defect"),
    ]

    STATUS_SUBMITTED = "submitted"
    STATUS_REVIEWING = "reviewing"
    STATUS_APPROVED = "approved"
    STATUS_REPAIRING = "repairing"
    STATUS_COMPLETED = "completed"
    STATUS_REJECTED = "rejected"
    STATUS_CHOICES = [
        (STATUS_SUBMITTED, "Submitted"),
        (STATUS_REVIEWING, "Under Review"),
        (STATUS_APPROVED, "Approved for Service"),
        (STATUS_REPAIRING, "In Repair / Replacement"),
        (STATUS_COMPLETED, "Resolved & Returned"),
        (STATUS_REJECTED, "Rejected"),
    ]

    warranty = models.ForeignKey(
        WarrantyRegistration,
        on_delete=models.CASCADE,
        related_name="claims",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="warranty_claims",
    )
    claim_number = models.CharField(max_length=24, unique=True, editable=False)
    issue_type = models.CharField(max_length=30, choices=ISSUE_CHOICES, default=ISSUE_HARDWARE)
    description = models.TextField()
    evidence_image = models.ImageField(upload_to="warranties/claims/", blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_SUBMITTED)
    admin_notes = models.TextField(blank=True)
    submitted_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-submitted_at"]

    def save(self, *args, **kwargs):
        if not self.claim_number:
            self.claim_number = f"CLM-{uuid.uuid4().hex[:8].upper()}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.claim_number} ({self.get_status_display()})"