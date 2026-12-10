from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from products.models import Brand, Category, Product

from .models import WishlistItem


class WishlistFlowTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="wishlist-customer",
            password="test-password",
        )
        self.product = Product.objects.create(
            name="Wishlist GPU",
            brand=Brand.objects.create(name="Wishlist Brand"),
            category=Category.objects.create(name="Wishlist GPU Category"),
            price=Decimal("100.00"),
            stock_quantity=4,
        )
        self.client.force_login(self.user)

    def test_product_list_wishlist_button_uses_saved_wishlist(self):
        response = self.client.get(reverse("products:shop"))
        self.assertContains(response, f"/discovery/wishlist/toggle/{self.product.pk}/")
        self.assertContains(response, 'aria-pressed="false"')

        response = self.client.post(
            reverse("discovery:toggle_wishlist", args=[self.product.pk]),
            {"next": reverse("products:shop")},
        )

        self.assertRedirects(response, reverse("products:shop"))
        self.assertTrue(WishlistItem.objects.filter(user=self.user, product=self.product).exists())
        response = self.client.get(reverse("products:shop"))
        self.assertContains(response, 'aria-pressed="true"')

    def test_wishlist_rejects_external_redirect_target(self):
        response = self.client.post(
            reverse("discovery:toggle_wishlist", args=[self.product.pk]),
            {"next": "https://outside.example/"},
        )

        self.assertRedirects(response, reverse("discovery:wishlist"))
        self.assertNotIn("outside.example", response["Location"])

    def test_database_rejects_negative_target_price(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            WishlistItem.objects.create(
                user=self.user,
                product=self.product,
                target_price=Decimal("-1.00"),
            )

    def test_wishlist_rejects_invalid_target_price(self):
        response = self.client.post(
            reverse("discovery:toggle_wishlist", args=[self.product.pk]),
            {"target_price": "not-a-price"},
        )

        self.assertRedirects(response, reverse("discovery:wishlist"))
        self.assertFalse(
            WishlistItem.objects.filter(
                user=self.user,
                product=self.product,
            ).exists()
        )

    def test_ajax_wishlist_toggle_returns_json_without_redirect(self):
        response = self.client.post(
            reverse("discovery:toggle_wishlist", args=[self.product.pk]),
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "added": True,
                "message": f"Saved {self.product.name} to your wishlist.",
                "wishlist_count": 1,
            },
        )

# Create your tests here.
