from django.db import migrations


# The shop had two names for the same kind of part, because two sets of demo
# data were loaded. Move every product to the shop's main category name and
# remove the duplicate category once nothing uses it.
MERGE_INTO = {
    # duplicate name: category to keep
    "CPU": "Processors",
    "GPU": "Graphics Cards",
    "RAM": "Memory",
    "Monitor": "Peripherals",
    "Keyboard": "Peripherals",
    "Mouse": "Peripherals",
}


def merge_duplicate_categories(apps, schema_editor):
    database = schema_editor.connection.alias
    Category = apps.get_model("products", "Category")
    Product = apps.get_model("products", "Product")
    FinderPreference = apps.get_model("discovery", "FinderPreference")

    categories = Category.objects.using(database)

    for duplicate_name, keep_name in MERGE_INTO.items():
        duplicate = categories.filter(name=duplicate_name).first()
        if duplicate is None:
            continue

        keep, _ = categories.get_or_create(name=keep_name)
        if keep.pk == duplicate.pk:
            continue

        Product.objects.using(database).filter(category=duplicate).update(
            category=keep
        )
        FinderPreference.objects.using(database).filter(
            category=duplicate
        ).update(category=keep)

        if not Product.objects.using(database).filter(category=duplicate).exists():
            duplicate.delete()


class Migration(migrations.Migration):

    dependencies = [
        ("pcbuilder", "0010_category_labels_follow_shop"),
        ("discovery", "0002_wishlistitem_wishlist_target_price_positive"),
    ]

    operations = [
        migrations.RunPython(
            merge_duplicate_categories,
            migrations.RunPython.noop,
        ),
    ]
