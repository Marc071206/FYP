import os
from playwright.sync_api import Page, expect

BASE_URL = os.getenv("APP_URL", "http://127.0.0.1:8000")


def test_homepage_loads_without_console_errors(page: Page):
    console_errors = []
    failed_resource_urls = []

    def on_console(msg):
        if msg.type == "error":
            console_errors.append(msg.text)

    def on_response(response):
        if response.status >= 400:
            failed_resource_urls.append(response.url)

    page.on("console", on_console)
    page.on("response", on_response)

    # 1. 打开网站首页
    page.goto(BASE_URL, wait_until="networkidle")

    # 2. 检查页面不是空白，且网页标题不为空
    expect(page.locator("body")).not_to_be_empty()
    assert len(page.title().strip()) > 0

    # 3. 只允许常见的 favicon.ico 404，其他资源或 JS 错误都要失败
    unexpected_failures = [
        url for url in failed_resource_urls if not url.endswith("/favicon.ico")
    ]
    real_console_errors = [
        error
        for error in console_errors
        if not (
            not unexpected_failures
            and "Failed to load resource" in error
            and "404" in error
        )
    ]
    assert unexpected_failures == []
    assert real_console_errors == []