import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "FYP.settings")

import django

django.setup()

from django.db import connection


with connection.cursor() as cursor:
    for name, offset, abbreviation in (
        ("UTC", 0, "UTC"),
        ("Asia/Kuala_Lumpur", 28800, "+08"),
    ):
        cursor.execute(
            "DELETE FROM mysql.time_zone_name WHERE Name = %s",
            [name],
        )
        cursor.execute("INSERT INTO mysql.time_zone (Use_leap_seconds) VALUES ('N')")
        timezone_id = cursor.lastrowid
        cursor.execute(
            "INSERT INTO mysql.time_zone_name (Name, Time_zone_id) VALUES (%s, %s)",
            [name, timezone_id],
        )
        cursor.execute(
            "INSERT INTO mysql.time_zone_transition_type "
            "(Time_zone_id, Transition_type_id, Offset, Is_DST, Abbreviation) "
            "VALUES (%s, 0, %s, 0, %s)",
            [timezone_id, offset, abbreviation],
        )
        cursor.execute(
            "INSERT IGNORE INTO mysql.time_zone_transition "
            "(Time_zone_id, Transition_time, Transition_type_id) "
            "VALUES (%s, %s, 0)",
            [timezone_id, -2147483648],
        )
    cursor.execute(
        "SELECT CONVERT_TZ(%s, %s, %s)",
        ["2026-12-10 06:00:00", "UTC", "Asia/Kuala_Lumpur"],
    )
    print("converted:", cursor.fetchone()[0])
