from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from products.models import Brand, Category, Product

from .models import CartItem, DeliveryAddress, Order, PaymentRecord, Receipt
from .services import cancel_order, create_order, simulate_payment


class OrderPaymentFlowTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="buyer",
            password="test-password",
        )
        self.product = Product.objects.create(
            name="Example CPU",
            brand=Brand.objects.create(name="Example"),
            category=Category.objects.create(name="CPU"),
            price=Decimal("250.00"),
            stock_quantity=8,
        )
        self.address = DeliveryAddress.objects.create(
            user=self.user,
            recipient_name="Buyer",
            phone="0123456789",
            address_line="1 Example Street",
            city="Kuala Lumpur",
            state="Wilayah Persekutuan",
            postcode="50000",
        )
        CartItem.objects.create(user=self.user, product=self.product, quantity=2)

    def test_pending_order_does_not_deduct_stock_or_award_points(self):
        order = create_order(self.user, self.address.pk)

        self.product.refresh_from_db()
        self.user.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_PENDING)
        self.assertEqual(self.product.stock_quantity, 8)
        self.assertEqual(self.user.points, 0)
        self.assertEqual(order.payment.status, PaymentRecord.STATUS_PENDING)

    def test_successful_payment_deducts_stock_and_awards_points_once(self):
        order = create_order(self.user, self.address.pk)

        simulate_payment(self.user, order.pk, succeeded=True)
        simulate_payment(self.user, order.pk, succeeded=True)

        self.product.refresh_from_db()
        self.user.refresh_from_db()
        order.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 6)
        self.assertEqual(self.user.points, 500)
        self.assertEqual(order.status, Order.STATUS_PAID)
        self.assertTrue(Receipt.objects.filter(order=order).exists())
        self.assertFalse(CartItem.objects.filter(user=self.user).exists())

    def test_failed_payment_keeps_stock_and_points_unchanged(self):
        order = create_order(self.user, self.address.pk)
        simulate_payment(self.user, order.pk, succeeded=False)

        self.product.refresh_from_db()
        self.user.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 8)
        self.assertEqual(self.user.points, 0)
        order.refresh_from_db()
        self.assertEqual(order.payment.status, PaymentRecord.STATUS_FAILED)

    def test_paid_order_cancellation_restores_stock_and_points(self):
        order = create_order(self.user, self.address.pk)
        simulate_payment(self.user, order.pk, succeeded=True)
        cancel_order(self.user, order.pk)

        self.product.refresh_from_db()
        self.user.refresh_from_db()
        order.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 8)
        self.assertEqual(self.user.points, 0)
        self.assertEqual(order.payment.status, PaymentRecord.STATUS_REFUNDED)
        self.assertEqual(order.status, Order.STATUS_CANCELLED)

    def test_paid_order_below_threshold_creates_inventory_alert(self):
        CartItem.objects.filter(user=self.user).update(quantity=4)
        order = create_order(self.user, self.address.pk)
        simulate_payment(self.user, order.pk, succeeded=True)

        self.product.refresh_from_db()
        alert = self.product.inventory_alerts.get(resolved_at__isnull=True)
        self.assertEqual(self.product.stock_quantity, 4)
        self.assertEqual(alert.quantity, 4)
        cancel_order(self.user, order.pk)
        alert.refresh_from_db()
        self.assertIsNotNone(alert.resolved_at)

    def test_paid_order_keeps_address_snapshot_when_address_is_deleted(self):
        order = create_order(self.user, self.address.pk)
        self.address.delete()

        order.refresh_from_db()
        self.assertIsNone(order.address)
        self.assertEqual(order.address_snapshot["address_line"], "1 Example Street")

    def test_payment_revalidates_stock_before_deducting(self):
        order = create_order(self.user, self.address.pk)
        Product.objects.filter(pk=self.product.pk).update(stock_quantity=1)

        with self.assertRaises(ValidationError):
            simulate_payment(self.user, order.pk, succeeded=True)

        self.product.refresh_from_db()
        order.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 1)
        self.assertEqual(order.status, Order.STATUS_PENDING)
        self.assertEqual(order.payment.status, PaymentRecord.STATUS_PENDING)

    def test_payment_preserves_cart_quantity_added_after_checkout(self):
        order = create_order(self.user, self.address.pk)
        cart_item = CartItem.objects.get(user=self.user, product=self.product)
        cart_item.quantity = 3
        cart_item.save(update_fields=["quantity"])

        simulate_payment(self.user, order.pk, succeeded=True)

        cart_item.refresh_from_db()
        self.assertEqual(cart_item.quantity, 1)
