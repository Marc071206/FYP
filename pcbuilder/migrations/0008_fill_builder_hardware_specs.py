from decimal import Decimal

from django.db import migrations


# Hardware specifications for PC builder parts whose compatibility data was
# missing or incomplete. Values follow the manufacturers' published specs.
SPECS_BY_PRODUCT_NAME = {
    # CPUs
    "AMD Ryzen 5 7600": {
        "cpu_socket": "AM5",
        "cpu_includes_cooler": True,
        "cpu_integrated_graphics": True,
    },
    "AMD Ryzen 5 7600 Desktop Processor": {
        "cpu_socket": "AM5",
        "cpu_includes_cooler": True,
        "cpu_integrated_graphics": True,
    },
    "AMD Ryzen 7 7800X3D": {
        "cpu_socket": "AM5",
        "cpu_includes_cooler": False,
        "cpu_integrated_graphics": True,
    },
    "AMD Ryzen 7 7800X3D Desktop Processor": {
        "cpu_socket": "AM5",
        "cpu_includes_cooler": False,
        "cpu_integrated_graphics": True,
    },
    "Intel Core i7-14700K": {
        "cpu_socket": "LGA1700",
        "cpu_includes_cooler": False,
        "cpu_integrated_graphics": True,
    },
    "Intel Core i7-14700K Desktop Processor": {
        "cpu_socket": "LGA1700",
        "cpu_includes_cooler": False,
        "cpu_integrated_graphics": True,
    },
    "Intel Core i5-14600KF Desktop Processor": {
        "cpu_socket": "LGA1700",
        "cpu_includes_cooler": False,
        "cpu_integrated_graphics": False,
    },
    # Graphics cards
    "NVIDIA GeForce RTX 4070 12GB": {
        "recommended_psu_wattage": 650,
    },
    "NVIDIA GeForce RTX 4070 12GB Founders Edition": {
        "gpu_length_mm": 244,
        "gpu_slot_usage": Decimal("2.0"),
        "recommended_psu_wattage": 650,
    },
    "MSI GeForce RTX 4060 Ventus 2X 8GB": {
        "gpu_length_mm": 199,
        "gpu_slot_usage": Decimal("2.0"),
        "recommended_psu_wattage": 550,
    },
    "ASUS Dual GeForce RTX 4060 OC Edition": {
        "gpu_length_mm": 227,
        "gpu_slot_usage": Decimal("2.5"),
        "recommended_psu_wattage": 550,
    },
    "NVIDIA GeForce RTX 4060 Ti 16GB": {
        "gpu_length_mm": 240,
        "gpu_slot_usage": Decimal("2.0"),
        "recommended_psu_wattage": 550,
    },
    # Memory kits (two sticks each)
    "Corsair Vengeance DDR5 32GB 6000": {
        "ram_generation": "DDR5",
        "ram_capacity_gb": 32,
        "ram_module_count": 2,
    },
    "Corsair Vengeance DDR5 32GB 6000MHz Kit": {
        "ram_generation": "DDR5",
        "ram_capacity_gb": 32,
        "ram_module_count": 2,
    },
    "Corsair Vengeance DDR4 16GB 3200MHz Kit": {
        "ram_generation": "DDR4",
        "ram_capacity_gb": 16,
        "ram_module_count": 2,
    },
    "Corsair Vengeance DDR5 64GB 5600MHz Kit": {
        "ram_generation": "DDR5",
        "ram_capacity_gb": 64,
        "ram_module_count": 2,
    },
    "Corsair Vengeance LPX DDR4 32GB Kit": {
        "ram_generation": "DDR4",
        "ram_capacity_gb": 32,
        "ram_module_count": 2,
    },
    # Storage
    "ASUS ROG Strix 1TB Gen4 NVMe SSD": {"storage_interface": "M.2 NVMe"},
    "Corsair MP600 PRO XT 2TB NVMe SSD": {"storage_interface": "M.2 NVMe"},
    "MSI SPATIUM M480 PRO 1TB SSD": {"storage_interface": "M.2 NVMe"},
    "ASUS TUF Gaming 2TB NVMe SSD": {"storage_interface": "M.2 NVMe"},
    # Motherboard, PSU and case gaps
    "ASUS TUF Gaming Z790-PLUS WiFi": {
        "ram_capacity_gb": 192,
    },
    "Corsair RM850x 850W Gold": {
        "psu_wattage": 850,
    },
    "Corsair 4000D Airflow Mid-Tower": {
        "case_supported_form_factors": ["ATX", "Micro-ATX", "Mini-ITX"],
        "case_supported_fan_sizes": [120, 140],
        "case_fan_mounts": {"120": 6, "140": 2},
    },
}


def fill_builder_hardware_specs(apps, schema_editor):
    database = schema_editor.connection.alias
    Product = apps.get_model("products", "Product")
    HardwareSpecification = apps.get_model("pcbuilder", "HardwareSpecification")

    for name, fields in SPECS_BY_PRODUCT_NAME.items():
        for product in Product.objects.using(database).filter(name=name):
            spec, _ = HardwareSpecification.objects.using(database).get_or_create(
                product=product
            )
            for field, value in fields.items():
                setattr(spec, field, value)
            spec.save(using=database)


class Migration(migrations.Migration):

    dependencies = [
        ("pcbuilder", "0007_hardware_spec_cpu_extras_ram_modules"),
        ("products", "0009_sync_all_demo_data"),
        ("warranty", "0003_sync_complete_demo_database"),
    ]

    operations = [
        migrations.RunPython(
            fill_builder_hardware_specs,
            migrations.RunPython.noop,
        ),
    ]
