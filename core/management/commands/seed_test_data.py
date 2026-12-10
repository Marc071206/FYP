from pathlib import Path
from runpy import run_path

from django.conf import settings
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Seed the database with repeatable demo and test accounts."

    def handle(self, *args, **options):
        script_path = Path(settings.BASE_DIR) / "seed_screenshot_data.py"
        run_path(str(script_path))
