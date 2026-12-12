import csv

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import InterestArea
from courses.models import Course


class Command(BaseCommand):
    help = "Map courses to their relevant interest areas"

    @transaction.atomic
    def handle(self, *args, **options):
        path = settings.BASE_DIR / "data" / "course_interests.csv"

        if not path.exists():
            raise CommandError("Course interest CSV file not found.")

        count = 0

        with path.open(encoding="utf-8-sig", newline="") as file:
            for row in csv.DictReader(file):
                code = row["code"].strip()

                try:
                    course = Course.objects.get(code=code)
                except Course.DoesNotExist:
                    raise CommandError(f"Course not found: {code}")

                interests = []

                for name in row["interests"].split("|"):
                    name = name.strip()

                    try:
                        interest = InterestArea.objects.get(name=name)
                    except InterestArea.DoesNotExist:
                        raise CommandError(
                            f"Interest area not found: {name}"
                        )

                    interests.append(interest)

                course.interests.set(interests)
                count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Interest areas mapped to {count} courses successfully."
            )
        )