<<<<<<< HEAD
=======

from django.conf import settings
from django.conf.urls.static import static
>>>>>>> products
from django.contrib import admin
from django.urls import path, include
from core.views import home_view

urlpatterns = [
    path("", home_view, name="home"),
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("products/", include("products.urls")),
    path("api/products/", include("products.api_urls")),
    path("orders/", include("orders.urls")),
    path("pc-builder/", include("pcbuilder.urls")),
<<<<<<< HEAD
    path("discovery/", include("discovery.urls")),
    path("warranty/", include("warranty.urls")),
]
=======
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
>>>>>>> products
