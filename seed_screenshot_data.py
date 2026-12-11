from decimal import Decimal
from datetime import date, timedelta

from django.core.management import call_command
from django.utils import timezone

from accounts.models import User, UserVoucher, Voucher
from discovery.models import WishlistItem
from orders.models import (
    CartItem,
    DeliveryAddress,
    Order,
    OrderItem,
    PaymentRecord,
    Receipt,
)
from pcbuilder.models import BuildComponent, HardwareSpecification, PCBuild
from products.models import Brand, Category, Product
from products.management.commands.seed_demo_data import local_product_image_url
from warranty.models import WarrantyClaim, WarrantyRegistration

PASSWORD = "Demo1234!"
CUSTOMER = "demo_customer"
ADMIN = "demo_admin"

call_command("seed_demo_data")

customer, created = User.objects.get_or_create(
    username=CUSTOMER,
    defaults={
        "email": "demo.customer@techstore.local",
        "phone": "0123456789",
        "role": "customer",
        "membership_level": "gold",
        "total_spending": Decimal("4200.00"),
        "points": 2800,
        "is_active": True,
    },
)
if created:
    customer.set_password(PASSWORD)
    customer.save()
else:
    customer.email = "demo.customer@techstore.local"
    customer.phone = "0123456789"
    customer.role = "customer"
    customer.membership_level = "gold"
    customer.total_spending = Decimal("4200.00")
    customer.points = 2800
    customer.is_active = True
    customer.set_password(PASSWORD)
    customer.save()

admin_user, created = User.objects.get_or_create(
    username=ADMIN,
    defaults={
        "email": "demo.admin@techstore.local",
        "role": "admin",
        "is_staff": True,
        "is_superuser": True,
        "is_active": True,
    },
)
if created:
    admin_user.set_password(PASSWORD)
    admin_user.save()
else:
    admin_user.email = "demo.admin@techstore.local"
    admin_user.role = "admin"
    admin_user.is_staff = True
    admin_user.is_superuser = True
    admin_user.is_active = True
    admin_user.set_password(PASSWORD)
    admin_user.save()

expiry = date.today() + timedelta(days=90)
vouchers = [
    ("BRONZE10", "Bronze member RM10 off", Decimal("10.00"), 100, "bronze"),
    ("SILVER25", "Silver member RM25 off", Decimal("25.00"), 250, "silver"),
    ("GOLD50", "Gold member RM50 off", Decimal("50.00"), 400, "gold"),
    ("PLATINUM100", "Platinum member RM100 off", Decimal("100.00"), 800, "platinum"),
    ("WELCOME20", "Welcome RM20 off", Decimal("20.00"), 150, None),
    ("PC100", "PC build RM100 off", Decimal("100.00"), 800, None),
    ("STORE30", "General RM30 off", Decimal("30.00"), 250, None),
]
voucher_objs = {}
for code, desc, amount, cost, level in vouchers:
    obj, _ = Voucher.objects.update_or_create(
        code=code,
        defaults={
            "description": desc,
            "discount_amount": amount,
            "points_cost": cost,
            "membership_level": level,
            "expiry_date": expiry,
            "is_active": True,
        },
    )
    voucher_objs[code] = obj

UserVoucher.objects.get_or_create(user=customer, voucher=voucher_objs["GOLD50"])
UserVoucher.objects.get_or_create(user=customer, voucher=voucher_objs["WELCOME20"])

addr, _ = DeliveryAddress.objects.get_or_create(
    user=customer,
    address_line="12, Jalan Teknologi",
    defaults={
        "recipient_name": "Leow Yee Khang",
        "phone": "0123456789",
        "city": "Johor Bahru",
        "state": "Johor",
        "postcode": "81300",
        "country": "Malaysia",
        "is_default": True,
    },
)
DeliveryAddress.objects.get_or_create(
    user=customer,
    address_line="88, Campus Drive",
    defaults={
        "recipient_name": "Leow Yee Khang",
        "phone": "0123456789",
        "city": "Skudai",
        "state": "Johor",
        "postcode": "81310",
        "country": "Malaysia",
        "is_default": False,
    },
)

products = list(Product.objects.filter(is_active=True, stock_quantity__gt=0).order_by("id"))
if len(products) < 4:
    raise SystemExit("Not enough products. seed_demo_data may have failed.")

p1, p2, p3, p4 = products[0], products[1], products[2], products[3]

CartItem.objects.filter(user=customer).delete()
CartItem.objects.create(user=customer, product=p1, quantity=1)
CartItem.objects.create(user=customer, product=p2, quantity=2)

WishlistItem.objects.get_or_create(user=customer, product=p1)
WishlistItem.objects.get_or_create(user=customer, product=p3)

snapshot = {
    "recipient_name": addr.recipient_name,
    "phone": addr.phone,
    "address_line": addr.address_line,
    "city": addr.city,
    "state": addr.state,
    "postcode": addr.postcode,
    "country": addr.country,
}


def make_order(status, items, voucher=None):
    subtotal = Decimal("0.00")
    line_data = []
    for product, qty in items:
        line = product.price * qty
        subtotal += line
        line_data.append((product, qty, product.price, line))
    membership = (subtotal * Decimal("0.05")).quantize(Decimal("0.01"))
    voucher_disc = voucher.discount_amount if voucher else Decimal("0.00")
    discount = membership + voucher_disc
    total = max(subtotal - discount, Decimal("0.00"))
    order = Order.objects.create(
        user=customer,
        address=addr,
        voucher=voucher,
        status=status,
        subtotal=subtotal,
        discount_amount=discount,
        membership_discount_amount=membership,
        voucher_discount_amount=voucher_disc,
        total=total,
        points_awarded=int(total) if status != Order.STATUS_PENDING else 0,
        address_snapshot=snapshot,
    )
    for product, qty, unit, line in line_data:
        OrderItem.objects.create(
            order=order,
            product=product,
            product_name=product.name,
            quantity=qty,
            unit_price=unit,
            line_total=line,
        )
    pay_status = (
        PaymentRecord.STATUS_PENDING
        if status == Order.STATUS_PENDING
        else PaymentRecord.STATUS_SUCCEEDED
    )
    PaymentRecord.objects.create(
        order=order,
        provider="simulated",
        transaction_id=f"TXN-{order.pk:06d}",
        amount=total,
        status=pay_status,
    )
    if status != Order.STATUS_PENDING:
        Receipt.objects.create(order=order, receipt_number=f"RCP-{order.pk:06d}")
    return order


Order.objects.filter(user=customer).delete()
paid_order = make_order(
    Order.STATUS_DELIVERED,
    [(p1, 1), (p4, 1)],
    voucher_objs["WELCOME20"],
)
pending_order = make_order(Order.STATUS_PAID, [(p2, 1)])
processing_order = make_order(Order.STATUS_PROCESSING, [(p3, 1)])

# PC builder categories + products so the component picker has data
builder_specs = [
    ("Processors", "Intel", "Intel Core i7-14700K Desktop Processor", "1899.00", {
        "cpu_socket": "LGA1700",
        "cpu_includes_cooler": False,
        "cpu_integrated_graphics": True,
    }),
    ("Processors", "AMD", "AMD Ryzen 7 7800X3D Desktop Processor", "1799.00", {
        "cpu_socket": "AM5",
        "cpu_includes_cooler": False,
        "cpu_integrated_graphics": True,
    }),
    ("Motherboard", "ASUS", "ASUS TUF Gaming Z790-PLUS WiFi", "1299.00", {
        "motherboard_socket": "LGA1700",
        "motherboard_form_factor": "ATX",
        "ram_generation": "DDR5",
        "ram_slots": 4,
        "ram_capacity_gb": 192,
        "pcie_slots": 3,
        "m2_slots": 3,
        "sata_ports": 4,
    }),
    ("Graphics Cards", "NVIDIA", "NVIDIA GeForce RTX 4070 12GB Founders Edition", "3299.00", {
        "gpu_length_mm": 244,
        "gpu_slot_usage": Decimal("2.0"),
        "recommended_psu_wattage": 650,
    }),
    ("Memory", "Corsair", "Corsair Vengeance DDR5 32GB 6000MHz Kit", "499.00", {
        "ram_generation": "DDR5",
        "ram_capacity_gb": 32,
        "ram_module_count": 2,
    }),
    ("Storage", "ASUS", "ASUS ROG Strix 1TB Gen4 NVMe SSD", "459.00", {
        "storage_interface": "M.2 NVMe",
    }),
    ("Power Supply", "Corsair", "Corsair RM850x 850W Gold", "599.00", {
        "psu_wattage": 850,
    }),
    ("PC Case", "Corsair", "Corsair 4000D Airflow", "399.00", {
        "case_max_gpu_length_mm": 360,
        "case_supported_form_factors": ["ATX", "Micro-ATX", "Mini-ITX"],
        "case_max_cpu_cooler_height_mm": 170,
        "case_supported_fan_sizes": [120, 140],
        "case_fan_mounts": {"120": 6, "140": 2},
    }),
]
builder_products = []
for cat_name, brand_name, name, price, spec_fields in builder_specs:
    category, _ = Category.objects.get_or_create(name=cat_name)
    brand, _ = Brand.objects.get_or_create(name=brand_name)
    product, _ = Product.objects.get_or_create(
        name=name,
        brand=brand,
        category=category,
        defaults={
            "description": f"{name} for PC Builder screenshots.",
            "price": Decimal(price),
            "stock_quantity": 10,
            "low_stock_threshold": 2,
            "warranty_months": 36,
            "is_active": True,
        },
    )
    image_url = local_product_image_url(name)
    if image_url:
        product.image_url = image_url
        product.save(update_fields=["image_url"])
    if product.stock_quantity < 5:
        product.stock_quantity = 10
        product.save(update_fields=["stock_quantity"])
    hw, _ = HardwareSpecification.objects.get_or_create(product=product)
    for field, value in spec_fields.items():
        setattr(hw, field, value)
    hw.save()
    builder_products.append(product)

by_cat = {p.category.name: p for p in builder_products}
build, _ = PCBuild.objects.get_or_create(
    user=customer,
    name="Gaming Rig 2026",
    defaults={"budget": Decimal("8000.00")},
)
build.budget = Decimal("8000.00")
build.save(update_fields=["budget"])
BuildComponent.objects.filter(build=build).delete()
for cat_key, cat_name in [
    ("cpu", "Processors"),
    ("motherboard", "Motherboard"),
    ("gpu", "Graphics Cards"),
    ("ram", "Memory"),
    ("storage", "Storage"),
]:
    BuildComponent.objects.create(
        build=build,
        product=by_cat[cat_name],
        category=cat_key,
        quantity=1,
    )
PCBuild.objects.get_or_create(
    user=customer,
    name="Office Build",
    defaults={"budget": Decimal("3000.00")},
)

WarrantyRegistration.objects.filter(user=customer).delete()
item = paid_order.items.first()
warranty = WarrantyRegistration.objects.create(
    user=customer,
    product=item.product,
    order_item=item,
    serial_number="SN-TECH-88421",
    purchase_date=date.today() - timedelta(days=40),
    warranty_months=item.product.warranty_months or 24,
)
WarrantyClaim.objects.create(
    warranty=warranty,
    user=customer,
    issue_type=WarrantyClaim.ISSUE_HARDWARE,
    description="The device randomly shuts down during heavy gaming sessions.",
    status=WarrantyClaim.STATUS_REVIEWING,
)
WarrantyClaim.objects.create(
    warranty=warranty,
    user=customer,
    issue_type=WarrantyClaim.ISSUE_DISPLAY,
    description="Faint screen flicker after 20 minutes of use.",
    status=WarrantyClaim.STATUS_REPAIRING,
    admin_notes="Replacement panel ordered. Repair in progress.",
)

print("CUSTOMER", CUSTOMER, PASSWORD)
print("ADMIN", ADMIN, PASSWORD)
print("PRODUCT_IDS", p1.id, p2.id, p3.id)
print("ORDER_PAID", paid_order.id)
print("ORDER_PENDING_PAY", pending_order.id)
print("ORDER_PROCESSING", processing_order.id)
print("BUILD", build.id)
print("WARRANTY", warranty.id)
print("SHOP_FILTER", products[0].category_id, products[0].brand_id)
