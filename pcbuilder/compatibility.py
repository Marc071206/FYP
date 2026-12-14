from decimal import Decimal

from .models import HardwareSpecification


def get_hardware_spec(product):
    """Return the product's HardwareSpecification, or None if it has none."""
    try:
        return product.hardware_spec
    except HardwareSpecification.DoesNotExist:
        return None


# Small helpers that tidy spec values before comparing them
# (spaces, upper/lower case, numbers stored as text, ...).

def _norm_text(value):
    if value is None:
        return ""
    return str(value).strip()


def _norm_upper(value):
    return _norm_text(value).upper()


def _as_int(value):
    try:
        if value is None or value == "":
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def _as_decimal(value):
    try:
        if value is None or value == "":
            return None
        return Decimal(str(value))
    except (TypeError, ValueError, ArithmeticError):
        return None


def _value_in_list(value, items, numeric=False):
    if not items:
        return False

    if numeric:
        target = _as_int(value)
        return target is not None and any(
            _as_int(item) == target for item in items
        )

    target = _norm_upper(value)
    return bool(target) and any(
        _norm_upper(item) == target for item in items
    )


FORM_FACTOR_ALIASES = {
    "MATX": "MICRO-ATX",
    "M-ATX": "MICRO-ATX",
    "MICROATX": "MICRO-ATX",
    "UATX": "MICRO-ATX",
    "MITX": "MINI-ITX",
    "MINIITX": "MINI-ITX",
    "EATX": "E-ATX",
    "EXTENDED-ATX": "E-ATX",
}


def _norm_form_factor(value):
    """Treat common spellings such as mATX and Micro-ATX as the same size."""
    text = _norm_upper(value).replace(" ", "")
    return FORM_FACTOR_ALIASES.get(text, text)


def _mount_limit(fan_mounts, fan_size):
    """How many fans of this size the case can hold, e.g. {"120": 6} -> 6."""
    if not isinstance(fan_mounts, dict):
        return None

    target = _as_int(fan_size)

    for key, value in fan_mounts.items():
        if _as_int(key) == target:
            return _as_int(value)

    return None


# ==================================================
# REPORT SETTINGS (used by the per-part summary)
# ==================================================

# Which selected component categories each check is about, so every
# component can show the result of the checks that involve it.
CHECK_CATEGORIES = {
    "CPU Socket": ("cpu", "motherboard"),
    "RAM": ("ram", "motherboard"),
    "RAM Generation": ("ram", "motherboard"),
    "RAM Slots": ("ram", "motherboard"),
    "RAM Capacity": ("ram", "motherboard"),
    "GPU Length": ("gpu", "case"),
    "PCIe GPU Slots": ("gpu", "motherboard"),
    "Storage": ("storage", "motherboard"),
    "M.2 Storage": ("storage", "motherboard"),
    "SATA Storage": ("storage", "motherboard"),
    "Power Supply": ("psu",),
    "Form Factor": ("motherboard", "case"),
    "CPU Cooler": ("cpu", "cpu_cooler"),
    "CPU Cooler Socket": ("cpu_cooler", "cpu"),
    "CPU Cooler Height": ("cpu_cooler", "case"),
    "Graphics Output": ("cpu", "gpu"),
    "Case Fan": ("case_fan", "case"),
    "Case Fan Size": ("case_fan", "case"),
    "Case Fan Mounts": ("case_fan", "case"),
}

# Hint shown on a part's card when it is selected but nothing
# can be checked yet (the parts it is compared with are missing).
NOT_CHECKED_HINTS = {
    "cpu": "Add a motherboard to check CPU socket compatibility.",
    "motherboard": "Add a CPU, RAM, storage or PC case to check this motherboard.",
    "ram": "Add a motherboard to check RAM compatibility.",
    "gpu": "Add a motherboard or PC case to check graphics card fit.",
    "storage": "Add a motherboard to check storage slot compatibility.",
    "psu": "Add more components to check power supply wattage.",
    "case": "Add a motherboard, graphics card or CPU cooler to check case fit.",
    "cpu_cooler": "Add a CPU to check cooler compatibility.",
    "case_fan": "Add a PC case to check fan compatibility.",
    "peripherals": "Peripherals do not need a compatibility check.",
}

# Every part always shown in the report, in this order.
REPORT_PARTS = [
    ("cpu", "Processor"),
    ("motherboard", "Motherboard"),
    ("ram", "RAM"),
    ("gpu", "Graphics Card"),
    ("storage", "Storage"),
    ("psu", "Power Supply"),
    ("case", "PC Case"),
    ("cpu_cooler", "CPU Cooler"),
    ("case_fan", "Case Fan"),
]

PART_TITLES = dict(REPORT_PARTS)


def _join_names(names):
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " and " + names[-1]


STATUS_RANK = {"Compatible": 0, "Warning": 1, "Incompatible": 2}


def check_build_compatibility(build):
    """
    Check every part of the build against each other.

    Returns a dict that is sent to the page as JSON:
        status    overall: "Compatible" / "Warning" / "Incompatible"
        parts     one entry per part (title, products, status, reasons),
                  shown as the cards in the compatibility popup
        results   every individual check result (title, status, message)
    """

    components = build.components.select_related(
        "product",
        "product__category",
        "product__hardware_spec",
    )

    # Group the build's components by category,
    # e.g. grouped["cpu"] = [the CPU component].
    grouped = {}

    for component in components:
        category = component.category

        if category not in grouped:
            grouped[category] = []

        grouped[category].append(component)

    results = []

    # Record one check result. "categories" says which parts the check is
    # about (looked up from CHECK_CATEGORIES by title when not given), so
    # the per-part summary (section 13) can show it on the right card.
    def add_result(
        status,
        message,
        title="Compatibility Check",
        categories=None,
    ):
        if categories is None:
            categories = CHECK_CATEGORIES.get(title, ())

        results.append({
            "status": status,
            "title": title,
            "message": message,
            "categories": tuple(categories),
        })

    # ==================================================
    # 1. REQUIRED COMPONENTS
    # ==================================================

    required_categories = {
        "cpu": "CPU",
        "motherboard": "Motherboard",
        "ram": "RAM",
        "storage": "Storage",
        "psu": "Power Supply",
        "case": "PC Case",
    }

    for category, display_name in required_categories.items():

        if category not in grouped:
            add_result(
                "Warning",
                f"{display_name} has not been selected.",
                title=display_name,
                categories=(category,),
            )

    # ==================================================
    # 2. SINGLE COMPONENT QUANTITY CHECK
    # ==================================================

    single_component_categories = [
        "cpu",
        "motherboard",
        "psu",
        "case",
    ]

    for category in single_component_categories:

        selected = grouped.get(category, [])

        total_quantity = sum(
            component.quantity for component in selected
        )

        if total_quantity > 1:

            add_result(
                "Incompatible",
                f"Only one {category.replace('_', ' ').title()} "
                f"can be installed in one PC build.",
                title=category.replace("_", " ").title(),
                categories=(category,),
            )

    # ==================================================
    # 3. CPU + MOTHERBOARD SOCKET COMPATIBILITY
    # ==================================================

    cpus = grouped.get("cpu", [])
    motherboards = grouped.get("motherboard", [])

    if cpus and motherboards:

        cpu_spec = get_hardware_spec(cpus[0].product)
        motherboard_spec = get_hardware_spec(
            motherboards[0].product
        )

        if cpu_spec and motherboard_spec:

            cpu_socket = _norm_text(cpu_spec.cpu_socket)
            motherboard_socket = _norm_text(
                motherboard_spec.motherboard_socket
            )

            if cpu_socket and motherboard_socket:

                if _norm_upper(cpu_socket) != _norm_upper(motherboard_socket):

                    add_result(
                        "Incompatible",
                        "CPU socket does not match "
                        "the motherboard socket.",
                        title="CPU Socket"
                    )

                else:

                    add_result(
                        "Compatible",
                        f"CPU socket {cpu_socket} matches "
                        f"the motherboard socket.",
                        title="CPU Socket"
                    )

            else:

                add_result(
                    "Warning",
                    "CPU or motherboard socket information "
                    "is incomplete.",
                    title="CPU Socket"
                )

        else:

            add_result(
                "Warning",
                "CPU or motherboard hardware specifications "
                "are missing.",
                title="CPU Socket"
            )

    # ==================================================
    # 4. RAM COMPATIBILITY
    # ==================================================

    rams = grouped.get("ram", [])

    if rams and motherboards:

        motherboard_spec = get_hardware_spec(
            motherboards[0].product
        )

        if motherboard_spec:

            total_ram_capacity = 0
            capacity_information_complete = True
            generation_compatible = True
            generation_checked = False

            for ram in rams:

                ram_spec = get_hardware_spec(ram.product)

                if not ram_spec:

                    capacity_information_complete = False
                    add_result(
                        "Warning",
                        f"RAM specification is missing for "
                        f"{ram.product.name}.",
                        title="RAM"
                    )
                    continue

                ram_generation = _norm_upper(ram_spec.ram_generation)
                motherboard_generation = _norm_upper(
                    motherboard_spec.ram_generation
                )

                if ram_generation and motherboard_generation:

                    generation_checked = True

                    if ram_generation != motherboard_generation:

                        generation_compatible = False

                        add_result(
                            "Incompatible",
                            f"{ram.product.name} uses "
                            f"{ram_spec.ram_generation}, but the "
                            f"motherboard supports "
                            f"{motherboard_spec.ram_generation}.",
                            title="RAM Generation"
                        )

                elif (
                    not ram_generation
                    or not motherboard_generation
                ):

                    add_result(
                        "Warning",
                        "RAM generation information is incomplete.",
                        title="RAM Generation"
                    )

                if ram_spec.ram_capacity_gb:

                    total_ram_capacity += (
                        ram_spec.ram_capacity_gb
                        * ram.quantity
                    )

                else:

                    capacity_information_complete = False

            if generation_checked and generation_compatible:

                add_result(
                    "Compatible",
                    "Selected RAM generation matches "
                    "the motherboard.",
                    title="RAM Generation"
                )

            # A RAM kit (for example 2 x 16GB) uses one slot per stick.
            total_ram_modules = 0

            for ram in rams:
                ram_spec = get_hardware_spec(ram.product)
                modules_per_item = (
                    _as_int(ram_spec.ram_module_count) if ram_spec else None
                ) or 1
                total_ram_modules += modules_per_item * ram.quantity

            if motherboard_spec.ram_slots:

                if (
                    total_ram_modules
                    > motherboard_spec.ram_slots
                ):

                    add_result(
                        "Incompatible",
                        f"The selected RAM uses {total_ram_modules} "
                        f"stick(s), but the motherboard has only "
                        f"{motherboard_spec.ram_slots} RAM slot(s).",
                        title="RAM Slots"
                    )

                else:

                    add_result(
                        "Compatible",
                        f"The selected RAM uses {total_ram_modules} of "
                        f"{motherboard_spec.ram_slots} motherboard "
                        f"RAM slot(s).",
                        title="RAM Slots"
                    )

            else:

                add_result(
                    "Warning",
                    "Motherboard RAM slot information is missing.",
                    title="RAM Slots"
                )

            if motherboard_spec.ram_capacity_gb:

                if capacity_information_complete:

                    if (
                        total_ram_capacity
                        > motherboard_spec.ram_capacity_gb
                    ):

                        add_result(
                            "Incompatible",
                            "Total RAM capacity exceeds "
                            "the motherboard maximum RAM capacity.",
                            title="RAM Capacity"
                        )

                    else:

                        add_result(
                            "Compatible",
                            "Total RAM capacity is within "
                            "the motherboard limit.",
                            title="RAM Capacity"
                        )

                else:

                    add_result(
                        "Warning",
                        "RAM capacity compatibility cannot be "
                        "fully checked because some RAM capacity "
                        "information is missing.",
                        title="RAM Capacity"
                    )

            else:

                add_result(
                    "Warning",
                    "Motherboard maximum RAM capacity "
                    "information is missing.",
                    title="RAM Capacity"
                )

        else:

            add_result(
                "Warning",
                "Motherboard hardware specifications are missing.",
                title="RAM"
            )

    # ==================================================
    # 5. GPU + CASE LENGTH COMPATIBILITY
    # ==================================================

    gpus = grouped.get("gpu", [])
    cases = grouped.get("case", [])

    if gpus and cases:

        case_spec = get_hardware_spec(cases[0].product)

        if case_spec:

            for gpu in gpus:

                gpu_spec = get_hardware_spec(gpu.product)

                if gpu_spec:

                    gpu_length = _as_int(gpu_spec.gpu_length_mm)
                    max_gpu_length = _as_int(
                        case_spec.case_max_gpu_length_mm
                    )

                    if gpu_length and max_gpu_length:

                        if gpu_length > max_gpu_length:

                            add_result(
                                "Incompatible",
                                f"{gpu.product.name} is too long "
                                f"for the selected PC case.",
                                title="GPU Length"
                            )

                        else:

                            add_result(
                                "Compatible",
                                f"{gpu.product.name} fits the "
                                f"selected PC case length limit.",
                                title="GPU Length"
                            )

                    else:

                        add_result(
                            "Warning",
                            f"GPU or PC case length information "
                            f"is incomplete for {gpu.product.name}.",
                            title="GPU Length"
                        )

                else:

                    add_result(
                        "Warning",
                        f"GPU specification is missing for "
                        f"{gpu.product.name}.",
                        title="GPU Length"
                    )

        else:

            add_result(
                "Warning",
                "PC case hardware specifications are missing.",
                title="GPU Length"
            )

    elif gpus and not cases:

        add_result(
            "Warning",
            "Select a PC case to check GPU length compatibility.",
            title="GPU Length"
        )

    # ==================================================
    # 6. GPU + MOTHERBOARD PCIE SLOT COMPATIBILITY
    # ==================================================

    if gpus and motherboards:

        motherboard_spec = get_hardware_spec(
            motherboards[0].product
        )

        if motherboard_spec:

            pcie_slots = _as_decimal(motherboard_spec.pcie_slots)

            if pcie_slots is not None:

                # PCIe slot compatibility compares the number of GPUs with
                # the number of motherboard slots.  A GPU's physical width
                # (for example, 2.5 slots) is a separate case-clearance
                # concern and must not be compared with this slot count.
                total_gpu_count = sum(gpu.quantity for gpu in gpus)

                if Decimal(total_gpu_count) > pcie_slots:

                    add_result(
                        "Incompatible",
                        f"The build uses {total_gpu_count} GPU(s), but "
                        f"the motherboard lists only {pcie_slots} "
                        "available PCIe slot(s).",
                        title="PCIe GPU Slots"
                    )

                else:

                    add_result(
                        "Compatible",
                        f"The build uses {total_gpu_count} GPU(s) and "
                        f"the motherboard has {pcie_slots} available "
                        "PCIe slot(s).",
                        title="PCIe GPU Slots"
                    )

            else:

                add_result(
                    "Warning",
                    "Motherboard PCIe slot information is missing.",
                    title="PCIe GPU Slots"
                )

        else:

            add_result(
                "Warning",
                "Motherboard hardware specifications are missing.",
                title="PCIe GPU Slots"
            )

    elif gpus and not motherboards:

        add_result(
            "Warning",
            "Select a motherboard to check GPU PCIe slot compatibility.",
            title="PCIe GPU Slots"
        )

    # ==================================================
    # 7. STORAGE + MOTHERBOARD COMPATIBILITY
    # ==================================================

    storages = grouped.get("storage", [])

    if storages and motherboards:

        motherboard_spec = get_hardware_spec(
            motherboards[0].product
        )

        if motherboard_spec:

            m2_used = 0
            sata_used = 0

            for storage in storages:

                storage_spec = get_hardware_spec(storage.product)

                if not storage_spec:

                    add_result(
                        "Warning",
                        f"Storage specification is missing for "
                        f"{storage.product.name}.",
                        title="Storage"
                    )
                    continue

                interface = _norm_text(storage_spec.storage_interface)

                if interface in ["M.2 NVMe", "M.2 SATA"]:

                    m2_used += storage.quantity

                elif interface.upper() == "SATA":

                    sata_used += storage.quantity

                else:

                    add_result(
                        "Warning",
                        f"Storage interface information is missing "
                        f"for {storage.product.name}.",
                        title="Storage"
                    )

            if motherboard_spec.m2_slots is not None:

                if m2_used > motherboard_spec.m2_slots:

                    add_result(
                        "Incompatible",
                        "Selected M.2 storage devices exceed "
                        "the motherboard M.2 slot limit.",
                        title="M.2 Storage"
                    )

                elif m2_used > 0:

                    add_result(
                        "Compatible",
                        "Selected M.2 storage devices fit the "
                        "motherboard M.2 slots.",
                        title="M.2 Storage"
                    )

            elif m2_used > 0:

                add_result(
                    "Warning",
                    "Motherboard M.2 slot information is missing.",
                    title="M.2 Storage"
                )

            if motherboard_spec.sata_ports is not None:

                if sata_used > motherboard_spec.sata_ports:

                    add_result(
                        "Incompatible",
                        "Selected SATA storage devices exceed "
                        "the motherboard SATA port limit.",
                        title="SATA Storage"
                    )

                elif sata_used > 0:

                    add_result(
                        "Compatible",
                        "Selected SATA storage devices fit the "
                        "motherboard SATA ports.",
                        title="SATA Storage"
                    )

            elif sata_used > 0:

                add_result(
                    "Warning",
                    "Motherboard SATA port information is missing.",
                    title="SATA Storage"
                )

        else:

            add_result(
                "Warning",
                "Motherboard hardware specifications are missing.",
                title="Storage"
            )

    # ==================================================
    # 8. PSU WATTAGE VS RECOMMENDED POWER
    # ==================================================

    psus = grouped.get("psu", [])

    if psus:

        psu_spec = get_hardware_spec(psus[0].product)
        psu_wattage = _as_int(psu_spec.psu_wattage) if psu_spec else None

        if psu_wattage:

            # Manufacturers publish a recommended PSU wattage for the whole
            # system (for example "550W" for an RTX 4060), so the build needs
            # the highest recommendation, not the sum of all of them.
            highest_recommended = 0
            recommended_by = None
            gpu_power_complete = True

            for component in components:

                spec = get_hardware_spec(component.product)
                recommended = (
                    _as_int(spec.recommended_psu_wattage) if spec else None
                )

                if recommended:

                    if recommended > highest_recommended:
                        highest_recommended = recommended
                        recommended_by = component.product.name

                elif component.category == "gpu":

                    gpu_power_complete = False

                    add_result(
                        "Warning",
                        f"Recommended PSU wattage information "
                        f"is missing for {component.product.name}.",
                        title="Power Supply"
                    )

            if highest_recommended > 0:

                if psu_wattage < highest_recommended:

                    add_result(
                        "Incompatible",
                        f"The {psu_wattage}W PSU is below the "
                        f"{highest_recommended}W recommended for "
                        f"{recommended_by}.",
                        title="Power Supply"
                    )

                else:

                    add_result(
                        "Compatible",
                        f"The {psu_wattage}W PSU meets the "
                        f"{highest_recommended}W recommended for "
                        f"{recommended_by}.",
                        title="Power Supply"
                    )

            elif gpus and gpu_power_complete:

                add_result(
                    "Warning",
                    "Recommended power requirements are missing "
                    "for the selected components.",
                    title="Power Supply"
                )

        else:

            add_result(
                "Warning",
                "PSU wattage information is missing.",
                title="Power Supply"
            )

    elif gpus:

        add_result(
            "Warning",
            "Select a power supply to check power requirements.",
            title="Power Supply"
        )

    # ==================================================
    # 9. MOTHERBOARD + CASE FORM FACTOR
    # ==================================================

    if motherboards and cases:

        motherboard_spec = get_hardware_spec(
            motherboards[0].product
        )

        case_spec = get_hardware_spec(cases[0].product)

        if motherboard_spec and case_spec:

            motherboard_form = _norm_text(
                motherboard_spec.motherboard_form_factor
            )

            supported_forms = (
                case_spec.case_supported_form_factors or []
            )

            if motherboard_form and supported_forms:

                if _norm_form_factor(motherboard_form) not in {
                    _norm_form_factor(form) for form in supported_forms
                }:

                    add_result(
                        "Incompatible",
                        "Motherboard form factor is not supported "
                        "by the selected PC case.",
                        title="Form Factor"
                    )

                else:

                    add_result(
                        "Compatible",
                        "Motherboard form factor is supported "
                        "by the selected PC case.",
                        title="Form Factor"
                    )

            else:

                add_result(
                    "Warning",
                    "Motherboard or case form factor information "
                    "is incomplete.",
                    title="Form Factor"
                )

        else:

            add_result(
                "Warning",
                "Motherboard or case hardware specifications "
                "are missing.",
                title="Form Factor"
            )

    # ==================================================
    # 10. CPU COOLER COMPATIBILITY
    # ==================================================

    coolers = grouped.get("cpu_cooler", [])

    if coolers:

        if not cpus:

            add_result(
                "Warning",
                "Select a CPU to check cooler socket compatibility.",
                title="CPU Cooler"
            )

        for cooler in coolers:

            cooler_spec = get_hardware_spec(cooler.product)

            if not cooler_spec:

                add_result(
                    "Warning",
                    f"CPU cooler specification is missing for "
                    f"{cooler.product.name}.",
                    title="CPU Cooler"
                )
                continue

            if cpus:

                cpu_spec = get_hardware_spec(cpus[0].product)
                supported_sockets = (
                    cooler_spec.cooler_supported_sockets or []
                )
                cpu_socket = (
                    _norm_text(cpu_spec.cpu_socket) if cpu_spec else ""
                )

                if cpu_socket and supported_sockets:

                    if not _value_in_list(cpu_socket, supported_sockets):

                        add_result(
                            "Incompatible",
                            f"{cooler.product.name} does not support "
                            f"the selected CPU socket.",
                            title="CPU Cooler Socket"
                        )

                    else:

                        add_result(
                            "Compatible",
                            f"{cooler.product.name} supports the "
                            f"selected CPU socket.",
                            title="CPU Cooler Socket"
                        )

                else:

                    add_result(
                        "Warning",
                        "CPU cooler socket compatibility "
                        "information is incomplete.",
                        title="CPU Cooler Socket"
                    )

            if cases:

                case_spec = get_hardware_spec(
                    cases[0].product
                )

                if case_spec:

                    cooler_height = _as_int(cooler_spec.cooler_height_mm)
                    max_height = _as_int(
                        case_spec.case_max_cpu_cooler_height_mm
                    )

                    if cooler_height and max_height:

                        if cooler_height > max_height:

                            add_result(
                                "Incompatible",
                                f"{cooler.product.name} is too tall "
                                f"for the selected PC case.",
                                title="CPU Cooler Height"
                            )

                        else:

                            add_result(
                                "Compatible",
                                f"{cooler.product.name} fits the "
                                f"PC case cooler clearance.",
                                title="CPU Cooler Height"
                            )

                    else:

                        add_result(
                            "Warning",
                            "CPU cooler or case height information "
                            "is incomplete.",
                            title="CPU Cooler Height"
                        )

            else:

                add_result(
                    "Warning",
                    "Select a PC case to check CPU cooler height "
                    "clearance.",
                    title="CPU Cooler Height"
                )

    # ==================================================
    # 10b. CPU NEEDS A COOLER / GRAPHICS OUTPUT
    # ==================================================

    if cpus:

        cpu_spec = get_hardware_spec(cpus[0].product)

        if (
            cpu_spec
            and cpu_spec.cpu_includes_cooler is False
            and not coolers
        ):

            add_result(
                "Warning",
                f"{cpus[0].product.name} does not include a stock "
                f"cooler. Add a CPU cooler to this build.",
                title="CPU Cooler"
            )

        if (
            cpu_spec
            and cpu_spec.cpu_integrated_graphics is False
            and not gpus
        ):

            add_result(
                "Incompatible",
                f"{cpus[0].product.name} has no integrated graphics. "
                f"Add a graphics card so the PC can display an image.",
                title="Graphics Output"
            )

    # ==================================================
    # 11. CASE FAN COMPATIBILITY
    # ==================================================

    fans = grouped.get("case_fan", [])

    if fans and cases:

        case_spec = get_hardware_spec(cases[0].product)

        if case_spec:

            fan_mounts = case_spec.case_fan_mounts or {}
            supported_sizes = (
                case_spec.case_supported_fan_sizes or []
            )

            total_fans_by_size = {}

            for fan in fans:

                fan_spec = get_hardware_spec(fan.product)
                fan_size = (
                    _as_int(fan_spec.fan_size_mm) if fan_spec else None
                )

                if not fan_size:

                    add_result(
                        "Warning",
                        f"Fan size information is missing for "
                        f"{fan.product.name}.",
                        title="Case Fan"
                    )
                    continue

                total_fans_by_size[fan_size] = (
                    total_fans_by_size.get(fan_size, 0)
                    + fan.quantity
                )

                if supported_sizes:

                    if not _value_in_list(
                        fan_size,
                        supported_sizes,
                        numeric=True
                    ):

                        add_result(
                            "Incompatible",
                            f"{fan.product.name} size is not supported "
                            f"by the selected PC case.",
                            title="Case Fan Size"
                        )

                    else:

                        add_result(
                            "Compatible",
                            f"{fan.product.name} size is supported "
                            f"by the selected PC case.",
                            title="Case Fan Size"
                        )

                else:

                    add_result(
                        "Warning",
                        "PC case supported fan size information "
                        "is missing.",
                        title="Case Fan Size"
                    )

            for fan_size, quantity in total_fans_by_size.items():

                maximum_mounts = _mount_limit(fan_mounts, fan_size)

                if maximum_mounts is not None:

                    if quantity > maximum_mounts:

                        add_result(
                            "Incompatible",
                            f"Selected {fan_size}mm case fans exceed "
                            f"the available case fan mounts.",
                            title="Case Fan Mounts"
                        )

                    else:

                        add_result(
                            "Compatible",
                            f"Selected {fan_size}mm case fans fit "
                            f"the available case fan mounts.",
                            title="Case Fan Mounts"
                        )

                else:

                    add_result(
                        "Warning",
                        f"Available {fan_size}mm fan mount "
                        f"information is missing from the case.",
                        title="Case Fan Mounts"
                    )

        else:

            add_result(
                "Warning",
                "PC case fan mounting information is missing.",
                title="Case Fan"
            )

    elif fans and not cases:

        add_result(
            "Warning",
            "Select a PC case to check case fan compatibility.",
            title="Case Fan"
        )

    # ==================================================
    # 12. FINAL COMPATIBILITY STATUS
    # ==================================================

    if any(
        result["status"] == "Incompatible"
        for result in results
    ):

        overall_status = "Incompatible"

    elif any(
        result["status"] == "Warning"
        for result in results
    ):

        overall_status = "Warning"

    else:

        overall_status = "Compatible"

    # ==================================================
    # 13. FIXED PER-PART SUMMARY
    # ==================================================

    parts = []

    for category, part_title in REPORT_PARTS:

        selected = grouped.get(category, [])
        related = [
            result for result in results
            if category in result["categories"]
        ]

        if related:

            status = max(
                (result["status"] for result in related),
                key=lambda value: STATUS_RANK.get(value, 1),
            )
            if status == "Compatible":

                # One short line naming the parts it was checked against
                partner_names = [
                    PART_TITLES[partner]
                    for partner, _title in REPORT_PARTS
                    if partner != category
                    and grouped.get(partner)
                    and any(
                        partner in result["categories"]
                        for result in related
                    )
                ]
                if partner_names:
                    reasons = [
                        "Compatible with the selected "
                        + _join_names(partner_names) + "."
                    ]
                else:
                    reasons = ["Compatible."]

            else:

                # Only the reasons it is not compatible
                reasons = [
                    result["message"] for result in related
                    if result["status"] != "Compatible"
                ]

                # A required part that is missing only needs that one line
                missing = [
                    result["message"] for result in related
                    if result["message"].endswith(" has not been selected.")
                ]
                if not selected and missing:
                    reasons = missing[:1]

        elif selected:

            status = "Not Checked"
            reasons = [
                NOT_CHECKED_HINTS.get(
                    category,
                    "No compatibility checks apply to this part yet.",
                )
            ]

        else:

            status = "Not Selected"
            reasons = [f"{part_title} is optional and has not been selected."]

        parts.append({
            "title": part_title,
            "products": [component.product.name for component in selected],
            "status": status,
            "reasons": list(dict.fromkeys(reasons)),
        })

    for result in results:
        result.pop("categories", None)

    return {
        "status": overall_status,
        "parts": parts,
        "results": results
    }
