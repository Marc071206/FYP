import os
import re
import time
from urllib.parse import urlparse

from playwright.sync_api import Page, expect


BASE_URL = os.getenv("APP_URL", "http://127.0.0.1:8000").rstrip("/")


def _start_error_capture(page: Page):
    console_errors = []
    page_errors = []
    failed_local_resources = []

    page.on(
        "console",
        lambda message: console_errors.append(message.text)
        if message.type == "error"
        else None,
    )
    page.on("pageerror", lambda error: page_errors.append(str(error)))

    def on_response(response):
        if response.status >= 400:
            parsed = urlparse(response.url)
            if parsed.hostname in ("127.0.0.1", "localhost"):
                failed_local_resources.append((response.status, response.url))

    page.on("response", on_response)
    return console_errors, page_errors, failed_local_resources


def _assert_no_app_errors(console_errors, page_errors, failed_resources):
    unexpected_resources = [
        (status, url)
        for status, url in failed_resources
        if not url.endswith("/favicon.ico")
    ]
    real_console_errors = [
        error
        for error in console_errors
        if not (
            not unexpected_resources
            and "Failed to load resource" in error
            and "404" in error
        )
    ]
    assert unexpected_resources == []
    assert real_console_errors == []
    assert page_errors == []


def test_complete_customer_journey(page: Page):
    page.set_default_timeout(5_000)
    page.set_default_navigation_timeout(10_000)
    console_errors, page_errors, failed_resources = _start_error_capture(page)
    suffix = str(int(time.time()))
    username = f"e2e_customer_{suffix}"
    email = f"{username}@example.com"
    password = "StrongPass!9284"

    # 1. Homepage and navigation
    page.goto(BASE_URL, wait_until="domcontentloaded")
    expect(page).to_have_title(re.compile("TECHSTORE"))
    expect(page.locator("body")).not_to_be_empty()
    expect(page.get_by_role("link", name="Shop", exact=True)).to_be_visible()

    # 2. Registration format validation, then valid registration
    page.goto(f"{BASE_URL}/accounts/register/", wait_until="domcontentloaded")
    page.fill("#id_username", username)
    page.fill("#id_email", email)
    page.fill("#id_phone", "abc123")
    page.fill("#id_password1", password)
    page.fill("#id_password2", password)
    page.get_by_role("button", name="Create Account").click()
    expect(page).to_have_url(re.compile(r"/accounts/register/"))

    page.fill("#id_phone", "0123456789")
    page.fill("#id_password1", password)
    page.fill("#id_password2", password)
    page.get_by_role("button", name="Create Account").click()
    expect(page).to_have_url(re.compile(r"/accounts/login/"))

    # 3. Login
    page.fill("#id_username", username)
    page.fill("#id_password", password)
    page.get_by_role("button", name="Login", exact=True).click()
    expect(page).to_have_url(re.compile(r"/accounts/dashboard/"))
    expect(page.get_by_role("heading", name=re.compile(username))).to_be_visible()

    # 4. Product search and add to cart
    page.goto(f"{BASE_URL}/products/?q=ASUS", wait_until="domcontentloaded")
    expect(page.locator(".product-card").first).to_be_visible()
    page.locator(".product-card h3 a").first.click()
    expect(page).to_have_url(re.compile(r"/products/\d+/"))
    product_id = page.locator(
        "form.detail-buy-form input[name='product_id']"
    ).get_attribute("value")
    csrf_token = page.locator(
        "form.detail-buy-form input[name='csrfmiddlewaretoken']"
    ).get_attribute("value")
    response = page.request.post(
        f"{BASE_URL}/orders/bag/add/",
        form={
            "csrfmiddlewaretoken": csrf_token,
            "product_id": product_id,
            "quantity": "1",
        },
        headers={"Referer": page.url},
        max_redirects=0,
    )
    assert response.status == 302
    page.goto(f"{BASE_URL}/orders/bag/", wait_until="domcontentloaded")
    expect(page).to_have_url(re.compile(r"/orders/bag/"))
    expect(page.locator(".cart-row").first).to_be_visible()

    # 5. Address format validation, then valid address
    page.goto(f"{BASE_URL}/orders/address-book/", wait_until="domcontentloaded")
    page.fill("#recipient", "E2E Customer")
    page.fill("#phone", "abc123")
    page.fill("#address-line", "1 Test Street")
    page.fill("#city", "Kuala Lumpur")
    page.fill("#state", "Wilayah Persekutuan")
    page.fill("#postcode", "50000")
    page.fill("#country", "Malaysia")
    page.get_by_role("button", name="Save address", exact=True).click()
    expect(page).to_have_url(re.compile(r"/orders/address-book/"))

    page.fill("#recipient", "E2E Customer")
    page.fill("#phone", "0123456789")
    page.fill("#address-line", "1 Test Street")
    page.fill("#city", "Kuala Lumpur")
    page.fill("#state", "Wilayah Persekutuan")
    page.fill("#postcode", "50000")
    page.fill("#country", "Malaysia")
    page.get_by_role("button", name="Save address", exact=True).click()
    expect(page).to_have_url(re.compile(r"/orders/address-book/"))
    expect(page.get_by_role("heading", name=re.compile("E2E Customer"))).to_be_visible()

    # 6. Checkout and pending order creation
    page.goto(f"{BASE_URL}/orders/checkout-page/", wait_until="domcontentloaded")
    expect(page.locator("#address")).to_be_visible()
    page.locator(".slide-confirm-range").evaluate(
        "slider => { slider.value = '100'; slider.dispatchEvent(new Event('input', { bubbles: true })); }"
    )
    expect(page).to_have_url(re.compile(r"/orders/purchase/\d+/"))
    expect(page.get_by_text("Delivery address", exact=True)).to_be_visible()
    expect(page.get_by_role("heading", name=re.compile("Pending payment"))).to_be_visible()

    # 7. PC Builder create flow
    page.goto(f"{BASE_URL}/pc-builder/", wait_until="domcontentloaded")
    build_name = f"E2E Build {suffix}"
    page.fill("#build-name", build_name)
    page.fill("#build-budget", "3500")
    page.get_by_role("button", name="Create Build", exact=True).click()
    expect(page).to_have_url(re.compile(r"/pc-builder/"))
    expect(page.get_by_text(build_name, exact=True)).to_be_visible()

    _assert_no_app_errors(console_errors, page_errors, failed_resources)


def test_missing_page_returns_404(page: Page):
    response = page.goto(
        f"{BASE_URL}/this-page-does-not-exist/",
        wait_until="domcontentloaded",
    )
    assert response is not None
    assert response.status == 404
