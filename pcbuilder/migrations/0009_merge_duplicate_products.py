from django.db import migrations


# The PC builder demo data and the shop demo data each created a listing for
# the same physical part. Keep one listing per part (the shop listing, which
# has the specifications text, price history and reviews) and hide the other.
# The hidden listing is not deleted, so past orders and warranties keep it.
DUPLICATES = [
    # (listing to hide, listing to keep)
    ("AMD Ryzen 5 7600", "AMD Ryzen 5 7600 Desktop Processor"),
    ("Intel Core i7-14700K", "Intel Core i7-14700K Desktop Processor"),
    ("AMD Ryzen 7 7800X3D", "AMD Ryzen 7 7800X3D Desktop Processor"),
    (
        "NVIDIA GeForce RTX 4070 12GB",
        "NVIDIA GeForce RTX 4070 12GB Founders Edition",
    ),
    (
        "Corsair Vengeance DDR5 32GB 6000",
        "Corsair Vengeance DDR5 32GB 6000MHz Kit",
    ),
    ("ASUS ROG Strix 1TB Gen4 NVMe", "ASUS ROG Strix 1TB Gen4 NVMe SSD"),
    ("Corsair 4000D Airflow Mid-Tower", "Corsair 4000D Airflow"),
]


def merge_duplicate_products(apps, schema_editor):
    database = schema_editor.connection.alias
    Product = apps.get_model("products", "Product")
    BuildComponent = apps.get_model("pcbuilder", "BuildComponent")
    CartItem = apps.get_model("orders", "CartItem")
    WishlistItem = apps.get_model("discovery", "WishlistItem")

    products = Product.objects.using(database)

    for hide_name, keep_name in DUPLICATES:
        hidden = products.filter(name=hide_name).first()
        kept = products.filter(name=keep_name).first()

        if hidden is None or kept is None or hidden.pk == kept.pk:
            continue

        # PC builds: point at the kept listing unless the build already has it.
        for component in BuildComponent.objects.using(database).filter(
            product=hidden
        ):
            already_there = BuildComponent.objects.using(database).filter(
                build_id=component.build_id,
                product=kept,
            ).exists()
            if already_there:
                component.delete()
            else:
                component.product = kept
                component.save(update_fields=["product"])

        # Carts: merge quantities when the user already has the kept listing.
        for item in CartItem.objects.using(database).filter(product=hidden):
            existing = CartItem.objects.using(database).filter(
                user_id=item.user_id,
                product=kept,
            ).first()
            if existing:
                existing.quantity += item.quantity
                existing.save(update_fields=["quantity"])
                item.delete()
            else:
                item.product = kept
                item.save(update_fields=["product"])

        # Wishlists: one entry per product per user.
        for item in WishlistItem.objects.using(database).filter(product=hidden):
            already_there = WishlistItem.objects.using(database).filter(
                user_id=item.user_id,
                product=kept,
            ).exists()
            if already_there:
                item.delete()
            else:
                item.product = kept
                item.save(update_fields=["product"])

        # One listing now holds the stock of both.
        kept.stock_quantity += hidden.stock_quantity
        if not kept.is_active and hidden.is_active:
            kept.is_active = True
        kept.save(update_fields=["stock_quantity", "is_active"])

        hidden.stock_quantity = 0
        hidden.is_active = False
        hidden.save(update_fields=["stock_quantity", "is_active"])


class Migration(migrations.Migration):

    dependencies = [
        ("pcbuilder", "0008_fill_builder_hardware_specs"),
        ("orders", "0005_deliveryaddress_default_address_marker_and_more"),
        ("discovery", "0002_wishlistitem_wishlist_target_price_positive"),
    ]

    operations = [
        migrations.RunPython(
            merge_duplicate_products,
            migrations.RunPython.noop,
        ),
    ]
