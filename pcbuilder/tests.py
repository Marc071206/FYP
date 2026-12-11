from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from orders.models import CartItem
from products.models import Brand, Category, Product

from .compatibility import check_build_compatibility
from .models import BuildComponent, HardwareSpecification, PCBuild


class PCBuilderModuleTests(TestCase):

    def setUp(self):
        User = get_user_model()

        self.user = User.objects.create_user(
            username="builder",
            password="test-password-123",
        )
        self.other_user = User.objects.create_user(
            username="other",
            password="test-password-123",
        )
        self.brand, _ = Brand.objects.get_or_create(name="TestBrand")

        self.categories = {}
        for name in [
            "CPU",
            "Motherboard",
            "RAM",
            "GPU",
            "Storage",
            "Power Supply",
            "PC Case",
            "CPU Cooler",
            "Case Fan",
            "Monitor",
            "Keyboard",
            "Mouse",
        ]:
            self.categories[name], _ = Category.objects.get_or_create(name=name)

        self.cpu = self._make_product(
            "Ryzen CPU",
            "CPU",
            "500.00",
            cpu_socket="AM5",
            recommended_psu_wattage=120,
        )
        self.motherboard = self._make_product(
            "B650 Board",
            "Motherboard",
            "400.00",
            motherboard_socket="AM5",
            motherboard_form_factor="ATX",
            ram_generation="DDR5",
            ram_slots=4,
            ram_capacity_gb=128,
            pcie_slots=3,
            m2_slots=2,
            sata_ports=4,
        )
        self.ram = self._make_product(
            "DDR5 Kit",
            "RAM",
            "200.00",
            ram_generation="DDR5",
            ram_capacity_gb=32,
        )
        self.gpu = self._make_product(
            "RTX GPU",
            "GPU",
            "1200.00",
            gpu_length_mm=300,
            gpu_slot_usage=Decimal("2.0"),
            recommended_psu_wattage=650,
        )
        self.storage = self._make_product(
            "NVMe SSD",
            "Storage",
            "150.00",
            storage_interface="M.2 NVMe",
        )
        self.psu = self._make_product(
            "850W PSU",
            "Power Supply",
            "180.00",
            psu_wattage=850,
        )
        self.case = self._make_product(
            "ATX Case",
            "PC Case",
            "120.00",
            case_max_gpu_length_mm=360,
            case_supported_form_factors=["ATX", "mATX"],
            case_max_cpu_cooler_height_mm=165,
            case_supported_fan_sizes=[120, 140],
            case_fan_mounts={"120": 6, "140": 3},
        )
        self.monitor = self._make_product(
            "27 Inch Monitor",
            "Monitor",
            "700.00",
        )

        self.build = PCBuild.objects.create(
            user=self.user,
            name="Gaming PC",
            budget=Decimal("3000.00"),
        )

    def _make_product(self, name, category, price, stock=10, **spec_fields):
        product = Product.objects.create(
            name=name,
            brand=self.brand,
            category=self.categories[category],
            price=Decimal(price),
            stock_quantity=stock,
            is_active=True,
        )

        if spec_fields:
            HardwareSpecification.objects.create(
                product=product,
                **spec_fields
            )

        return product

    def _login(self):
        self.client.force_login(self.user)

    def test_total_price_uses_decimal_and_does_not_deduct_stock(self):
        BuildComponent.objects.create(
            build=self.build,
            product=self.cpu,
            category="cpu",
            quantity=1,
        )
        BuildComponent.objects.create(
            build=self.build,
            product=self.ram,
            category="ram",
            quantity=2,
        )

        self.assertEqual(self.build.total_price, Decimal("900.00"))
        self.assertEqual(self.build.remaining_budget, Decimal("2100.00"))
        self.assertFalse(self.build.is_over_budget)
        self.cpu.refresh_from_db()
        self.assertEqual(self.cpu.stock_quantity, 10)

    def test_over_budget_calculations(self):
        self.build.budget = Decimal("100.00")
        self.build.save(update_fields=["budget"])

        BuildComponent.objects.create(
            build=self.build,
            product=self.gpu,
            category="gpu",
            quantity=1,
        )

        self.build.clear_price_cache()
        self.assertTrue(self.build.is_over_budget)
        self.assertEqual(self.build.budget_exceeded, Decimal("1100.00"))
        self.assertEqual(self.build.remaining_budget, Decimal("0.00"))

    def test_user_cannot_view_another_users_build(self):
        self.client.force_login(self.other_user)
        url = reverse("pcbuilder:build_detail", args=[self.build.id])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 404)

    def test_create_build_with_budget(self):
        self._login()
        response = self.client.post(
            reverse("pcbuilder:my_builds"),
            {
                "action": "create",
                "name": "Office PC",
                "budget": "2500.50",
            },
        )
        self.assertEqual(response.status_code, 302)
        created = PCBuild.objects.get(user=self.user, name="Office PC")
        self.assertEqual(created.budget, Decimal("2500.50"))

    def test_invalid_budget_is_rejected(self):
        self._login()
        response = self.client.post(
            reverse("pcbuilder:my_builds"),
            {
                "action": "create",
                "name": "Bad Budget",
                "budget": "-10",
            },
            follow=True,
        )
        self.assertContains(response, "valid budget")
        self.assertFalse(
            PCBuild.objects.filter(name="Bad Budget").exists()
        )

    def test_database_rejects_negative_build_budget(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            PCBuild.objects.create(
                user=self.user,
                name="Invalid build",
                budget=Decimal("-1.00"),
            )

    def test_add_component_and_prevent_duplicate(self):
        self._login()
        url = reverse("pcbuilder:build_detail", args=[self.build.id])

        first = self.client.post(url, {
            "action": "add",
            "category": "cpu",
            "product": str(self.cpu.id),
            "quantity": "1",
        })
        second = self.client.post(url, {
            "action": "add",
            "category": "cpu",
            "product": str(self.cpu.id),
            "quantity": "1",
        }, follow=True)

        self.assertEqual(first.status_code, 302)
        self.assertEqual(
            BuildComponent.objects.filter(build=self.build).count(),
            1,
        )
        self.assertContains(second, "already been added")
        self.cpu.refresh_from_db()
        self.assertEqual(self.cpu.stock_quantity, 10)

    def test_ajax_add_component_returns_component_html(self):
        self._login()
        url = reverse("pcbuilder:build_detail", args=[self.build.id])

        response = self.client.post(
            url,
            {
                "action": "add",
                "category": "cpu",
                "product": str(self.cpu.id),
                "quantity": "1",
            },
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["success"])
        self.assertIn("has been added", data["message"])
        self.assertIn("component_html", data)
        self.assertIn("Ryzen CPU", data["component_html"])
        self.assertEqual(
            BuildComponent.objects.filter(build=self.build).count(),
            1,
        )

    def test_ajax_add_success_does_not_queue_page_message(self):
        self._login()
        url = reverse("pcbuilder:build_detail", args=[self.build.id])
        ajax = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}

        self.client.post(url, {
            "action": "add",
            "category": "cpu",
            "product": str(self.cpu.id),
            "quantity": "1",
        }, **ajax)

        page = self.client.get(url)
        self.assertNotContains(page, "has been added to your PC build")

    def test_ajax_add_error_returns_json(self):
        self._login()
        url = reverse("pcbuilder:build_detail", args=[self.build.id])
        ajax = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}
        payload = {
            "action": "add",
            "category": "cpu",
            "product": str(self.cpu.id),
            "quantity": "1",
        }

        self.client.post(url, payload, **ajax)
        response = self.client.post(url, payload, **ajax)

        self.assertEqual(response.status_code, 400)
        data = response.json()
        self.assertFalse(data["success"])
        self.assertIn("already been added", data["message"])

        page = self.client.get(url)
        self.assertNotContains(page, "already been added")

    def test_component_changes_bump_build_updated_at(self):
        self._login()
        url = reverse("pcbuilder:build_detail", args=[self.build.id])
        before = self.build.updated_at

        self.client.post(url, {
            "action": "add",
            "category": "cpu",
            "product": str(self.cpu.id),
            "quantity": "1",
        }, HTTP_X_REQUESTED_WITH="XMLHttpRequest")

        self.build.refresh_from_db()
        self.assertGreater(self.build.updated_at, before)

    def test_non_whole_quantity_gets_clear_message(self):
        self._login()
        url = reverse("pcbuilder:build_detail", args=[self.build.id])
        ajax = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}

        for value in ("1.5", "abc", ""):
            with self.subTest(value=value):
                response = self.client.post(url, {
                    "action": "add",
                    "category": "ram",
                    "product": str(self.ram.id),
                    "quantity": value,
                }, **ajax)
                self.assertEqual(response.status_code, 400)
                self.assertIn("whole number", response.json()["message"])

        response = self.client.post(url, {
            "action": "add",
            "category": "ram",
            "product": str(self.ram.id),
            "quantity": "0",
        }, **ajax)
        self.assertIn("at least 1", response.json()["message"])

    def test_cannot_add_more_than_stock(self):
        self._login()
        url = reverse("pcbuilder:build_detail", args=[self.build.id])
        response = self.client.post(url, {
            "action": "add",
            "category": "ram",
            "product": str(self.ram.id),
            "quantity": "99",
        }, follow=True)

        self.assertContains(response, "currently available")
        self.assertFalse(
            BuildComponent.objects.filter(build=self.build).exists()
        )

    def test_builder_categories_use_shop_names(self):
        self._login()
        url = reverse("pcbuilder:build_detail", args=[self.build.id])
        page = self.client.get(url)

        for label in ("Processors", "Memory", "Graphics Cards", "Peripherals"):
            self.assertContains(page, f">{label}</option>")
        for old_label in (">CPU</option>", ">Monitor</option>", ">Keyboard</option>"):
            self.assertNotContains(page, old_label)

    def test_optional_peripheral_can_be_added(self):
        self._login()
        url = reverse("pcbuilder:build_detail", args=[self.build.id])
        response = self.client.post(url, {
            "action": "add",
            "category": "peripherals",
            "product": str(self.monitor.id),
            "quantity": "2",
        })
        self.assertEqual(response.status_code, 302)
        component = BuildComponent.objects.get(
            build=self.build,
            product=self.monitor,
        )
        self.assertEqual(component.quantity, 2)

    def test_add_build_to_cart_handles_inactive_saved_component(self):
        BuildComponent.objects.create(
            build=self.build,
            product=self.cpu,
            category="cpu",
            quantity=1,
        )
        Product.objects.filter(pk=self.cpu.pk).update(is_active=False)
        self._login()

        response = self.client.post(
            reverse("pcbuilder:add-build-to-cart", args=[self.build.pk]),
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "no longer available")
        self.assertFalse(CartItem.objects.filter(user=self.user).exists())

    def test_ajax_quantity_update_returns_budget_fields(self):
        component = BuildComponent.objects.create(
            build=self.build,
            product=self.ram,
            category="ram",
            quantity=1,
        )
        self._login()
        url = reverse("pcbuilder:build_detail", args=[self.build.id])
        response = self.client.post(
            url,
            {
                "action": "update",
                "component_id": str(component.id),
                "quantity": "2",
            },
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["success"])
        self.assertEqual(data["subtotal"], "400.00")
        self.assertEqual(data["total_price"], "400.00")
        self.assertEqual(data["remaining_budget"], "2600.00")
        self.assertEqual(data["budget_remaining"], "2600.00")
        self.assertEqual(data["component_count"], 1)
        self.assertIn("budget_usage_percentage", data)
        self.ram.refresh_from_db()
        self.assertEqual(self.ram.stock_quantity, 10)

    def test_ajax_remove_updates_component_count(self):
        component = BuildComponent.objects.create(
            build=self.build,
            product=self.ram,
            category="ram",
            quantity=1,
        )
        self._login()
        url = reverse("pcbuilder:build_detail", args=[self.build.id])
        response = self.client.post(
            url,
            {
                "action": "remove",
                "component_id": str(component.id),
            },
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        data = response.json()
        self.assertTrue(data["success"])
        self.assertEqual(data["component_count"], 0)
        self.assertEqual(data["total_price"], "0.00")
        self.assertFalse(
            BuildComponent.objects.filter(id=component.id).exists()
        )

    def test_ajax_budget_update(self):
        self._login()
        url = reverse("pcbuilder:build_detail", args=[self.build.id])
        response = self.client.post(
            url,
            {
                "action": "update_budget",
                "budget": "4500.00",
            },
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        data = response.json()
        self.assertTrue(data["success"])
        self.assertEqual(data["budget"], "4500.00")
        self.build.refresh_from_db()
        self.assertEqual(self.build.budget, Decimal("4500.00"))

    def test_compatibility_socket_mismatch_and_missing_spec(self):
        intel_cpu = self._make_product(
            "Intel CPU",
            "CPU",
            "600.00",
            cpu_socket="LGA1700",
        )
        BuildComponent.objects.create(
            build=self.build,
            product=intel_cpu,
            category="cpu",
            quantity=1,
        )
        BuildComponent.objects.create(
            build=self.build,
            product=self.motherboard,
            category="motherboard",
            quantity=1,
        )

        report = check_build_compatibility(self.build)
        self.assertEqual(report["status"], "Incompatible")
        self.assertTrue(
            any("socket" in item["message"].lower() for item in report["results"])
        )

        no_spec_build = PCBuild.objects.create(
            user=self.user,
            name="Empty Specs",
        )
        bare_cpu = Product.objects.create(
            name="Bare CPU",
            brand=self.brand,
            category=self.categories["CPU"],
            price=Decimal("100.00"),
            stock_quantity=5,
        )
        BuildComponent.objects.create(
            build=no_spec_build,
            product=bare_cpu,
            category="cpu",
            quantity=1,
        )
        BuildComponent.objects.create(
            build=no_spec_build,
            product=self.motherboard,
            category="motherboard",
            quantity=1,
        )
        missing_report = check_build_compatibility(no_spec_build)
        self.assertEqual(missing_report["status"], "Warning")

    def test_compatible_build_includes_compatible_results(self):
        BuildComponent.objects.create(
            build=self.build, product=self.cpu, category="cpu", quantity=1
        )
        BuildComponent.objects.create(
            build=self.build,
            product=self.motherboard,
            category="motherboard",
            quantity=1,
        )
        BuildComponent.objects.create(
            build=self.build, product=self.ram, category="ram", quantity=2
        )
        BuildComponent.objects.create(
            build=self.build, product=self.gpu, category="gpu", quantity=1
        )
        BuildComponent.objects.create(
            build=self.build, product=self.storage, category="storage", quantity=1
        )
        BuildComponent.objects.create(
            build=self.build, product=self.psu, category="psu", quantity=1
        )
        BuildComponent.objects.create(
            build=self.build, product=self.case, category="case", quantity=1
        )

        report = check_build_compatibility(self.build)
        self.assertEqual(report["status"], "Compatible")
        self.assertTrue(
            any(item["status"] == "Compatible" for item in report["results"])
        )

    def _add(self, product, category, quantity=1, build=None):
        return BuildComponent.objects.create(
            build=build or self.build,
            product=product,
            category=category,
            quantity=quantity,
        )

    def _results_with_title(self, report, title):
        return [item for item in report["results"] if item["title"] == title]

    def test_psu_uses_highest_recommendation_not_sum(self):
        # CPU 120W + GPU 650W would wrongly need 770W if the values were added.
        psu_750 = self._make_product(
            "750W PSU", "Power Supply", "150.00", psu_wattage=750
        )
        self._add(self.cpu, "cpu")
        self._add(self.gpu, "gpu")
        self._add(psu_750, "psu")

        report = check_build_compatibility(self.build)
        power = self._results_with_title(report, "Power Supply")

        self.assertEqual([item["status"] for item in power], ["Compatible"])
        self.assertIn("650W", power[0]["message"])

    def test_psu_below_highest_recommendation_is_incompatible(self):
        psu_550 = self._make_product(
            "550W PSU", "Power Supply", "100.00", psu_wattage=550
        )
        self._add(self.gpu, "gpu")
        self._add(psu_550, "psu")

        report = check_build_compatibility(self.build)
        power = self._results_with_title(report, "Power Supply")

        self.assertEqual([item["status"] for item in power], ["Incompatible"])

    def test_ram_kit_counts_every_stick_against_slots(self):
        kit = self._make_product(
            "DDR5 2x16 Kit",
            "RAM",
            "300.00",
            ram_generation="DDR5",
            ram_capacity_gb=32,
            ram_module_count=2,
        )
        self._add(self.motherboard, "motherboard")
        self._add(kit, "ram", quantity=3)

        report = check_build_compatibility(self.build)
        slots = self._results_with_title(report, "RAM Slots")

        # 3 kits x 2 sticks = 6 sticks on a 4-slot motherboard.
        self.assertEqual([item["status"] for item in slots], ["Incompatible"])

    def test_micro_atx_matches_matx_case(self):
        micro_board = self._make_product(
            "B650M Board",
            "Motherboard",
            "350.00",
            motherboard_socket="AM5",
            motherboard_form_factor="Micro-ATX",
        )
        self.case.hardware_spec.case_supported_form_factors = ["ATX", "mATX"]
        self.case.hardware_spec.save()
        self._add(micro_board, "motherboard")
        self._add(self.case, "case")

        report = check_build_compatibility(self.build)
        form = self._results_with_title(report, "Form Factor")

        self.assertEqual([item["status"] for item in form], ["Compatible"])

    def test_cpu_without_stock_cooler_warns_until_cooler_added(self):
        spec = self.cpu.hardware_spec
        spec.cpu_includes_cooler = False
        spec.save()
        self._add(self.cpu, "cpu")

        report = check_build_compatibility(self.build)
        self.assertTrue(self._results_with_title(report, "CPU Cooler"))

        cooler = self._make_product(
            "Tower Cooler",
            "CPU Cooler",
            "120.00",
            cooler_supported_sockets=["AM5"],
            cooler_height_mm=155,
        )
        self._add(cooler, "cpu_cooler")

        report = check_build_compatibility(self.build)
        self.assertFalse(
            any(
                "stock cooler" in item["message"]
                for item in report["results"]
            )
        )

    def test_cpu_without_integrated_graphics_needs_gpu(self):
        spec = self.cpu.hardware_spec
        spec.cpu_integrated_graphics = False
        spec.save()
        self._add(self.cpu, "cpu")

        report = check_build_compatibility(self.build)
        output = self._results_with_title(report, "Graphics Output")
        self.assertEqual([item["status"] for item in output], ["Incompatible"])

        self._add(self.gpu, "gpu")
        report = check_build_compatibility(self.build)
        self.assertFalse(self._results_with_title(report, "Graphics Output"))

    def test_products_in_alias_categories_can_be_added(self):
        processors, _ = Category.objects.get_or_create(name="Processors")
        alias_cpu = Product.objects.create(
            name="Alias Category CPU",
            brand=self.brand,
            category=processors,
            price=Decimal("700.00"),
            stock_quantity=5,
            is_active=True,
        )
        self._login()
        url = reverse("pcbuilder:build_detail", args=[self.build.id])

        page = self.client.get(url)
        self.assertContains(page, "Alias Category CPU")

        response = self.client.post(url, {
            "action": "add",
            "category": "cpu",
            "product": str(alias_cpu.id),
            "quantity": "1",
        }, HTTP_X_REQUESTED_WITH="XMLHttpRequest")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            BuildComponent.objects.filter(
                build=self.build, product=alias_cpu, category="cpu"
            ).exists()
        )

    def test_fan_size_string_json_does_not_crash(self):
        fan = self._make_product(
            "120mm Fan",
            "Case Fan",
            "30.00",
            fan_size_mm=120,
        )
        self.case.hardware_spec.case_supported_fan_sizes = ["120", "140"]
        self.case.hardware_spec.case_fan_mounts = {"120": 2}
        self.case.hardware_spec.save()

        BuildComponent.objects.create(
            build=self.build, product=self.case, category="case", quantity=1
        )
        BuildComponent.objects.create(
            build=self.build, product=fan, category="case_fan", quantity=1
        )

        report = check_build_compatibility(self.build)
        self.assertNotEqual(report["status"], "")
        self.assertTrue(
            any("fan" in item["title"].lower() for item in report["results"])
        )
