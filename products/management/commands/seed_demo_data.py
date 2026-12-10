from decimal import Decimal
from html import escape

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils.text import slugify

from products.models import Brand, Category, PriceHistory, Product, Review

PC_BUILDER_PRODUCT_IMAGES = {
    "Intel Core i7-14700K": "intel-core-i7-14700k.png",
    "AMD Ryzen 7 7800X3D": "amd-ryzen-7-7800x3d.png",
    "NVIDIA GeForce RTX 4070 12GB": "nvidia-rtx-4070-12gb.png",
    "Corsair Vengeance DDR5 32GB 6000": "corsair-ddr5-32gb-6000.png",
    "ASUS ROG Strix 1TB Gen4 NVMe": "asus-rog-strix-1tb.png",
    "ASUS TUF Gaming Z790-PLUS WiFi": "ASUS-TUF-Gaming-Z790-PLUS-WiFi.png",
    "Corsair RM850x 850W Gold": "Corsair-RM850x-850W-Gold.png",
    "Corsair 4000D Airflow Mid-Tower": "Corsair-4000D-Airflow-Mid-Tower.png",
}

LOCAL_PRODUCT_IMAGES = {
    "ASUS TUF Gaming A15 Ryzen 7 Laptop": "asus-tuf-gaming-a15.png",
    "Lenovo LOQ 15 Intel Core i5 Gaming Laptop": "lenovo-loq-15.png",
    "MSI Thin 15 B13 Gaming Laptop": "msi-thin-15.png",
    "Acer Aspire 5 15 Creator Laptop": "acer-aspire-5.png",
    "NVIDIA GeForce RTX 4070 12GB Founders Edition": "nvidia-rtx-4070-12gb.png",
    "MSI GeForce RTX 4060 Ventus 2X 8GB": "msi-rtx-4060-ventus.png",
    "ASUS Dual GeForce RTX 4060 OC Edition": "asus-dual-rtx-4060.png",
    "NVIDIA GeForce RTX 4060 Ti 16GB": "nvidia-rtx-4060-ti-16gb.png",
    "Intel Core i7-14700K Desktop Processor": "intel-core-i7-14700k.png",
    "Intel Core i5-14600KF Desktop Processor": "intel-core-i5-14600kf.png",
    "AMD Ryzen 7 7800X3D Desktop Processor": "amd-ryzen-7-7800x3d.png",
    "AMD Ryzen 5 7600 Desktop Processor": "amd-ryzen-5-7600.png",
    "Corsair Vengeance DDR5 32GB 6000MHz Kit": "corsair-ddr5-32gb-6000.png",
    "Corsair Vengeance DDR4 16GB 3200MHz Kit": "corsair-ddr4-16gb-3200.png",
    "Corsair Vengeance DDR5 64GB 5600MHz Kit": "corsair-ddr5-64gb-5600.png",
    "Corsair Vengeance LPX DDR4 32GB Kit": "corsair-lpx-ddr4-32gb.png",
    "ASUS ROG Strix 1TB Gen4 NVMe SSD": "asus-rog-strix-1tb.png",
    "Corsair MP600 PRO XT 2TB NVMe SSD": "corsair-mp600-pro-xt-2tb.png",
    "MSI SPATIUM M480 PRO 1TB SSD": "msi-spatium-m480-pro-1tb.png",
    "ASUS TUF Gaming 2TB NVMe SSD": "asus-tuf-gaming-2tb.png",
    "Corsair K70 RGB PRO Mechanical Keyboard": "corsair-k70-rgb-pro.png",
    "Corsair Katar Pro Wireless Gaming Mouse": "corsair-katar-pro-wireless.png",
    "Corsair HS80 RGB USB Gaming Headset": "corsair-hs80-rgb.png",
    "Corsair MM700 RGB Extended Gaming Mouse Pad": "corsair-mm700-rgb.png",
}
LOCAL_PRODUCT_IMAGES.update(PC_BUILDER_PRODUCT_IMAGES)


def local_product_image_url(name):
    filename = LOCAL_PRODUCT_IMAGES.get(name)
    if filename:
        return f"/static/img/products/{filename}"
    return None


PRODUCTS = [
    (
        "Laptops",
        "ASUS",
        "ASUS TUF Gaming A15 Ryzen 7 Laptop",
        "4299.00",
        12,
        24,
        {
            "Processor": "AMD Ryzen 7 7735HS",
            "Graphics": "GeForce RTX 4060 8GB",
            "Memory": "16GB DDR5",
            "Display": "15.6-inch FHD 144Hz",
        },
    ),
    (
        "Laptops",
        "Lenovo",
        "Lenovo LOQ 15 Intel Core i5 Gaming Laptop",
        "3899.00",
        4,
        24,
        {
            "Processor": "Intel Core i5-12450HX",
            "Graphics": "GeForce RTX 4050 6GB",
            "Memory": "16GB DDR5",
            "Display": "15.6-inch FHD 144Hz",
        },
    ),
    (
        "Laptops",
        "MSI",
        "MSI Thin 15 B13 Gaming Laptop",
        "4599.00",
        0,
        24,
        {
            "Processor": "Intel Core i7-13620H",
            "Graphics": "GeForce RTX 4060 8GB",
            "Memory": "16GB DDR5",
            "Display": "15.6-inch FHD 144Hz",
        },
    ),
    (
        "Laptops",
        "Acer",
        "Acer Aspire 5 15 Creator Laptop",
        "2799.00",
        18,
        12,
        {
            "Processor": "Intel Core i5-1335U",
            "Graphics": "Intel Iris Xe",
            "Memory": "16GB DDR5",
            "Display": "15.6-inch FHD IPS",
        },
    ),
    (
        "Graphics Cards",
        "NVIDIA",
        "NVIDIA GeForce RTX 4070 12GB Founders Edition",
        "3299.00",
        3,
        36,
        {
            "Graphics Memory": "12GB GDDR6X",
            "Memory Bus": "192-bit",
            "Interface": "PCIe 4.0",
            "Power": "200W",
        },
    ),
    (
        "Graphics Cards",
        "MSI",
        "MSI GeForce RTX 4060 Ventus 2X 8GB",
        "1599.00",
        15,
        36,
        {
            "Graphics Memory": "8GB GDDR6",
            "Memory Bus": "128-bit",
            "Interface": "PCIe 4.0",
            "Power": "115W",
        },
    ),
    (
        "Graphics Cards",
        "ASUS",
        "ASUS Dual GeForce RTX 4060 OC Edition",
        "1699.00",
        2,
        36,
        {
            "Graphics Memory": "8GB GDDR6",
            "Memory Bus": "128-bit",
            "Interface": "PCIe 4.0",
            "Power": "120W",
        },
    ),
    (
        "Graphics Cards",
        "NVIDIA",
        "NVIDIA GeForce RTX 4060 Ti 16GB",
        "2499.00",
        8,
        36,
        {
            "Graphics Memory": "16GB GDDR6",
            "Memory Bus": "128-bit",
            "Interface": "PCIe 4.0",
            "Power": "165W",
        },
    ),
    (
        "Processors",
        "Intel",
        "Intel Core i7-14700K Desktop Processor",
        "1899.00",
        9,
        36,
        {
            "Cores": "20 cores / 28 threads",
            "Boost Clock": "5.6GHz",
            "Socket": "LGA1700",
            "Cache": "33MB",
        },
    ),
    (
        "Processors",
        "Intel",
        "Intel Core i5-14600KF Desktop Processor",
        "1299.00",
        5,
        36,
        {
            "Cores": "14 cores / 20 threads",
            "Boost Clock": "5.3GHz",
            "Socket": "LGA1700",
            "Cache": "24MB",
        },
    ),
    (
        "Processors",
        "AMD",
        "AMD Ryzen 7 7800X3D Desktop Processor",
        "1799.00",
        0,
        36,
        {
            "Cores": "8 cores / 16 threads",
            "Boost Clock": "5.0GHz",
            "Socket": "AM5",
            "Cache": "104MB",
        },
    ),
    (
        "Processors",
        "AMD",
        "AMD Ryzen 5 7600 Desktop Processor",
        "899.00",
        13,
        36,
        {
            "Cores": "6 cores / 12 threads",
            "Boost Clock": "5.1GHz",
            "Socket": "AM5",
            "Cache": "38MB",
        },
    ),
    (
        "Memory",
        "Corsair",
        "Corsair Vengeance DDR5 32GB 6000MHz Kit",
        "499.00",
        6,
        60,
        {
            "Capacity": "32GB (2 x 16GB)",
            "Type": "DDR5",
            "Speed": "6000MT/s",
            "Latency": "CL36",
        },
    ),
    (
        "Memory",
        "Corsair",
        "Corsair Vengeance DDR4 16GB 3200MHz Kit",
        "189.00",
        20,
        60,
        {
            "Capacity": "16GB (2 x 8GB)",
            "Type": "DDR4",
            "Speed": "3200MT/s",
            "Latency": "CL16",
        },
    ),
    (
        "Memory",
        "Corsair",
        "Corsair Vengeance DDR5 64GB 5600MHz Kit",
        "899.00",
        2,
        60,
        {
            "Capacity": "64GB (2 x 32GB)",
            "Type": "DDR5",
            "Speed": "5600MT/s",
            "Latency": "CL40",
        },
    ),
    (
        "Memory",
        "Corsair",
        "Corsair Vengeance LPX DDR4 32GB Kit",
        "329.00",
        10,
        60,
        {
            "Capacity": "32GB (2 x 16GB)",
            "Type": "DDR4",
            "Speed": "3600MT/s",
            "Latency": "CL18",
        },
    ),
    (
        "Storage",
        "ASUS",
        "ASUS ROG Strix 1TB Gen4 NVMe SSD",
        "459.00",
        14,
        60,
        {
            "Capacity": "1TB",
            "Interface": "PCIe 4.0 x4",
            "Read Speed": "7000MB/s",
            "Form Factor": "M.2 2280",
        },
    ),
    (
        "Storage",
        "Corsair",
        "Corsair MP600 PRO XT 2TB NVMe SSD",
        "899.00",
        3,
        60,
        {
            "Capacity": "2TB",
            "Interface": "PCIe 4.0 x4",
            "Read Speed": "7100MB/s",
            "Form Factor": "M.2 2280",
        },
    ),
    (
        "Storage",
        "MSI",
        "MSI SPATIUM M480 PRO 1TB SSD",
        "499.00",
        0,
        60,
        {
            "Capacity": "1TB",
            "Interface": "PCIe 4.0 x4",
            "Read Speed": "7400MB/s",
            "Form Factor": "M.2 2280",
        },
    ),
    (
        "Storage",
        "ASUS",
        "ASUS TUF Gaming 2TB NVMe SSD",
        "799.00",
        7,
        60,
        {
            "Capacity": "2TB",
            "Interface": "PCIe 4.0 x4",
            "Read Speed": "5000MB/s",
            "Form Factor": "M.2 2280",
        },
    ),
    (
        "Peripherals",
        "Corsair",
        "Corsair K70 RGB PRO Mechanical Keyboard",
        "699.00",
        11,
        24,
        {
            "Switches": "CHERRY MX Red",
            "Layout": "Full size",
            "Connection": "USB-C wired",
            "Lighting": "Per-key RGB",
        },
    ),
    (
        "Peripherals",
        "Corsair",
        "Corsair Katar Pro Wireless Gaming Mouse",
        "159.00",
        4,
        24,
        {
            "Sensor": "10,000 DPI",
            "Buttons": "6 programmable",
            "Connection": "2.4GHz wireless",
            "Weight": "96g",
        },
    ),
    (
        "Peripherals",
        "Corsair",
        "Corsair HS80 RGB USB Gaming Headset",
        "499.00",
        9,
        24,
        {
            "Audio": "Dolby Atmos",
            "Connection": "USB wired",
            "Microphone": "Omnidirectional",
            "Lighting": "RGB",
        },
    ),
    (
        "Peripherals",
        "Corsair",
        "Corsair MM700 RGB Extended Gaming Mouse Pad",
        "249.00",
        0,
        12,
        {
            "Surface": "Cloth",
            "Dimensions": "930 x 400mm",
            "Lighting": "3-zone RGB",
            "Connection": "USB",
        },
    ),
]

REVIEWS = [
    (5, "Excellent value", "Easy setup and performs just as expected."),
    (4, "Great for my setup", "Good build quality and fast delivery."),
    (5, "Would recommend", "A noticeable upgrade for everyday use."),
    (4, "Solid product", "Works well and matches the specifications."),
    (5, "Very happy", "Good quality and worth the price."),
]


def _product_image(name, category):
    safe_name = escape(name)
    safe_category = escape(category.upper())
    illustrations = {
        "laptops": """<rect x="292" y="130" width="376" height="250" rx="22" fill="url(#item)"/><rect x="312" y="150" width="336" height="210" rx="12" fill="#dbeafe"/><path d="M250 395h460l-45 42H295z" fill="#172f55"/><path d="M384 402h190" stroke="#60a5fa" stroke-width="8" stroke-linecap="round"/>""",
        "graphics cards": """<rect x="230" y="220" width="500" height="170" rx="30" fill="url(#item)"/><rect x="260" y="240" width="440" height="130" rx="20" fill="#172f55"/><circle cx="390" cy="305" r="48" fill="#dbeafe"/><circle cx="570" cy="305" r="48" fill="#dbeafe"/><circle cx="390" cy="305" r="19" fill="#2563eb"/><circle cx="570" cy="305" r="19" fill="#2563eb"/><path d="M390 257v29m0 38v29m-48-48h29m38 0h29m104-48v29m0 38v29m-48-48h29m38 0h29" stroke="#60a5fa" stroke-width="8" stroke-linecap="round"/>""",
        "processors": """<rect x="334" y="168" width="292" height="260" rx="24" fill="url(#item)"/><rect x="372" y="206" width="216" height="184" rx="15" fill="#dbeafe"/><rect x="414" y="248" width="132" height="100" rx="10" fill="#2563eb"/><path d="M355 144v24m50-24v24m50-24v24m50-24v24m50-24v24m50-24v24m-250 260v24m50-24v24m50-24v24m50-24v24m50-24v24m50-24v24M310 210h24m-24 50h24m-24 50h24m-24 50h24m312-150h24m-24 50h24m-24 50h24m-24 50h24" stroke="#2563eb" stroke-width="8"/>""",
        "memory": """<rect x="205" y="242" width="550" height="150" rx="24" fill="url(#item)"/><rect x="235" y="270" width="490" height="92" rx="15" fill="#dbeafe"/><path d="M285 286h62v55h-62zm100 0h62v55h-62zm100 0h62v55h-62zm100 0h62v55h-62z" fill="#2563eb"/><path d="M270 392v28m58-28v28m58-28v28m58-28v28m58-28v28m58-28v28m58-28v28m58-28v28" stroke="#172f55" stroke-width="9"/>""",
        "storage": """<rect x="243" y="258" width="474" height="116" rx="26" fill="url(#item)"/><rect x="272" y="282" width="414" height="68" rx="15" fill="#dbeafe"/><rect x="316" y="294" width="110" height="44" rx="8" fill="#2563eb"/><rect x="446" y="294" width="86" height="44" rx="8" fill="#2563eb"/><rect x="552" y="294" width="82" height="44" rx="8" fill="#2563eb"/><circle cx="671" cy="316" r="9" fill="#60a5fa"/>""",
        "peripherals": """<rect x="258" y="216" width="444" height="234" rx="28" fill="url(#item)"/><rect x="282" y="240" width="396" height="176" rx="18" fill="#dbeafe"/><path d="M308 270h42v28h-42zm57 0h42v28h-42zm57 0h42v28h-42zm57 0h42v28h-42zm57 0h42v28h-42zm57 0h42v28h-42zM308 318h42v28h-42zm57 0h42v28h-42zm57 0h42v28h-42zm57 0h42v28h-42zm57 0h42v28h-42zm57 0h42v28h-42z" fill="#2563eb"/>""",
    }
    illustration = illustrations[category.lower()]
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="960" height="720" viewBox="0 0 960 720" role="img" aria-labelledby="title">
<title id="title">{safe_name}</title>
<defs><linearGradient id="bg" x1="0" x2="1" y1="0" y2="1"><stop stop-color="#eaf1fb"/><stop offset="1" stop-color="#f8fafc"/></linearGradient><linearGradient id="item" x1="0" x2="1" y1="0" y2="1"><stop stop-color="#101d35"/><stop offset="1" stop-color="#2563eb"/></linearGradient></defs>
<rect width="960" height="720" fill="url(#bg)"/><circle cx="480" cy="300" r="205" fill="#dbeafe"/>{illustration}
<text x="480" y="530" fill="#2563eb" font-family="Arial,sans-serif" font-size="18" font-weight="700" letter-spacing="3" text-anchor="middle">{safe_category}</text>
<text x="480" y="575" fill="#101d35" font-family="Arial,sans-serif" font-size="22" font-weight="700" text-anchor="middle">{safe_name}</text>
<text x="480" y="620" fill="#667085" font-family="Arial,sans-serif" font-size="16" text-anchor="middle">TECHSTORE DEMO IMAGE</text></svg>"""


class Command(BaseCommand):
    help = (
        "Create idempotent demo categories, products, local images, and sample reviews."
    )

    @transaction.atomic
    def handle(self, *args, **options):
        category_names = [
            "Laptops",
            "Graphics Cards",
            "Processors",
            "Memory",
            "Storage",
            "Peripherals",
        ]
        brand_names = [
            "ASUS",
            "MSI",
            "Lenovo",
            "Acer",
            "Intel",
            "AMD",
            "NVIDIA",
            "Corsair",
        ]
        categories = {
            name: Category.objects.get_or_create(name=name)[0]
            for name in category_names
        }
        brands = {
            name: Brand.objects.get_or_create(name=name)[0] for name in brand_names
        }

        seeded_products = []
        for category_name, brand_name, name, price, stock, warranty, specs in PRODUCTS:
            category = categories[category_name]
            brand = brands[brand_name]
            product, created = Product.objects.get_or_create(
                name=name,
                brand=brand,
                category=category,
                defaults={
                    "description": (
                        f"{name} — a carefully selected {category_name.lower()} "
                        "product for your next setup."
                    ),
                    "specifications": specs,
                    "price": Decimal(price),
                    "stock_quantity": stock,
                    "low_stock_threshold": 5,
                    "warranty_months": warranty,
                },
            )
            image_url = local_product_image_url(name)
            if image_url:
                product.image_url = image_url
            elif not product.image_url or "placehold.co" in product.image_url:
                product.image_url = "/static/img/product-placeholder.svg"
            product.save(update_fields=["image_url"])
            if not product.price_history.exists():
                current_price = product.price
                PriceHistory.objects.create(
                    product=product,
                    old_price=(current_price * Decimal("1.12")).quantize(
                        Decimal("0.01")
                    ),
                    new_price=current_price,
                )
            seeded_products.append(product)

        for name in PC_BUILDER_PRODUCT_IMAGES:
            Product.objects.filter(name=name).update(
                image_url=local_product_image_url(name)
            )

        User = get_user_model()
        reviewer_name = "techstore_demo_reviewer"
        reviewer_email = "seed-demo-data@techstore.local"
        reviewer = User.objects.filter(username=reviewer_name).first()
        if reviewer is None:
            reviewer = User.objects.create_user(
                username=reviewer_name,
                email=reviewer_email,
                password=None,
                first_name="TECHSTORE Demo",
                is_active=False,
            )
        can_seed_reviews = not reviewer.is_active and reviewer.email == reviewer_email
        if can_seed_reviews:
            for product, (rating, title, comment) in zip(seeded_products[:5], REVIEWS):
                Review.objects.get_or_create(
                    product=product,
                    user=reviewer,
                    defaults={
                        "rating": rating,
                        "title": title,
                        "comment": comment,
                        "is_approved": True,
                    },
                )

        self.stdout.write(
            self.style.SUCCESS(
                f"Demo data ready: {len(category_names)} categories, "
                f"{len(brand_names)} brands, {len(seeded_products)} products."
            )
        )
