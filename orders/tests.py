from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from accounts.models import UserVoucher, Voucher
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
            brand=Brand.objects.get_or_create(name="Example")[0],
            category=Category.objects.get_or_create(name="CPU")[0],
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

    def test_buying_last_units_hides_product_from_shop(self):
        self.product.stock_quantity = 2
        self.product.save(update_fields=["stock_quantity"])
        order = create_order(self.user, self.address.pk)

        simulate_payment(self.user, order.pk, succeeded=True)

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 0)
        response = self.client.get("/products/", {"q": self.product.name})
        self.assertEqual(response.context["page_obj"].paginator.count, 0)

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

    def test_membership_and_voucher_discounts_stack(self):
        self.user.membership_level = "gold"
        self.user.save(update_fields=["membership_level"])
        voucher = Voucher.objects.create(
            code="GOLD50",
            discount_amount=Decimal("50.00"),
            expiry_date=timezone.localdate() + timedelta(days=10),
        )
        UserVoucher.objects.create(user=self.user, voucher=voucher)

        order = create_order(self.user, self.address.pk, voucher_code=voucher.code)

        self.assertEqual(order.subtotal, Decimal("500.00"))
        self.assertEqual(order.membership_discount_amount, Decimal("25.00"))
        self.assertEqual(order.voucher_discount_amount, Decimal("50.00"))
        self.assertEqual(order.discount_amount, Decimal("75.00"))
        self.assertEqual(order.total, Decimal("425.00"))
        self.assertEqual(order.payment.amount, Decimal("425.00"))

    def test_voucher_discount_cannot_make_order_total_negative(self):
        self.user.membership_level = "platinum"
        self.user.save(update_fields=["membership_level"])
        voucher = Voucher.objects.create(
            code="HUGE999",
            discount_amount=Decimal("999.00"),
            expiry_date=timezone.localdate() + timedelta(days=10),
        )
        UserVoucher.objects.create(user=self.user, voucher=voucher)

        order = create_order(self.user, self.address.pk, voucher_code=voucher.code)

        self.assertEqual(order.membership_discount_amount, Decimal("40.00"))
        self.assertEqual(order.voucher_discount_amount, Decimal("460.00"))
        self.assertEqual(order.discount_amount, Decimal("500.00"))
        self.assertEqual(order.total, Decimal("0.00"))

    def test_redeemed_voucher_is_consumed_only_after_payment(self):
        voucher = Voucher.objects.create(
            code="SAVE50",
            discount_amount=Decimal("50.00"),
            expiry_date=timezone.localdate() + timedelta(days=10),
        )
        redemption = UserVoucher.objects.create(user=self.user, voucher=voucher)

        order = create_order(self.user, self.address.pk, voucher_code=voucher.code)

        redemption.refresh_from_db()
        self.assertEqual(order.discount_amount, Decimal("50.00"))
        self.assertEqual(redemption.status, UserVoucher.STATUS_AVAILABLE)

        simulate_payment(self.user, order.pk, succeeded=True)

        redemption.refresh_from_db()
        self.assertEqual(redemption.status, UserVoucher.STATUS_USED)
        self.assertIsNotNone(redemption.used_at)

    def test_paid_order_cancellation_restores_voucher_redemption(self):
        voucher = Voucher.objects.create(
            code="RESTORE50",
            discount_amount=Decimal("50.00"),
            expiry_date=timezone.localdate() + timedelta(days=10),
        )
        redemption = UserVoucher.objects.create(user=self.user, voucher=voucher)
        order = create_order(self.user, self.address.pk, voucher_code=voucher.code)
        simulate_payment(self.user, order.pk, succeeded=True)

        cancel_order(self.user, order.pk)

        redemption.refresh_from_db()
        self.assertEqual(redemption.status, UserVoucher.STATUS_AVAILABLE)
        self.assertIsNone(redemption.used_at)

    def test_unredeemed_voucher_cannot_be_applied_to_an_order(self):
        voucher = Voucher.objects.create(
            code="NOTMINE",
            discount_amount=Decimal("50.00"),
            expiry_date=timezone.localdate() + timedelta(days=10),
        )

        with self.assertRaises(ValidationError):
            create_order(self.user, self.address.pk, voucher_code=voucher.code)

    def test_voucher_is_revalidated_at_payment(self):
        voucher = Voucher.objects.create(
            code="RECHECK",
            discount_amount=Decimal("25.00"),
            expiry_date=timezone.localdate() + timedelta(days=10),
        )
        redemption = UserVoucher.objects.create(user=self.user, voucher=voucher)
        order = create_order(self.user, self.address.pk, voucher_code=voucher.code)
        redemption.status = UserVoucher.STATUS_USED
        redemption.save(update_fields=["status"])

        with self.assertRaises(ValidationError):
            simulate_payment(self.user, order.pk, succeeded=True)

        self.product.refresh_from_db()
        order.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 8)
        self.assertEqual(order.status, Order.STATUS_PENDING)

    def test_pending_order_cancellation_closes_payment_record(self):
        order = create_order(self.user, self.address.pk)

        cancel_order(self.user, order.pk)

        order.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_CANCELLED)
        self.assertEqual(order.payment.status, PaymentRecord.STATUS_FAILED)

    def test_web_cart_and_checkout_payment_flow(self):
        self.client.force_login(self.user)
        add_response = self.client.post(
            "/orders/bag/add/",
            {"product_id": self.product.pk, "quantity": 1},
        )
        self.assertRedirects(add_response, "/orders/bag/")
        self.assertContains(self.client.get("/orders/bag/"), self.product.name)

        checkout_response = self.client.post(
            "/orders/checkout-page/",
            {"address_id": self.address.pk},
        )
        self.assertEqual(checkout_response.status_code, 302)
        order = Order.objects.get(user=self.user)
        self.assertRedirects(checkout_response, f"/orders/purchase/{order.pk}/")

        payment_response = self.client.post(f"/orders/purchase/{order.pk}/")
        self.assertEqual(payment_response.status_code, 405)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_PENDING)
        self.assertFalse(Receipt.objects.filter(order=order).exists())
        receipt_response = self.client.get(f"/orders/purchase/{order.pk}/receipt/")
        self.assertRedirects(receipt_response, f"/orders/purchase/{order.pk}/")

    def test_ajax_cart_add_returns_json_and_preserves_current_page(self):
        self.client.force_login(self.user)

        response = self.client.post(
            "/orders/bag/add/",
            {"product_id": self.product.pk, "quantity": 1},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "ok": True,
                "message": "Product added to your cart.",
                "cart_quantity": 3,
            },
        )
        self.assertEqual(
            CartItem.objects.get(user=self.user, product=self.product).quantity,
            3,
        )
        self.assertNotIn("_messages", self.client.session)

    def test_remove_one_decrements_cart_quantity(self):
        CartItem.objects.filter(user=self.user, product=self.product).update(quantity=4)
        self.client.force_login(self.user)

        response = self.client.post(
            f"/orders/bag/item/{CartItem.objects.get(user=self.user, product=self.product).pk}/",
            {"action": "remove_one"},
        )

        self.assertRedirects(response, "/orders/bag/")
        item = CartItem.objects.get(user=self.user, product=self.product)
        self.assertEqual(item.quantity, 3)

    def test_remove_one_deletes_item_when_quantity_is_one(self):
        CartItem.objects.filter(user=self.user, product=self.product).update(quantity=1)
        item = CartItem.objects.get(user=self.user, product=self.product)
        self.client.force_login(self.user)

        response = self.client.post(
            f"/orders/bag/item/{item.pk}/",
            {"action": "remove_one"},
        )

        self.assertRedirects(response, "/orders/bag/")
        self.assertFalse(CartItem.objects.filter(pk=item.pk).exists())

    def test_web_checkout_uses_only_selected_cart_items(self):
        other_product = Product.objects.create(
            name="Second Example CPU",
            brand=self.product.brand,
            category=self.product.category,
            price=Decimal("100.00"),
            stock_quantity=4,
        )
        other_item = CartItem.objects.create(
            user=self.user, product=other_product, quantity=1
        )
        self.client.force_login(self.user)

        response = self.client.post(
            "/orders/checkout-page/",
            {
                "address_id": self.address.pk,
                "item_id": str(other_item.pk),
            },
        )

        order = Order.objects.get(user=self.user)
        self.assertRedirects(response, f"/orders/purchase/{order.pk}/")
        self.assertEqual(order.items.count(), 1)
        self.assertEqual(order.items.get().product_id, other_product.pk)

        direct_payment_response = self.client.post(f"/orders/purchase/{order.pk}/")
        self.assertEqual(direct_payment_response.status_code, 405)
        self.assertTrue(CartItem.objects.filter(pk=other_item.pk).exists())
        self.assertTrue(CartItem.objects.filter(user=self.user, product=self.product).exists())

    def test_web_checkout_does_not_allow_direct_payment(self):
        voucher = Voucher.objects.create(
            code="CART25",
            discount_amount=Decimal("25.00"),
            expiry_date=timezone.localdate() + timedelta(days=10),
        )
        redemption = UserVoucher.objects.create(user=self.user, voucher=voucher)
        self.client.force_login(self.user)

        apply_response = self.client.post(
            "/orders/bag/voucher/", {"voucher_code": voucher.code}
        )
        self.assertRedirects(apply_response, "/orders/bag/")
        self.assertEqual(self.client.session["cart_voucher_code"], voucher.code)
        checkout_response = self.client.post(
            "/orders/checkout-page/", {"address_id": self.address.pk}
        )

        order = Order.objects.get(user=self.user)
        self.assertRedirects(checkout_response, f"/orders/purchase/{order.pk}/")
        self.assertEqual(order.discount_amount, Decimal("25.00"))
        payment_response = self.client.post(
            f"/orders/purchase/{order.pk}/", {"payment_method": "online_banking"}
        )
        self.assertEqual(payment_response.status_code, 405)

        order.refresh_from_db()
        redemption.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_PENDING)
        self.assertEqual(order.payment.status, PaymentRecord.STATUS_PENDING)
        self.assertEqual(redemption.status, UserVoucher.STATUS_AVAILABLE)

    def test_empty_voucher_message_says_no_voucher_applied(self):
        self.client.force_login(self.user)

        response = self.client.post(
            "/orders/bag/voucher/",
            {"voucher_code": ""},
            follow=True,
        )

        self.assertRedirects(response, "/orders/bag/")
        message = list(response.context["messages"])[0]
        self.assertEqual(str(message), "No voucher applied.")

    def test_ajax_voucher_apply_returns_totals_without_redirect(self):
        voucher = Voucher.objects.create(
            code="AJAX25",
            discount_amount=Decimal("25.00"),
            expiry_date=timezone.localdate() + timedelta(days=10),
        )
        UserVoucher.objects.create(user=self.user, voucher=voucher)
        self.client.force_login(self.user)

        response = self.client.post(
            "/orders/bag/voucher/",
            {"voucher_code": voucher.code},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["voucher_code"], voucher.code)
        self.assertEqual(response.json()["voucher_discount"], "25.00")
        self.assertEqual(response.json()["estimated_total"], "475.00")

    def test_web_buy_now_uses_the_selected_product_only(self):
        self.client.force_login(self.user)
        response = self.client.post(
            "/orders/checkout-page/",
            {
                "product_id": self.product.pk,
                "quantity": 1,
                "address_id": self.address.pk,
            },
        )

        order = Order.objects.get(user=self.user)
        self.assertRedirects(response, f"/orders/purchase/{order.pk}/")
        self.assertEqual(order.items.count(), 1)
        self.assertEqual(order.items.get().quantity, 1)

    def test_buy_now_payment_does_not_change_an_existing_cart_item(self):
        self.client.force_login(self.user)
        cart_item = CartItem.objects.get(user=self.user, product=self.product)

        response = self.client.post(
            "/orders/checkout-page/",
            {
                "product_id": self.product.pk,
                "quantity": 1,
                "address_id": self.address.pk,
            },
        )
        order = Order.objects.get(user=self.user)
        self.assertRedirects(response, f"/orders/purchase/{order.pk}/")

        response = self.client.post(f"/orders/purchase/{order.pk}/")
        self.assertEqual(response.status_code, 405)
        cart_item.refresh_from_db()
        self.assertEqual(cart_item.quantity, 2)

    def test_web_address_book_creates_and_deletes_user_address(self):
        self.client.force_login(self.user)
        response = self.client.post(
            "/orders/address-book/",
            {
                "recipient_name": "Second address",
                "phone": "0123456789",
                "address_line": "2 Example Street",
                "city": "Kuala Lumpur",
                "state": "Wilayah Persekutuan",
                "postcode": "50000",
                "country": "Malaysia",
            },
        )
        self.assertRedirects(response, "/orders/address-book/")
        address = DeliveryAddress.objects.get(recipient_name="Second address")

        response = self.client.post(f"/orders/address-book/{address.pk}/delete/")

        self.assertRedirects(response, "/orders/address-book/")
        self.assertFalse(DeliveryAddress.objects.filter(pk=address.pk).exists())

    def test_address_book_returns_to_checkout_after_saving_address(self):
        self.client.force_login(self.user)
        next_url = "/orders/checkout-page/?item_id=123"

        response = self.client.post(
            "/orders/address-book/",
            {
                "recipient_name": "Checkout address",
                "phone": "0123456789",
                "address_line": "3 Checkout Street",
                "city": "Kuala Lumpur",
                "state": "Wilayah Persekutuan",
                "postcode": "50000",
                "country": "Malaysia",
                "next": next_url,
            },
        )

        self.assertRedirects(response, next_url, fetch_redirect_response=False)

    def test_checkout_without_address_preserves_selected_cart_items(self):
        self.client.force_login(self.user)
        DeliveryAddress.objects.filter(user=self.user).delete()
        cart_item = CartItem.objects.get(user=self.user, product=self.product)

        response = self.client.post(
            "/orders/checkout-page/",
            {"item_id": cart_item.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context["checkout_return_url"],
            f"/orders/checkout-page/?item_id={cart_item.pk}",
        )

    def test_address_book_rejects_invalid_phone_and_postcode(self):
        self.client.force_login(self.user)
        address_count = DeliveryAddress.objects.filter(user=self.user).count()

        response = self.client.post(
            "/orders/address-book/",
            {
                "recipient_name": "Invalid address",
                "phone": "abc123",
                "address_line": "2 Example Street",
                "city": "Kuala Lumpur",
                "state": "Wilayah Persekutuan",
                "postcode": "!",
                "country": "Malaysia",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            DeliveryAddress.objects.filter(user=self.user).count(),
            address_count,
        )

    def test_database_allows_only_one_default_address_per_user(self):
        DeliveryAddress.objects.create(
            user=self.user,
            recipient_name="Default address",
            phone="0123456789",
            address_line="1 Default Street",
            city="Kuala Lumpur",
            state="Wilayah Persekutuan",
            postcode="50000",
            is_default=True,
        )

        with self.assertRaises(IntegrityError), transaction.atomic():
            DeliveryAddress.objects.create(
                user=self.user,
                recipient_name="Second default",
                phone="0123456789",
                address_line="2 Default Street",
                city="Kuala Lumpur",
                state="Wilayah Persekutuan",
                postcode="50000",
                is_default=True,
            )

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
