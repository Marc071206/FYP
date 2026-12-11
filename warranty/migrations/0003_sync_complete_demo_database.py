from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0003_voucher_membership_level"),
        ("discovery", "0002_wishlistitem_wishlist_target_price_positive"),
        ("orders", "0005_deliveryaddress_default_address_marker_and_more"),
        ("pcbuilder", "0006_buildcomponent_build_component_quantity_at_least_one_and_more"),
        ("products", "0009_sync_all_demo_data"),
        ("warranty", "0002_alter_warrantyregistration_serial_number_and_more"),
    ]

    operations = []
