import time
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand

class Command(BaseCommand):
    help = "Delete the error log when it is at least ten days old."

    def handle(self, *args, **options):
        log_file = Path(settings.BASE_DIR) / "logs" / "errors.log"
        period_file = Path(f"{log_file}.started")
        if period_file.exists() and time.time() - float(period_file.read_text(encoding="utf-8").strip()) >= 10 * 24 * 60 * 60:
            if log_file.exists():
                log_file.unlink()
            period_file.unlink()
            self.stdout.write("Expired error log deleted.")
        else:
            self.stdout.write("No expired error log.")
