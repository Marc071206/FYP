import json
from pathlib import Path

from django.conf import settings
from django.db import migrations


PRODUCT_IMAGE_URLS = {
    "AMD Ryzen 5 7600": "/static/img/products/amd-ryzen-5-7600.png",
    "ASUS RTX 4060 Dual": "/static/img/products/asus-dual-rtx-4060.png",
}


def sync_product_catalog(apps, schema_editor):
    base_dir = Path(settings.BASE_DIR)
    fixture_path = base_dir / "products.json"
    database = schema_editor.connection.alias
    fixture_data = json.loads(fixture_path.read_text(encoding="utf-8"))
    Category = apps.get_model("products", "Category")
    Brand = apps.get_model("products", "Brand")
    Product = apps.get_model("products", "Product")

    category_ids = {}
    brand_ids = {}
    for row in fixture_data:
        if row["model"] == "products.category":
            category, _ = Category.objects.using(database).get_or_create(
                name=row["fields"]["name"]
            )
            category_ids[row["pk"]] = category.pk
        elif row["model"] == "products.brand":
            brand, _ = Brand.objects.using(database).get_or_create(
                name=row["fields"]["name"]
            )
            brand_ids[row["pk"]] = brand.pk

    for row in fixture_data:
        if row["model"] != "products.product":
            continue
        fields = row["fields"]
        lookup = {
            "name": fields["name"],
            "brand_id": brand_ids[fields["brand"]],
            "category_id": category_ids[fields["category"]],
        }
        defaults = {
            key: value
            for key, value in fields.items()
            if key not in {"brand", "category"}
        }
        product, created = Product.objects.using(database).get_or_create(
            **lookup,
            defaults=defaults,
        )
        if not created:
            Product.objects.using(database).filter(pk=product.pk).update(**defaults)

    for name, image_url in PRODUCT_IMAGE_URLS.items():
        Product.objects.using(database).filter(name=name).update(
            image_url=image_url
        )


class Migration(migrations.Migration):

    dependencies = [
        (
            "products",
            "0008_update_existing_product_image_urls",
        ),
    ]

    operations = [
        migrations.RunPython(
            sync_product_catalog,
            migrations.RunPython.noop,
        ),
    ]
