
def get_hardware_spec(product):
    """
    Get hardware specification for a product.
    Return None if the product has no specification.
    """
    return getattr(product, "hardware_spec", None)


def check_build_compatibility(build):
    """
    Check hardware compatibility for a PC build.

    Status:
    - Compatible
    - Warning
    - Incompatible
    """

    components = list(
        build.components.select_related(
            "product",
            "product__category"
        ).all()
    )

    # --------------------------------------------------
    # GROUP COMPONENTS BY CATEGORY
    # --------------------------------------------------

    grouped = {}

    for component in components:
        grouped.setdefault(component.category, []).append(component)

    results = []

    def add_result(title, status, message):
        results.append({
            "title": title,
            "status": status,
            "message": message,
        })

    def add_missing_spec_warning(title, product_name):
        add_result(
            title,
            "Warning",
            f"Hardware specification is missing for {product_name}."
        )

    # --------------------------------------------------
    # 1. REQUIRED COMPONENTS
    # --------------------------------------------------

    required_categories = {
        "cpu": "CPU",
        "motherboard": "Motherboard",
        "ram": "RAM",
        "storage": "Storage",
        "psu": "Power Supply",
        "case": "PC Case",
    }

    for category, display_name in required_categories.items():

        if not grouped.get(category):

            add_result(
                f"Missing {display_name}",
                "Warning",
                f"No {display_name} has been added to this build yet."
            )

    # --------------------------------------------------
    # 2. SINGLE COMPONENT LIMIT
    # --------------------------------------------------

    single_categories = {
        "cpu": "CPU",
        "motherboard": "Motherboard",
        "psu": "Power Supply",
        "case": "PC Case",
    }

    for category, display_name in single_categories.items():

        selected = grouped.get(category, [])

        if len(selected) > 1:

            add_result(
                f"{display_name} Selection",
                "Incompatible",
                f"Only one {display_name} can be selected in a build."
            )

    # --------------------------------------------------
    # GET SELECTED COMPONENTS
    # --------------------------------------------------

    cpus = grouped.get("cpu", [])
    motherboards = grouped.get("motherboard", [])
    rams = grouped.get("ram", [])
    gpus = grouped.get("gpu", [])
    storages = grouped.get("storage", [])
    psus = grouped.get("psu", [])
    cases = grouped.get("case", [])
    coolers = grouped.get("cpu_cooler", [])
    case_fans = grouped.get("case_fan", [])

    cpu = cpus[0].product if cpus else None
    motherboard = motherboards[0].product if motherboards else None
    psu = psus[0].product if psus else None
    pc_case = cases[0].product if cases else None

    # --------------------------------------------------
    # 3. CPU + MOTHERBOARD SOCKET
    # --------------------------------------------------

    if cpu and motherboard:

        cpu_spec = get_hardware_spec(cpu)
        motherboard_spec = get_hardware_spec(motherboard)

        if not cpu_spec:

            add_missing_spec_warning(
                "CPU Socket",
                cpu.name
            )

        elif not motherboard_spec:

            add_missing_spec_warning(
                "Motherboard Socket",
                motherboard.name
            )

        elif (
            not cpu_spec.cpu_socket
            or not motherboard_spec.motherboard_socket
        ):

            add_result(
                "CPU Socket",
                "Warning",
                "CPU or motherboard socket information is incomplete."
            )

        elif cpu_spec.cpu_socket == motherboard_spec.motherboard_socket:

            add_result(
                "CPU Socket",
                "Compatible",
                f"CPU socket {cpu_spec.cpu_socket} matches "
                "the motherboard."
            )

        else:

            add_result(
                "CPU Socket",
                "Incompatible",
                f"CPU uses {cpu_spec.cpu_socket}, but motherboard "
                f"uses {motherboard_spec.motherboard_socket}."
            )

    # --------------------------------------------------
    # 4. RAM GENERATION + SLOT CAPACITY
    # --------------------------------------------------

    if rams and motherboard:

        motherboard_spec = get_hardware_spec(motherboard)

        if not motherboard_spec:

            add_missing_spec_warning(
                "RAM Compatibility",
                motherboard.name
            )

        else:

            ram_generations = []

            for component in rams:

                ram_spec = get_hardware_spec(component.product)

                if not ram_spec:

                    add_missing_spec_warning(
                        "RAM Generation",
                        component.product.name
                    )

                    continue

                if not ram_spec.ram_generation:

                    add_result(
                        "RAM Generation",
                        "Warning",
                        f"RAM generation is missing for "
                        f"{component.product.name}."
                    )

                    continue

                ram_generations.append(ram_spec.ram_generation)

            if motherboard_spec.ram_generation:

                for generation in ram_generations:

                    if generation != motherboard_spec.ram_generation:

                        add_result(
                            "RAM Generation",
                            "Incompatible",
                            f"RAM uses {generation}, but motherboard "
                            f"supports {motherboard_spec.ram_generation}."
                        )

                    else:

                        add_result(
                            "RAM Generation",
                            "Compatible",
                            f"{generation} is supported by "
                            "the motherboard."
                        )

            else:

                add_result(
                    "RAM Generation",
                    "Warning",
                    "Motherboard RAM generation information is missing."
                )

            # Check total RAM module quantity

            total_ram_modules = sum(
                component.quantity for component in rams
            )

            if motherboard_spec.ram_slots is None:

                add_result(
                    "RAM Slot Capacity",
                    "Warning",
                    "Motherboard RAM slot information is missing."
                )

            elif total_ram_modules <= motherboard_spec.ram_slots:

                add_result(
                    "RAM Slot Capacity",
                    "Compatible",
                    f"{total_ram_modules} RAM module(s) selected. "
                    f"Motherboard supports "
                    f"{motherboard_spec.ram_slots} slot(s)."
                )

            else:

                add_result(
                    "RAM Slot Capacity",
                    "Incompatible",
                    f"{total_ram_modules} RAM module(s) selected, "
                    f"but motherboard only has "
                    f"{motherboard_spec.ram_slots} slot(s)."
                )

    # --------------------------------------------------
    # 5. GPU + PC CASE LENGTH
    # --------------------------------------------------

    if gpus and pc_case:

        case_spec = get_hardware_spec(pc_case)

        for component in gpus:

            gpu_spec = get_hardware_spec(component.product)

            if not gpu_spec:

                add_missing_spec_warning(
                    "GPU Length",
                    component.product.name
                )

            elif not case_spec:

                add_missing_spec_warning(
                    "Case GPU Clearance",
                    pc_case.name
                )

            elif (
                gpu_spec.gpu_length_mm is None
                or case_spec.case_max_gpu_length_mm is None
            ):

                add_result(
                    "GPU Length",
                    "Warning",
                    "GPU length or case clearance information is missing."
                )

            elif (
                gpu_spec.gpu_length_mm
                <= case_spec.case_max_gpu_length_mm
            ):

                add_result(
                    "GPU Length",
                    "Compatible",
                    f"GPU length is {gpu_spec.gpu_length_mm} mm. "
                    f"Case supports up to "
                    f"{case_spec.case_max_gpu_length_mm} mm."
                )

            else:

                add_result(
                    "GPU Length",
                    "Incompatible",
                    f"GPU length is {gpu_spec.gpu_length_mm} mm, "
                    f"but case supports only "
                    f"{case_spec.case_max_gpu_length_mm} mm."
                )

    # --------------------------------------------------
    # 6. STORAGE + MOTHERBOARD SLOTS
    # --------------------------------------------------

    if storages and motherboard:

        motherboard_spec = get_hardware_spec(motherboard)

        if not motherboard_spec:

            add_missing_spec_warning(
                "Storage Compatibility",
                motherboard.name
            )

        else:

            m2_count = 0
            sata_count = 0

            for component in storages:

                storage_spec = get_hardware_spec(component.product)

                if not storage_spec:

                    add_missing_spec_warning(
                        "Storage Interface",
                        component.product.name
                    )

                    continue

                interface = storage_spec.storage_interface

                if interface in ["M.2 NVMe", "M.2 SATA"]:

                    m2_count += component.quantity

                elif interface == "SATA":

                    sata_count += component.quantity

                else:

                    add_result(
                        "Storage Interface",
                        "Warning",
                        f"Storage interface is missing for "
                        f"{component.product.name}."
                    )

            # M.2 slots

            if m2_count:

                if motherboard_spec.m2_slots is None:

                    add_result(
                        "M.2 Slot Capacity",
                        "Warning",
                        "Motherboard M.2 slot information is missing."
                    )

                elif m2_count <= motherboard_spec.m2_slots:

                    add_result(
                        "M.2 Slot Capacity",
                        "Compatible",
                        f"{m2_count} M.2 drive(s) selected. "
                        f"Motherboard has "
                        f"{motherboard_spec.m2_slots} M.2 slot(s)."
                    )

                else:

                    add_result(
                        "M.2 Slot Capacity",
                        "Incompatible",
                        f"{m2_count} M.2 drive(s) selected, but "
                        f"motherboard has only "
                        f"{motherboard_spec.m2_slots} M.2 slot(s)."
                    )

            # SATA ports

            if sata_count:

                if motherboard_spec.sata_ports is None:

                    add_result(
                        "SATA Port Capacity",
                        "Warning",
                        "Motherboard SATA port information is missing."
                    )

                elif sata_count <= motherboard_spec.sata_ports:

                    add_result(
                        "SATA Port Capacity",
                        "Compatible",
                        f"{sata_count} SATA drive(s) selected. "
                        f"Motherboard has "
                        f"{motherboard_spec.sata_ports} SATA port(s)."
                    )

                else:

                    add_result(
                        "SATA Port Capacity",
                        "Incompatible",
                        f"{sata_count} SATA drive(s) selected, but "
                        f"motherboard has only "
                        f"{motherboard_spec.sata_ports} SATA port(s)."
                    )

    # --------------------------------------------------
    # 7. PSU + GPU POWER REQUIREMENT
    # --------------------------------------------------

    if psu and gpus:

        psu_spec = get_hardware_spec(psu)

        if not psu_spec:

            add_missing_spec_warning(
                "Power Supply",
                psu.name
            )

        elif psu_spec.psu_wattage is None:

            add_result(
                "Power Supply",
                "Warning",
                "Power supply wattage information is missing."
            )

        else:

            for component in gpus:

                gpu_spec = get_hardware_spec(component.product)

                if not gpu_spec:

                    add_missing_spec_warning(
                        "GPU Power Requirement",
                        component.product.name
                    )

                elif gpu_spec.recommended_psu_wattage is None:

                    add_result(
                        "GPU Power Requirement",
                        "Warning",
                        f"Recommended PSU wattage is missing for "
                        f"{component.product.name}."
                    )

                elif (
                    psu_spec.psu_wattage
                    >= gpu_spec.recommended_psu_wattage
                ):

                    add_result(
                        "Power Supply",
                        "Compatible",
                        f"PSU provides {psu_spec.psu_wattage}W. "
                        f"GPU recommends at least "
                        f"{gpu_spec.recommended_psu_wattage}W."
                    )

                else:

                    add_result(
                        "Power Supply",
                        "Incompatible",
                        f"PSU provides {psu_spec.psu_wattage}W, "
                        f"but GPU recommends at least "
                        f"{gpu_spec.recommended_psu_wattage}W."
                    )

    elif psu and not gpus:

        add_result(
            "Power Supply",
            "Warning",
            "GPU has not been selected. Full system power requirements "
            "cannot be evaluated yet."
        )

    # --------------------------------------------------
    # 8. MOTHERBOARD + PC CASE FORM FACTOR
    # --------------------------------------------------

    if motherboard and pc_case:

        motherboard_spec = get_hardware_spec(motherboard)
        case_spec = get_hardware_spec(pc_case)

        if not motherboard_spec:

            add_missing_spec_warning(
                "Motherboard Form Factor",
                motherboard.name
            )

        elif not case_spec:

            add_missing_spec_warning(
                "Case Form Factor",
                pc_case.name
            )

        elif not motherboard_spec.motherboard_form_factor:

            add_result(
                "Form Factor",
                "Warning",
                "Motherboard form factor information is missing."
            )

        elif not case_spec.case_supported_form_factors:

            add_result(
                "Form Factor",
                "Warning",
                "Case supported form factor information is missing."
            )

        elif (
            motherboard_spec.motherboard_form_factor
            in case_spec.case_supported_form_factors
        ):

            add_result(
                "Form Factor",
                "Compatible",
                f"Case supports "
                f"{motherboard_spec.motherboard_form_factor} "
                "motherboards."
            )

        else:

            add_result(
                "Form Factor",
                "Incompatible",
                f"Case does not support "
                f"{motherboard_spec.motherboard_form_factor} "
                "motherboards."
            )

    # --------------------------------------------------
    # 9. CPU COOLER + CPU SOCKET
    # --------------------------------------------------

    if coolers and cpu:

        cpu_spec = get_hardware_spec(cpu)

        for component in coolers:

            cooler_spec = get_hardware_spec(component.product)

            if not cooler_spec:

                add_missing_spec_warning(
                    "CPU Cooler Socket",
                    component.product.name
                )

            elif not cpu_spec:

                add_missing_spec_warning(
                    "CPU Socket",
                    cpu.name
                )

            elif not cpu_spec.cpu_socket:

                add_result(
                    "CPU Cooler Socket",
                    "Warning",
                    "CPU socket information is missing."
                )

            elif not cooler_spec.cooler_supported_sockets:

                add_result(
                    "CPU Cooler Socket",
                    "Warning",
                    "Cooler supported socket information is missing."
                )

            elif (
                cpu_spec.cpu_socket
                in cooler_spec.cooler_supported_sockets
            ):

                add_result(
                    "CPU Cooler Socket",
                    "Compatible",
                    f"Cooler supports CPU socket "
                    f"{cpu_spec.cpu_socket}."
                )

            else:

                add_result(
                    "CPU Cooler Socket",
                    "Incompatible",
                    f"Cooler does not support CPU socket "
                    f"{cpu_spec.cpu_socket}."
                )

    # --------------------------------------------------
    # 10. CPU COOLER + PC CASE HEIGHT
    # --------------------------------------------------

    if coolers and pc_case:

        case_spec = get_hardware_spec(pc_case)

        for component in coolers:

            cooler_spec = get_hardware_spec(component.product)

            if not cooler_spec:

                add_missing_spec_warning(
                    "CPU Cooler Height",
                    component.product.name
                )

            elif not case_spec:

                add_missing_spec_warning(
                    "Case Cooler Clearance",
                    pc_case.name
                )

            elif (
                cooler_spec.cooler_height_mm is None
                or case_spec.case_max_cpu_cooler_height_mm is None
            ):

                add_result(
                    "CPU Cooler Height",
                    "Warning",
                    "Cooler height or case clearance information is missing."
                )

            elif (
                cooler_spec.cooler_height_mm
                <= case_spec.case_max_cpu_cooler_height_mm
            ):

                add_result(
                    "CPU Cooler Height",
                    "Compatible",
                    f"Cooler height is "
                    f"{cooler_spec.cooler_height_mm} mm. "
                    f"Case supports up to "
                    f"{case_spec.case_max_cpu_cooler_height_mm} mm."
                )

            else:

                add_result(
                    "CPU Cooler Height",
                    "Incompatible",
                    f"Cooler height is "
                    f"{cooler_spec.cooler_height_mm} mm, "
                    f"but case supports only "
                    f"{case_spec.case_max_cpu_cooler_height_mm} mm."
                )

    # --------------------------------------------------
    # 11. CASE FAN + PC CASE COMPATIBILITY
    # --------------------------------------------------

    if case_fans:

        if not cases:

            add_result(
                "Case Fan Compatibility",
                "Warning",
                "Please select a PC case to check fan compatibility."
            )

        else:

            case_spec = get_hardware_spec(cases[0].product)

            if not case_spec:

                add_missing_spec_warning(
                    "Case Fan Compatibility",
                    cases[0].product.name
                )

            elif not case_spec.case_supported_fan_sizes:

                add_result(
                    "Case Fan Compatibility",
                    "Warning",
                    "PC case supported fan sizes information is missing."
                )

            elif not case_spec.case_fan_mounts:

                add_result(
                    "Case Fan Mount Capacity",
                    "Warning",
                    "PC case fan mounting capacity information is missing."
                )

            else:

                supported_sizes = case_spec.case_supported_fan_sizes
                fan_mounts = case_spec.case_fan_mounts

                # Count selected fans by size

                fan_counts = {}

                for component in case_fans:

                    fan_spec = get_hardware_spec(component.product)

                    if not fan_spec:

                        add_missing_spec_warning(
                            "Case Fan Size",
                            component.product.name
                        )

                        continue

                    if fan_spec.fan_size_mm is None:

                        add_result(
                            "Case Fan Size",
                            "Warning",
                            f"Fan size information is missing for "
                            f"{component.product.name}."
                        )

                        continue

                    fan_size = fan_spec.fan_size_mm

                    fan_counts[fan_size] = (
                        fan_counts.get(fan_size, 0)
                        + component.quantity
                    )

                # Check supported sizes and mounting capacity

                for fan_size, selected_quantity in fan_counts.items():

                    if fan_size not in supported_sizes:

                        add_result(
                            "Case Fan Size",
                            "Incompatible",
                            f"PC case does not support "
                            f"{fan_size}mm fans."
                        )

                        continue

                    mount_quantity = fan_mounts.get(str(fan_size))

                    if mount_quantity is None:

                        add_result(
                            "Case Fan Mount Capacity",
                            "Warning",
                            f"Mounting capacity for {fan_size}mm "
                            f"fans is not specified."
                        )

                        continue

                    try:
                        mount_quantity = int(mount_quantity)

                    except (TypeError, ValueError):

                        add_result(
                            "Case Fan Mount Capacity",
                            "Warning",
                            f"Invalid mounting capacity information "
                            f"for {fan_size}mm fans."
                        )

                        continue

                    if selected_quantity <= mount_quantity:

                        add_result(
                            "Case Fan Mount Capacity",
                            "Compatible",
                            f"{selected_quantity} x {fan_size}mm fans "
                            f"selected. Case supports up to "
                            f"{mount_quantity}."
                        )

                    else:

                        add_result(
                            "Case Fan Mount Capacity",
                            "Incompatible",
                            f"{selected_quantity} x {fan_size}mm fans "
                            f"selected, but case supports only "
                            f"{mount_quantity}."
                        )

    # --------------------------------------------------
    # 12. FINAL COMPATIBILITY STATUS
    # --------------------------------------------------

    if not results:

        overall_status = "Warning"

    elif any(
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
        "overall_status": overall_status,
        "results": results,
    }
