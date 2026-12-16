from django.core.management.base import BaseCommand
from inventory.notifications import queue_digest, process_notifications


class Command(BaseCommand):
    help = "Process up to 100 notifications; optionally queue the daily digest."

    def add_arguments(self, parser):
        parser.add_argument("--digest", action="store_true")

    def handle(self, *args, **options):
        queued = queue_digest() if options["digest"] else 0
        sent = process_notifications()
        self.stdout.write(f"Digest messages queued: {queued}; delivered: {sent}")
