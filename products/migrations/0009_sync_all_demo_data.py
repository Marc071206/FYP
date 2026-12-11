import runpy
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.db import migrations


PRODUCT_IMAGE_URLS = {
    "AMD Ryzen 5 7600": "/static/img/products/amd-ryzen-5-7600.png",
    "ASUS RTX 4060 Dual": "/static/img/products/asus-dual-rtx-4060.png",
}


def sync_all_demo_data(apps, schema_editor):
    base_dir = Path(settings.BASE_DIR)
    fixture_path = base_dir / "products.json"
    seed_script_path = base_dir / "seed_screenshot_data.py"

    call_command("loaddata", str(fixture_path), verbosity=0)

    Product = apps.get_model("products", "Product")
    database = schema_editor.connection.alias
    for name, image_url in PRODUCT_IMAGE_URLS.items():
        Product.objects.using(database).filter(name=name).update(
            image_url=image_url
        )

    runpy.run_path(str(seed_script_path), run_name="__main__")


class Migration(migrations.Migration):

    dependencies = [
        (
            "products",
            "0008_update_existing_product_image_urls",
        ),
    ]

    operations = [
        migrations.RunPython(
            sync_all_demo_data,
            migrations.RunPython.noop,
        ),
    ]
