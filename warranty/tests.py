from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from orders.models import DeliveryAddress, Order, OrderItem
from products.models import Brand, Category, Product

from .models import WarrantyClaim, WarrantyRegistration


class WarrantyFlowValidationTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="warranty-customer",
            password="test-password",
        )
        self.product = Product.objects.create(
            name="Warranty Device",
            brand=Brand.objects.create(name="Warranty Brand"),
            category=Category.objects.create(name="Warranty Category"),
            price=Decimal("100.00"),
            stock_quantity=4,
        )
        self.warranty = WarrantyRegistration.objects.create(
            user=self.user,
            product=self.product,
            serial_number="SERIAL-100",
        )
        self.client.force_login(self.user)

    def test_database_rejects_duplicate_serial_number(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            WarrantyRegistration.objects.create(
                user=self.user,
                product=self.product,
                serial_number="SERIAL-100",
            )

    def test_claim_rejects_unknown_issue_type(self):
        response = self.client.post(
            reverse("warranty:submit_claim", args=[self.warranty.pk]),
            {"issue_type": "not-a-real-category", "description": "Device issue"},
        )

        self.assertRedirects(
            response,
            reverse("warranty:submit_claim", args=[self.warranty.pk]),
        )
        self.assertFalse(WarrantyClaim.objects.filter(warranty=self.warranty).exists())

    def test_claim_rejects_invalid_evidence_file_type(self):
        response = self.client.post(
            reverse("warranty:submit_claim", args=[self.warranty.pk]),
            {
                "issue_type": WarrantyClaim.ISSUE_HARDWARE,
                "description": "Device issue",
                "evidence_image": SimpleUploadedFile(
                    "proof.exe",
                    b"not-an-image",
                    content_type="application/octet-stream",
                ),
            },
        )

        self.assertRedirects(
            response,
            reverse("warranty:submit_claim", args=[self.warranty.pk]),
        )
        self.assertFalse(WarrantyClaim.objects.filter(warranty=self.warranty).exists())

    def test_pending_order_item_is_not_linked_as_a_purchased_warranty(self):
        address = DeliveryAddress.objects.create(
            user=self.user,
            recipient_name="Buyer",
            phone="0123456789",
            address_line="1 Example Street",
            city="Kuala Lumpur",
            state="Wilayah Persekutuan",
            postcode="50000",
        )
        order = Order.objects.create(
            user=self.user,
            address=address,
            status=Order.STATUS_PENDING,
            subtotal=Decimal("100.00"),
            total=Decimal("100.00"),
        )
        item = OrderItem.objects.create(
            order=order,
            product=self.product,
            product_name=self.product.name,
            quantity=1,
            unit_price=self.product.price,
            line_total=self.product.price,
        )

        response = self.client.get(reverse("warranty:register"), {"order_item": item.pk})

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.context["selected_item"])
        self.assertFalse(WarrantyRegistration.objects.filter(order_item=item).exists())
