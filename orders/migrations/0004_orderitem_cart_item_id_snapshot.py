from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0003_order_discount_breakdown"),
    ]

    operations = [
        migrations.AddField(
            model_name="orderitem",
            name="cart_item_id_snapshot",
            field=models.PositiveBigIntegerField(blank=True, editable=False, null=True),
        ),
    ]
