
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, include

from core.views import home_view


urlpatterns = [
    # Homepage
    path("", home_view, name="home"),

    # Admin
    path("admin/", admin.site.urls),

    # Accounts - M1
    path("accounts/", include("accounts.urls")),

    # Products
    path("products/", include("products.urls")),
    path("api/products/", include("products.api_urls")),

    # Orders and Checkout
    path("orders/", include("orders.urls")),

    # PC Builder - M4
    path("pc-builder/", include("pcbuilder.urls")),

    # Discovery
    path("discovery/", include("discovery.urls")),

    # Warranty
    path("warranty/", include("warranty.urls")),
]


# Media files during development
if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT
    )
