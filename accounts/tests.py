
from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from django.contrib.auth import get_user_model
from django.conf import settings

from .models import Voucher, UserVoucher
from .forms import RegistrationForm, ProfileForm


User = get_user_model()


# ==========================================
# Shared Test Setup
# ==========================================

class AccountTestBase(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="testcustomer",
            email="customer@example.com",
            password="OldStrongPass!938",
            role="customer",
            phone="0123456789",
            total_spending=Decimal("0.00"),
            membership_level="bronze",
            points=1000
        )


# ==========================================
# 1. Registration Form Tests
# ==========================================

class RegistrationFormTests(TestCase):

    def test_valid_registration_form(self):
        form = RegistrationForm(data={
            "username": "newcustomer",
            "email": "newcustomer@example.com",
            "phone": "0123456789",
            "password1": "StrongPass!9284",
            "password2": "StrongPass!9284",
        })

        self.assertTrue(form.is_valid(), form.errors)

    def test_invalid_email(self):
        form = RegistrationForm(data={
            "username": "newcustomer",
            "email": "invalid-email",
            "phone": "0123456789",
            "password1": "StrongPass!9284",
            "password2": "StrongPass!9284",
        })

        self.assertFalse(form.is_valid())
        self.assertIn("email", form.errors)

    def test_duplicate_email(self):
        User.objects.create_user(
            username="existinguser",
            email="existing@example.com",
            password="StrongPass!9284"
        )

        form = RegistrationForm(data={
            "username": "newcustomer",
            "email": "existing@example.com",
            "phone": "0123456789",
            "password1": "StrongPass!9284",
            "password2": "StrongPass!9284",
        })

        self.assertFalse(form.is_valid())
        self.assertIn("email", form.errors)

    def test_password_mismatch(self):
        form = RegistrationForm(data={
            "username": "newcustomer",
            "email": "newcustomer@example.com",
            "phone": "0123456789",
            "password1": "StrongPass!9284",
            "password2": "DifferentPass!9284",
        })

        self.assertFalse(form.is_valid())
        self.assertIn("password2", form.errors)

    def test_weak_password(self):
        form = RegistrationForm(data={
            "username": "newcustomer",
            "email": "newcustomer@example.com",
            "phone": "0123456789",
            "password1": "123",
            "password2": "123",
        })

        self.assertFalse(form.is_valid())
        self.assertIn("password2", form.errors)

    def test_invalid_phone_number(self):
        form = RegistrationForm(data={
            "username": "newcustomer",
            "email": "newcustomer@example.com",
            "phone": "abc123",
            "password1": "StrongPass!9284",
            "password2": "StrongPass!9284",
        })

        self.assertFalse(form.is_valid())
        self.assertIn("phone", form.errors)


# ==========================================
# 2. Registration View Tests
# ==========================================

class RegistrationViewTests(TestCase):

    def test_registration_page_loads(self):
        response = self.client.get(reverse("register"))

        self.assertEqual(response.status_code, 200)

    def test_successful_registration(self):
        response = self.client.post(reverse("register"), {
            "username": "newcustomer",
            "email": "newcustomer@example.com",
            "phone": "0123456789",
            "password1": "StrongPass!9284",
            "password2": "StrongPass!9284",
        })

        self.assertRedirects(response, reverse("login"))

        self.assertTrue(
            User.objects.filter(username="newcustomer").exists()
        )


# ==========================================
# 3. Login Tests
# ==========================================

class LoginTests(AccountTestBase):

    def test_login_page_loads(self):
        response = self.client.get(reverse("login"))

        self.assertEqual(response.status_code, 200)

    def test_successful_login(self):
        response = self.client.post(reverse("login"), {
            "username": "testcustomer",
            "password": "OldStrongPass!938",
        })

        self.assertRedirects(response, reverse("dashboard"))

        self.assertTrue(
            self.client.session.get("_auth_user_id")
        )

    def test_login_with_wrong_password(self):
        response = self.client.post(reverse("login"), {
            "username": "testcustomer",
            "password": "WrongPassword123!",
        })

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            self.client.session.get("_auth_user_id")
        )

    def test_login_expires_when_remember_me_is_not_selected(self):
        self.client.post(reverse("login"), {
            "username": "testcustomer",
            "password": "OldStrongPass!938",
        })

        session = self.client.session
        self.assertTrue(session.get_expire_at_browser_close())

    def test_remember_me_keeps_login_after_browser_close(self):
        self.client.post(reverse("login"), {
            "username": "testcustomer",
            "password": "OldStrongPass!938",
            "remember_me": "on",
        })

        session = self.client.session
        self.assertFalse(session.get_expire_at_browser_close())
        self.assertEqual(session.get_expiry_age(), settings.SESSION_COOKIE_AGE)

    def test_login_without_remember_me_guards_pages(self):
        self.client.post(reverse("login"), {
            "username": "testcustomer",
            "password": "OldStrongPass!938",
        })

        self.assertTrue(self.client.session.get("session_tab_guard"))
        page = self.client.get(reverse("dashboard"))
        self.assertContains(page, 'data-session-guard="1"')
        self.assertContains(page, 'name="csrf-token"')

    def test_remember_me_does_not_guard_pages(self):
        self.client.post(reverse("login"), {
            "username": "testcustomer",
            "password": "OldStrongPass!938",
            "remember_me": "on",
        })

        self.assertFalse(self.client.session.get("session_tab_guard"))
        page = self.client.get(reverse("dashboard"))
        self.assertNotContains(page, "data-session-guard")


# ==========================================
# 4. Profile Form Tests
# ==========================================

class ProfileFormTests(AccountTestBase):

    def test_valid_profile_form(self):
        form = ProfileForm(
            data={
                "username": "updatedcustomer",
                "email": "updated@example.com",
                "phone": "01122334455",
            },
            instance=self.user
        )

        self.assertTrue(form.is_valid(), form.errors)

    def test_duplicate_email_in_profile(self):
        User.objects.create_user(
            username="anotheruser",
            email="another@example.com",
            password="StrongPass!9284"
        )

        form = ProfileForm(
            data={
                "username": "testcustomer",
                "email": "another@example.com",
                "phone": "0123456789",
            },
            instance=self.user
        )

        self.assertFalse(form.is_valid())
        self.assertIn("email", form.errors)

    def test_user_can_keep_own_email(self):
        form = ProfileForm(
            data={
                "username": "testcustomer",
                "email": "customer@example.com",
                "phone": "0123456789",
            },
            instance=self.user
        )

        self.assertTrue(form.is_valid(), form.errors)

    def test_profile_rejects_invalid_phone(self):
        form = ProfileForm(
            data={
                "username": "testcustomer",
                "email": "customer@example.com",
                "phone": "abc123",
            },
            instance=self.user
        )

        self.assertFalse(form.is_valid())
        self.assertIn("phone", form.errors)


# ==========================================
# 5. Profile View Tests
# ==========================================

class ProfileViewTests(AccountTestBase):

    def test_profile_requires_login(self):
        response = self.client.get(reverse("profile"))

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('profile')}"
        )

    def test_update_profile(self):
        self.client.force_login(self.user)

        response = self.client.post(reverse("profile"), {
            "username": "updatedcustomer",
            "email": "updated@example.com",
            "phone": "01122334455",
        })

        self.assertRedirects(response, reverse("profile"))

        self.user.refresh_from_db()

        self.assertEqual(self.user.username, "updatedcustomer")
        self.assertEqual(self.user.email, "updated@example.com")
        self.assertEqual(self.user.phone, "01122334455")

    def test_profile_success_message_shown_once(self):
        self.client.force_login(self.user)

        response = self.client.post(reverse("profile"), {
            "username": self.user.username,
            "email": "once@example.com",
            "phone": "",
        }, follow=True)

        self.assertContains(
            response,
            "Your profile has been updated successfully!",
            count=1,
        )


# ==========================================
# 6. Membership Tests
# ==========================================

class MembershipTests(AccountTestBase):

    def test_bronze_membership(self):
        self.user.total_spending = Decimal("500.00")

        level = self.user.update_membership_level()

        self.assertEqual(level, "bronze")
        self.assertEqual(self.user.get_membership_discount(), 0)

    def test_silver_membership(self):
        self.user.total_spending = Decimal("1000.00")

        level = self.user.update_membership_level()

        self.assertEqual(level, "silver")
        self.assertEqual(self.user.get_membership_discount(), 2)

    def test_gold_membership(self):
        self.user.total_spending = Decimal("3000.00")

        level = self.user.update_membership_level()

        self.assertEqual(level, "gold")
        self.assertEqual(self.user.get_membership_discount(), 5)

    def test_platinum_membership(self):
        self.user.total_spending = Decimal("6000.00")

        level = self.user.update_membership_level()

        self.assertEqual(level, "platinum")
        self.assertEqual(self.user.get_membership_discount(), 8)

    def test_spending_to_next_level(self):
        self.user.total_spending = Decimal("3500.00")
        self.user.update_membership_level()

        remaining = self.user.get_spending_to_next_level()

        self.assertEqual(remaining, Decimal("2500.00"))

    def test_platinum_has_no_next_level_requirement(self):
        self.user.total_spending = Decimal("6000.00")
        self.user.update_membership_level()

        self.assertEqual(
            self.user.get_spending_to_next_level(),
            Decimal("0")
        )


# ==========================================
# 7. Reward Points Tests
# ==========================================

class RewardPointsTests(AccountTestBase):

    def test_add_points_from_spending(self):
        earned_points = self.user.add_points(Decimal("250.50"))

        self.user.refresh_from_db()

        self.assertEqual(earned_points, 250)
        self.assertEqual(self.user.points, 1250)

    def test_add_points_with_zero_amount(self):
        earned_points = self.user.add_points(Decimal("0"))

        self.user.refresh_from_db()

        self.assertEqual(earned_points, 0)
        self.assertEqual(self.user.points, 1000)

    def test_add_points_with_negative_amount(self):
        earned_points = self.user.add_points(Decimal("-50"))

        self.user.refresh_from_db()

        self.assertEqual(earned_points, 0)
        self.assertEqual(self.user.points, 1000)


# ==========================================
# 8. Voucher Redemption Tests
# ==========================================

class VoucherTests(AccountTestBase):

    def setUp(self):
        super().setUp()

        self.voucher = Voucher.objects.create(
            code="TEST100",
            description="Test discount voucher",
            discount_amount=Decimal("100.00"),
            points_cost=500,
            expiry_date=timezone.localdate() + timedelta(days=30),
            is_active=True
        )

        self.client.force_login(self.user)

    def test_available_vouchers_page(self):
        response = self.client.get(reverse("available_vouchers"))

        self.assertEqual(response.status_code, 200)

    def test_available_vouchers_include_only_current_membership_and_general(self):
        bronze_voucher = Voucher.objects.create(
            code="BRONZE10",
            discount_amount=Decimal("10.00"),
            points_cost=100,
            membership_level="bronze",
            expiry_date=timezone.localdate() + timedelta(days=30),
        )
        gold_voucher = Voucher.objects.create(
            code="GOLD50",
            discount_amount=Decimal("50.00"),
            points_cost=400,
            membership_level="gold",
            expiry_date=timezone.localdate() + timedelta(days=30),
        )

        response = self.client.get(reverse("available_vouchers"))
        voucher_ids = {voucher.pk for voucher in response.context["vouchers"]}

        self.assertIn(self.voucher.pk, voucher_ids)
        self.assertIn(bronze_voucher.pk, voucher_ids)
        self.assertNotIn(gold_voucher.pk, voucher_ids)

    def test_successful_voucher_redemption(self):
        response = self.client.post(
            reverse("redeem_voucher", args=[self.voucher.id])
        )

        self.assertRedirects(response, reverse("my_vouchers"))

        self.user.refresh_from_db()

        self.assertEqual(self.user.points, 500)

        self.assertTrue(
            UserVoucher.objects.filter(
                user=self.user,
                voucher=self.voucher,
                status="available"
            ).exists()
        )

    def test_insufficient_points(self):
        self.user.points = 100
        self.user.save()

        response = self.client.post(
            reverse("redeem_voucher", args=[self.voucher.id])
        )

        self.assertRedirects(response, reverse("available_vouchers"))

        self.user.refresh_from_db()

        self.assertEqual(self.user.points, 100)

        self.assertFalse(
            UserVoucher.objects.filter(
                user=self.user,
                voucher=self.voucher
            ).exists()
        )

    def test_membership_voucher_cannot_be_redeemed_by_other_level(self):
        self.voucher.membership_level = "gold"
        self.voucher.save(update_fields=["membership_level"])

        response = self.client.post(
            reverse("redeem_voucher", args=[self.voucher.id])
        )

        self.assertRedirects(response, reverse("available_vouchers"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.points, 1000)
        self.assertFalse(
            UserVoucher.objects.filter(
                user=self.user,
                voucher=self.voucher,
            ).exists()
        )

    def test_expired_voucher_cannot_be_redeemed(self):
        self.voucher.expiry_date = timezone.localdate() - timedelta(days=1)
        self.voucher.save()

        response = self.client.post(
            reverse("redeem_voucher", args=[self.voucher.id])
        )

        self.assertRedirects(response, reverse("available_vouchers"))

        self.user.refresh_from_db()

        self.assertEqual(self.user.points, 1000)

        self.assertFalse(
            UserVoucher.objects.filter(
                user=self.user,
                voucher=self.voucher
            ).exists()
        )

    def test_inactive_voucher_cannot_be_redeemed(self):
        self.voucher.is_active = False
        self.voucher.save()

        response = self.client.post(
            reverse("redeem_voucher", args=[self.voucher.id])
        )

        self.assertRedirects(response, reverse("available_vouchers"))

        self.user.refresh_from_db()

        self.assertEqual(self.user.points, 1000)

    def test_duplicate_voucher_redemption(self):
        UserVoucher.objects.create(
            user=self.user,
            voucher=self.voucher
        )

        response = self.client.post(
            reverse("redeem_voucher", args=[self.voucher.id])
        )

        self.assertRedirects(response, reverse("available_vouchers"))

        self.user.refresh_from_db()

        self.assertEqual(self.user.points, 1000)

        self.assertEqual(
            UserVoucher.objects.filter(
                user=self.user,
                voucher=self.voucher
            ).count(),
            1
        )

    def test_my_vouchers_page(self):
        response = self.client.get(reverse("my_vouchers"))

        self.assertEqual(response.status_code, 200)

    def test_get_request_cannot_redeem_voucher(self):
        response = self.client.get(
            reverse("redeem_voucher", args=[self.voucher.id])
        )

        self.assertEqual(response.status_code, 405)


# ==========================================
# 9. Account Deactivation Tests
# ==========================================

class AccountDeactivationTests(AccountTestBase):

    def test_deactivation_requires_login(self):
        response = self.client.get(reverse("deactivate_account"))

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('deactivate_account')}"
        )

    def test_customer_can_deactivate_account(self):
        self.client.force_login(self.user)

        response = self.client.post(reverse("deactivate_account"))

        self.assertRedirects(response, reverse("login"))

        self.user.refresh_from_db()

        self.assertFalse(self.user.is_active)

    def test_admin_cannot_deactivate_account(self):
        admin_user = User.objects.create_user(
            username="adminuser",
            email="admin@example.com",
            password="StrongPass!9284",
            role="admin"
        )

        self.client.force_login(admin_user)

        response = self.client.post(reverse("deactivate_account"))

        admin_user.refresh_from_db()

        self.assertTrue(admin_user.is_active)
