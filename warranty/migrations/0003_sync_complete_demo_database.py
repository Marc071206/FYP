import runpy
from pathlib import Path

from django.conf import settings
from django.db import migrations


def sync_complete_demo_database(apps, schema_editor):
    database_name = schema_editor.connection.settings_dict["NAME"]
    if database_name.startswith("test_"):
        return

    seed_script_path = Path(settings.BASE_DIR) / "seed_screenshot_data.py"
    runpy.run_path(str(seed_script_path), run_name="__main__")


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0003_voucher_membership_level"),
        ("discovery", "0002_wishlistitem_wishlist_target_price_positive"),
        ("orders", "0005_deliveryaddress_default_address_marker_and_more"),
        ("pcbuilder", "0006_buildcomponent_build_component_quantity_at_least_one_and_more"),
        ("products", "0009_sync_all_demo_data"),
        ("warranty", "0002_alter_warrantyregistration_serial_number_and_more"),
    ]

    operations = [
        migrations.RunPython(
            sync_complete_demo_database,
            migrations.RunPython.noop,
        ),
    ]
