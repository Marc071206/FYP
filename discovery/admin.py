from django.contrib import admin

from .models import FinderPreference, WishlistItem


@admin.register(WishlistItem)
class WishlistItemAdmin(admin.ModelAdmin):
    list_display = ("user", "product", "target_price", "added_at")
    list_filter = ("added_at",)
    search_fields = ("user__username", "user__email", "product__name")


@admin.register(FinderPreference)
class FinderPreferenceAdmin(admin.ModelAdmin):
    list_display = ("user", "use_case", "category", "brand", "max_budget", "created_at")
    list_filter = ("use_case", "created_at")