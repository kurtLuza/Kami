from django.core.management.base import BaseCommand

from attendance.seed import seed


class Command(BaseCommand):
    help = "Load sample data if the database is empty. --reset restores it."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true")

    def handle(self, *args, reset=False, **options):
        seed(reset=reset)
