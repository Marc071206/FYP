from pathlib import Path

from django.conf import settings
from django.db import migrations


def update_product_image_urls(apps, schema_editor):
    Product = apps.get_model("products", "Product")
    database = schema_editor.connection.alias
    image_directory = Path(settings.BASE_DIR) / "static" / "img" / "products"

    for product in Product.objects.using(database).only("pk", "name").iterator():
        filename = f"{product.name}.png"
        if (image_directory / filename).is_file():
            Product.objects.using(database).filter(pk=product.pk).update(
                image_url=f"/static/img/products/{filename}"
            )


class Migration(migrations.Migration):

    dependencies = [
        ("products", "0009_sync_all_demo_data"),
    ]

    operations = [
        migrations.RunPython(
            update_product_image_urls,
            migrations.RunPython.noop,
        ),
    ]
