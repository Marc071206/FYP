
from .models import HardwareSpecification


def get_hardware_spec(product):
    try:
        return product.hardware_spec
    except HardwareSpecification.DoesNotExist:
        return None


def check_build_compatibility(build):

    components = build.components.select_related(
        "product",
        "product__category"
    )

    grouped = {}

    for component in components:
        category = component.category

        if category not in grouped:
            grouped[category] = []

        grouped[category].append(component)

    results = []

    def add_result(status, message):
        results.append({
            "status": status,
            "message": message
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
                f"{display_name} has not been selected."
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
                f"can be installed in one PC build."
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

            if (
                cpu_spec.cpu_socket
                and motherboard_spec.motherboard_socket
            ):

                if (
                    cpu_spec.cpu_socket
                    != motherboard_spec.motherboard_socket
                ):

                    add_result(
                        "Incompatible",
                        "CPU socket does not match "
                        "the motherboard socket."
                    )

            else:

                add_result(
                    "Warning",
                    "CPU or motherboard socket information "
                    "is incomplete."
                )

        else:

            add_result(
                "Warning",
                "CPU or motherboard hardware specifications "
                "are missing."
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

            for ram in rams:

                ram_spec = get_hardware_spec(ram.product)

                if not ram_spec:

                    capacity_information_complete = False
                    add_result(
                        "Warning",
                        f"RAM specification is missing for "
                        f"{ram.product.name}."
                    )
                    continue

                # RAM generation check
                if (
                    ram_spec.ram_generation
                    and motherboard_spec.ram_generation
                ):

                    if (
                        ram_spec.ram_generation
                        != motherboard_spec.ram_generation
                    ):

                        add_result(
                            "Incompatible",
                            f"{ram.product.name} uses "
                            f"{ram_spec.ram_generation}, but the "
                            f"motherboard supports "
                            f"{motherboard_spec.ram_generation}."
                        )

                elif (
                    not ram_spec.ram_generation
                    or not motherboard_spec.ram_generation
                ):

                    add_result(
                        "Warning",
                        "RAM generation information is incomplete."
                    )

                # RAM capacity calculation
                if ram_spec.ram_capacity_gb:

                    total_ram_capacity += (
                        ram_spec.ram_capacity_gb
                        * ram.quantity
                    )

                else:

                    capacity_information_complete = False

            # RAM slot check
            total_ram_quantity = sum(
                ram.quantity for ram in rams
            )

            if motherboard_spec.ram_slots:

                if (
                    total_ram_quantity
                    > motherboard_spec.ram_slots
                ):

                    add_result(
                        "Incompatible",
                        "Total RAM quantity exceeds "
                        "the motherboard RAM slot limit."
                    )

            else:

                add_result(
                    "Warning",
                    "Motherboard RAM slot information is missing."
                )

            # RAM maximum capacity check
            if motherboard_spec.ram_capacity_gb:

                if capacity_information_complete:

                    if (
                        total_ram_capacity
                        > motherboard_spec.ram_capacity_gb
                    ):

                        add_result(
                            "Incompatible",
                            "Total RAM capacity exceeds "
                            "the motherboard maximum RAM capacity."
                        )

                else:

                    add_result(
                        "Warning",
                        "RAM capacity compatibility cannot be "
                        "fully checked because some RAM capacity "
                        "information is missing."
                    )

            else:

                add_result(
                    "Warning",
                    "Motherboard maximum RAM capacity "
                    "information is missing."
                )

        else:

            add_result(
                "Warning",
                "Motherboard hardware specifications are missing."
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

                    if (
                        gpu_spec.gpu_length_mm
                        and case_spec.case_max_gpu_length_mm
                    ):

                        if (
                            gpu_spec.gpu_length_mm
                            > case_spec.case_max_gpu_length_mm
                        ):

                            add_result(
                                "Incompatible",
                                f"{gpu.product.name} is too long "
                                f"for the selected PC case."
                            )

                    else:

                        add_result(
                            "Warning",
                            f"GPU or PC case length information "
                            f"is incomplete for {gpu.product.name}."
                        )

                else:

                    add_result(
                        "Warning",
                        f"GPU specification is missing for "
                        f"{gpu.product.name}."
                    )

        else:

            add_result(
                "Warning",
                "PC case hardware specifications are missing."
            )

    # ==================================================
    # 6. GPU + MOTHERBOARD PCIE SLOT COMPATIBILITY
    # ==================================================

    if gpus and motherboards:

        motherboard_spec = get_hardware_spec(
            motherboards[0].product
        )

        if motherboard_spec:

            if motherboard_spec.pcie_slots:

                total_gpu_slot_usage = 0
                slot_information_complete = True

                for gpu in gpus:

                    gpu_spec = get_hardware_spec(gpu.product)

                    if gpu_spec and gpu_spec.gpu_slot_usage:

                        total_gpu_slot_usage += (
                            gpu_spec.gpu_slot_usage
                            * gpu.quantity
                        )

                    else:

                        slot_information_complete = False

                        add_result(
                            "Warning",
                            f"GPU PCIe slot usage information is "
                            f"missing for {gpu.product.name}."
                        )

                if slot_information_complete:

                    if (
                        total_gpu_slot_usage
                        > motherboard_spec.pcie_slots
                    ):

                        add_result(
                            "Incompatible",
                            "Total GPU slot usage exceeds "
                            "the motherboard available PCIe slots."
                        )

            else:

                add_result(
                    "Warning",
                    "Motherboard PCIe slot information is missing."
                )

        else:

            add_result(
                "Warning",
                "Motherboard hardware specifications are missing."
            )

    elif gpus and not motherboards:

        add_result(
            "Warning",
            "Select a motherboard to check GPU PCIe slot compatibility."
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
                        f"{storage.product.name}."
                    )
                    continue

                interface = storage_spec.storage_interface

                if interface in ["M.2 NVMe", "M.2 SATA"]:

                    m2_used += storage.quantity

                elif interface == "SATA":

                    sata_used += storage.quantity

                else:

                    add_result(
                        "Warning",
                        f"Storage interface information is missing "
                        f"for {storage.product.name}."
                    )

            if motherboard_spec.m2_slots:

                if m2_used > motherboard_spec.m2_slots:

                    add_result(
                        "Incompatible",
                        "Selected M.2 storage devices exceed "
                        "the motherboard M.2 slot limit."
                    )

            elif m2_used > 0:

                add_result(
                    "Warning",
                    "Motherboard M.2 slot information is missing."
                )

            if motherboard_spec.sata_ports:

                if sata_used > motherboard_spec.sata_ports:

                    add_result(
                        "Incompatible",
                        "Selected SATA storage devices exceed "
                        "the motherboard SATA port limit."
                    )

            elif sata_used > 0:

                add_result(
                    "Warning",
                    "Motherboard SATA port information is missing."
                )

        else:

            add_result(
                "Warning",
                "Motherboard hardware specifications are missing."
            )

    # ==================================================
    # 8. PSU + GPU POWER COMPATIBILITY
    # ==================================================

    psus = grouped.get("psu", [])

    if psus and gpus:

        psu_spec = get_hardware_spec(psus[0].product)

        if psu_spec and psu_spec.psu_wattage:

            for gpu in gpus:

                gpu_spec = get_hardware_spec(gpu.product)

                if gpu_spec:

                    if gpu_spec.recommended_psu_wattage:

                        if (
                            psu_spec.psu_wattage
                            < gpu_spec.recommended_psu_wattage
                        ):

                            add_result(
                                "Incompatible",
                                f"PSU wattage is lower than the "
                                f"recommended requirement for "
                                f"{gpu.product.name}."
                            )

                    else:

                        add_result(
                            "Warning",
                            f"Recommended PSU wattage information "
                            f"is missing for {gpu.product.name}."
                        )

                else:

                    add_result(
                        "Warning",
                        f"GPU specification is missing for "
                        f"{gpu.product.name}."
                    )

        else:

            add_result(
                "Warning",
                "PSU wattage information is missing."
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

            motherboard_form = (
                motherboard_spec.motherboard_form_factor
            )

            supported_forms = (
                case_spec.case_supported_form_factors or []
            )

            if motherboard_form and supported_forms:

                if motherboard_form not in supported_forms:

                    add_result(
                        "Incompatible",
                        "Motherboard form factor is not supported "
                        "by the selected PC case."
                    )

            else:

                add_result(
                    "Warning",
                    "Motherboard or case form factor information "
                    "is incomplete."
                )

        else:

            add_result(
                "Warning",
                "Motherboard or case hardware specifications "
                "are missing."
            )

    # ==================================================
    # 10. CPU COOLER COMPATIBILITY
    # ==================================================

    coolers = grouped.get("cpu_cooler", [])

    if coolers:

        for cooler in coolers:

            cooler_spec = get_hardware_spec(cooler.product)

            if not cooler_spec:

                add_result(
                    "Warning",
                    f"CPU cooler specification is missing for "
                    f"{cooler.product.name}."
                )
                continue

            # CPU socket check
            if cpus:

                cpu_spec = get_hardware_spec(cpus[0].product)

                if cpu_spec and cooler_spec.cooler_supported_sockets:

                    if (
                        cpu_spec.cpu_socket
                        not in cooler_spec.cooler_supported_sockets
                    ):

                        add_result(
                            "Incompatible",
                            f"{cooler.product.name} does not support "
                            f"the selected CPU socket."
                        )

                else:

                    add_result(
                        "Warning",
                        "CPU cooler socket compatibility "
                        "information is incomplete."
                    )

            # Case cooler height check
            if cases:

                case_spec = get_hardware_spec(
                    cases[0].product
                )

                if case_spec:

                    if (
                        cooler_spec.cooler_height_mm
                        and case_spec.case_max_cpu_cooler_height_mm
                    ):

                        if (
                            cooler_spec.cooler_height_mm
                            > case_spec.case_max_cpu_cooler_height_mm
                        ):

                            add_result(
                                "Incompatible",
                                f"{cooler.product.name} is too tall "
                                f"for the selected PC case."
                            )

                    else:

                        add_result(
                            "Warning",
                            "CPU cooler or case height information "
                            "is incomplete."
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

                if not fan_spec or not fan_spec.fan_size_mm:

                    add_result(
                        "Warning",
                        f"Fan size information is missing for "
                        f"{fan.product.name}."
                    )
                    continue

                fan_size = str(fan_spec.fan_size_mm)

                total_fans_by_size[fan_size] = (
                    total_fans_by_size.get(fan_size, 0)
                    + fan.quantity
                )

                if supported_sizes:

                    if fan_spec.fan_size_mm not in supported_sizes:

                        add_result(
                            "Incompatible",
                            f"{fan.product.name} size is not supported "
                            f"by the selected PC case."
                        )

            for fan_size, quantity in total_fans_by_size.items():

                maximum_mounts = fan_mounts.get(fan_size)

                if maximum_mounts is not None:

                    if quantity > maximum_mounts:

                        add_result(
                            "Incompatible",
                            f"Selected {fan_size}mm case fans exceed "
                            f"the available case fan mounts."
                        )

                else:

                    add_result(
                        "Warning",
                        f"Available {fan_size}mm fan mount "
                        f"information is missing from the case."
                    )

        else:

            add_result(
                "Warning",
                "PC case fan mounting information is missing."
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

    return {
        "status": overall_status,
        "results": results
    }
