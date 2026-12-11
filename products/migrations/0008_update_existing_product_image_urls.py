from django.db import migrations


PRODUCT_IMAGE_URLS = {
    "AMD Ryzen 5 7600": "/static/img/products/amd-ryzen-5-7600.png",
    "ASUS RTX 4060 Dual": "/static/img/products/asus-dual-rtx-4060.png",
}


def update_existing_product_image_urls(apps, schema_editor):
    Product = apps.get_model("products", "Product")
    database = schema_editor.connection.alias

    for name, image_url in PRODUCT_IMAGE_URLS.items():
        Product.objects.using(database).filter(name=name).update(
            image_url=image_url
        )


class Migration(migrations.Migration):

    dependencies = [
        ("products", "0007_alter_product_image_url_alter_productimage_image_url"),
    ]

    operations = [
        migrations.RunPython(
            update_existing_product_image_urls,
            migrations.RunPython.noop,
        ),
    ]
