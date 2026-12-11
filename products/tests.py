import json
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.forms import modelform_factory
from django.test import TestCase

from .management.commands.seed_demo_data import PRODUCTS, local_product_image_url
from .models import Brand, Category, PriceHistory, Product, ProductImage, Review


class ProductFeatureTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="customer",
            password="test-password",
        )
        self.category, _ = Category.objects.get_or_create(name="GPU")
        self.brand, _ = Brand.objects.get_or_create(name="Example")
        self.product = Product.objects.create(
            name="Example GPU",
            brand=self.brand,
            category=self.category,
            price=Decimal("100.00"),
            stock_quantity=10,
        )

    def test_database_rejects_negative_product_price(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Product.objects.create(
                name="Invalid product",
                brand=self.brand,
                category=self.category,
                price=Decimal("-1.00"),
            )

    def test_price_updates_record_history(self):
        self.product.price = Decimal("125.00")
        self.product.save()

        history = PriceHistory.objects.get(product=self.product)
        self.assertEqual(history.old_price, Decimal("100.00"))
        self.assertEqual(history.new_price, Decimal("125.00"))

    def test_partial_save_does_not_record_an_unpersisted_price(self):
        self.product.price = Decimal("125.00")
        self.product.stock_quantity = 9
        self.product.save(update_fields=["stock_quantity"])

        self.assertFalse(PriceHistory.objects.filter(product=self.product).exists())
        self.product.refresh_from_db()
        self.assertEqual(self.product.price, Decimal("100.00"))

    def test_review_submission_is_pending_and_updates_own_review(self):
        self.client.force_login(self.user)
        url = f"/api/products/{self.product.pk}/reviews/"
        first = self.client.post(
            url,
            data=json.dumps({"rating": 4, "comment": "Works well"}),
            content_type="application/json",
        )
        second = self.client.post(
            url,
            data=json.dumps({"rating": 5, "comment": "Updated"}),
            content_type="application/json",
        )

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 201)
        self.assertEqual(
            Review.objects.filter(product=self.product, user=self.user).count(), 1
        )
        review = Review.objects.get(product=self.product, user=self.user)
        self.assertFalse(review.is_approved)
        self.assertEqual(review.rating, 5)

    def test_product_list_supports_search_and_price_filter(self):
        response = self.client.get("/api/products/?q=Example&max_price=100")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["products"]), 1)
        self.assertEqual(response.json()["products"][0]["id"], self.product.pk)

    def test_shop_page_supplies_filter_context_and_renders(self):
        response = self.client.get("/products/?q=Example&category=GPU&max_price=100")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.product.name)
        self.assertContains(response, "All categories")
        self.assertContains(response, "5 stars &amp; up")
        self.assertContains(response, 'data-compare-base="/products/compare/"')
        self.assertContains(response, 'data-compare-category="GPU"')

    def test_shop_only_shows_products_with_available_stock(self):
        response = self.client.get("/products/", {"q": "Example GPU"})
        self.assertEqual(response.context["page_obj"].paginator.count, 1)

        self.product.stock_quantity = 0
        self.product.save(update_fields=["stock_quantity"])
        response = self.client.get("/products/", {"q": "Example GPU"})
        self.assertEqual(response.context["page_obj"].paginator.count, 0)

        self.product.stock_quantity = 1
        self.product.save(update_fields=["stock_quantity"])
        response = self.client.get("/products/", {"q": "Example GPU"})
        self.assertEqual(response.context["page_obj"].paginator.count, 1)

    def test_shop_minimum_rating_filter_and_pagination_preserve_query(self):
        Review.objects.create(
            product=self.product,
            user=self.user,
            rating=5,
            is_approved=True,
        )
        for index in range(13):
            Product.objects.create(
                name=f"Extra GPU {index:02}",
                brand=self.brand,
                category=self.category,
                price=Decimal("100.00"),
                stock_quantity=10,
            )

        filtered = self.client.get("/products/?rating=4&in_stock=1")
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual(filtered.context["page_obj"].paginator.count, 1)

        paged = self.client.get("/products/?category=GPU&page=2&sort=price_low")
        self.assertEqual(paged.status_code, 200)
        self.assertEqual(paged.context["page_obj"].number, 2)
        self.assertContains(paged, "category=GPU")

    def test_product_detail_page_renders_review_and_purchase_controls(self):
        response = self.client.get(f"/products/{self.product.pk}/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Add to cart")
        self.assertContains(response, "Buy now")
        self.assertContains(response, "No approved reviews yet")
        self.assertContains(response, "img/product-placeholder.svg")

    def test_browser_review_requires_moderation(self):
        self.client.force_login(self.user)
        response = self.client.post(
            f"/products/{self.product.pk}/reviews/",
            {"rating": "5", "title": "Great", "comment": "Works well"},
        )

        self.assertRedirects(response, f"/products/{self.product.pk}/")
        review = Review.objects.get(product=self.product, user=self.user)
        self.assertFalse(review.is_approved)

    def test_comparison_page_renders_smart_pick(self):
        other = Product.objects.create(
            name="Other GPU",
            brand=self.brand,
            category=self.category,
            price=Decimal("80.00"),
            stock_quantity=4,
        )

        response = self.client.get(
            "/products/compare/",
            {"ids": [self.product.pk, other.pk]},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Smart pick:")
        self.assertContains(response, "Example GPU")

    def test_smart_comparison_returns_a_pick_and_spec_differences(self):
        other = Product.objects.create(
            name="Other GPU",
            brand=self.brand,
            category=self.category,
            price=Decimal("80.00"),
            stock_quantity=4,
            specifications={"memory": "16 GB"},
        )
        self.product.specifications = {"memory": "8 GB"}
        self.product.save(update_fields=["specifications"])

        response = self.client.get(
            f"/api/products/compare/?ids={self.product.pk},{other.pk}"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["smart_pick"]["product_id"], other.pk)
        self.assertEqual(
            response.json()["specification_differences"]["memory"],
            {str(self.product.pk): "8 GB", str(other.pk): "16 GB"},
        )

    def test_seed_demo_data_is_idempotent_and_uses_image_urls(self):
        original_username = self.user.username

        # Run the demo data command twice to test that it is idempotent.
        call_command("seed_demo_data", stdout=None)
        call_command("seed_demo_data", stdout=None)

        demo_product_names = [product[2] for product in PRODUCTS]
        demo_products = Product.objects.filter(name__in=demo_product_names)

        # Check that 24 demo products exist.
        self.assertEqual(demo_products.count(), 24)

        # Check that 6 demo categories exist.
        self.assertEqual(
            Category.objects.filter(
                name__in=[
                    "Laptops",
                    "Graphics Cards",
                    "Processors",
                    "Memory",
                    "Storage",
                    "Peripherals",
                ]
            ).count(),
            6,
        )

        # Check that 8 demo brands exist.
        self.assertEqual(
            Brand.objects.filter(
                name__in=[
                    "ASUS",
                    "MSI",
                    "Lenovo",
                    "Acer",
                    "Intel",
                    "AMD",
                    "NVIDIA",
                    "Corsair",
                ]
            ).count(),
            8,
        )

        # Check that demo products use bundled local images.
        sample = demo_products.get(name="Corsair K70 RGB PRO Mechanical Keyboard")
        self.assertIsNotNone(sample)
        self.assertEqual(
            sample.image_url,
            "/static/img/products/Corsair K70 RGB PRO Mechanical Keyboard.png",
        )

        laptop = demo_products.get(name="ASUS TUF Gaming A15 Ryzen 7 Laptop")
        self.assertEqual(
            laptop.image_url,
            "/static/img/products/ASUS TUF Gaming A15 Ryzen 7 Laptop.png",
        )
        for product in demo_products:
            with self.subTest(product=product.name):
                self.assertTrue(product.image_url.startswith("/static/img/products/"))
                static_path = product.image_url.replace("/static/", "", 1)
                self.assertIsNotNone(finders.find(static_path))
        for product_name in (
            "Intel Core i7-14700K",
            "AMD Ryzen 7 7800X3D",
            "NVIDIA GeForce RTX 4070 12GB",
            "Corsair Vengeance DDR5 32GB 6000",
            "ASUS ROG Strix 1TB Gen4 NVMe",
            "ASUS TUF Gaming Z790-PLUS WiFi",
            "Corsair RM850x 850W Gold",
            "Corsair 4000D Airflow Mid-Tower",
        ):
            with self.subTest(product=product_name):
                image_url = local_product_image_url(product_name)
                self.assertIsNotNone(image_url)
                static_path = image_url.replace("/static/", "", 1)
                self.assertIsNotNone(finders.find(static_path))

        # Check that 5 demo reviews exist.
        self.assertEqual(
            Review.objects.filter(user__username="techstore_demo_reviewer").count(),
            5,
        )

        # Check that the existing test user was not changed.
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, original_username)

    def test_seed_demo_data_updates_existing_builder_product_image(self):
        builder_product = Product.objects.create(
            name="ASUS ROG Strix 1TB Gen4 NVMe",
            brand=self.brand,
            category=self.category,
            price=Decimal("459.00"),
        )

        call_command("seed_demo_data", stdout=None)

        builder_product.refresh_from_db()
        self.assertEqual(
            builder_product.image_url,
            "/static/img/products/ASUS ROG Strix 1TB Gen4 NVMe.png",
        )

    def test_product_image_field_accepts_static_paths_and_absolute_urls(self):
        for model in (Product, ProductImage):
            image_form = modelform_factory(model, fields=("image_url",))

            for value in (
                "/static/img/products/new-product.png",
                "https://example.com/new-product.png",
            ):
                with self.subTest(model=model.__name__, value=value):
                    form = image_form(data={"image_url": value})
                    self.assertTrue(form.is_valid(), form.errors)

            for value in (
                "static/img/products/new-product.png",
                "/static/../private.png",
                "javascript:alert(1)",
            ):
                with self.subTest(model=model.__name__, value=value):
                    form = image_form(data={"image_url": value})
                    self.assertFalse(form.is_valid())
