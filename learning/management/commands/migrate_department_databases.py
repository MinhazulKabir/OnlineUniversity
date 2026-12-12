from django.core.management import BaseCommand, call_command

from learning.database import configure_department_database
from learning.models import Department

class Command(BaseCommand):
    help = "Apply learning app migrations to every department's separate database."

    def handle(self, *args, **options):
        departments = list(Department.objects.all())
        for department in departments:
            alias = configure_department_database(department)
            call_command("migrate", "learning", database=alias, interactive=False, verbosity=0)
        self.stdout.write(self.style.SUCCESS(f"Migrated {len(departments)} department databases."))
