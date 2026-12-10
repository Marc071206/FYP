from django.contrib.auth import get_user_model
from django.contrib.messages import constants
from django.contrib.messages.storage.base import Message
from django.test import TestCase
from django.template.loader import render_to_string
from django.urls import reverse

from orders.models import CartItem
from products.models import Brand, Category, Product


class NavbarCartDisplayTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="cartuser",
            password="StrongPass!9284",
        )
        self.product = Product.objects.create(
            name="Navbar Test Product",
            brand=Brand.objects.create(name="Navbar Test Brand"),
            category=Category.objects.create(name="Navbar Test Category"),
            price=100,
            stock_quantity=10,
        )

    def test_guest_does_not_see_cart_quantity(self):
        response = self.client.get(reverse("home"))

        self.assertNotContains(response, "items in cart")

    def test_empty_cart_does_not_show_cart_quantity(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse("home"))

        self.assertNotContains(response, "items in cart")

    def test_signed_in_user_sees_nonzero_cart_quantity(self):
        CartItem.objects.create(user=self.user, product=self.product, quantity=2)
        self.client.force_login(self.user)

        response = self.client.get(reverse("home"))

        self.assertContains(response, 'aria-label="2 items in cart"')


class GlobalToastTests(TestCase):
    def test_base_template_renders_django_messages_as_global_toasts(self):
        html = render_to_string(
            "core/base.html",
            {"messages": [Message(constants.SUCCESS, "Global toast")]},
        )

        self.assertIn('id="toastContainer"', html)
        self.assertIn("Global toast", html)

# Create your tests here.
