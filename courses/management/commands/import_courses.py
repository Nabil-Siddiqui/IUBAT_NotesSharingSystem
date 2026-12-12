import csv

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Department
from courses.models import Course


class Command(BaseCommand):
    help = "Import CSE courses from a CSV file"

    @transaction.atomic
    def handle(self, *args, **options):
        path = settings.BASE_DIR / "data" / "cse_courses.csv"

        if not path.exists():
            raise CommandError("Course CSV file not found.")

        department = Department.objects.filter(code="03").first()

        if department is None:
            raise CommandError("CSE department not found.")

        with path.open(encoding="utf-8-sig", newline="") as file:
            for row in csv.DictReader(file):
                Course.objects.update_or_create(
                    code=row["code"].strip(),
                    defaults={
                        "name": row["name"].strip(),
                        "department": department,
                    },
                )

        self.stdout.write(
            self.style.SUCCESS("Courses imported successfully.")
        )