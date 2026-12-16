import time
from zoneinfo import ZoneInfo
from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone
from inventory.notifications import queue_digest, process_notifications


class Command(BaseCommand):
    help = "Run notification worker and daily digest continuously; use one process or a scheduled run_jobs command."

    def handle(self, *args, **options):
        while True:
            now = timezone.now().astimezone(ZoneInfo(settings.DIGEST_TIME_ZONE))
            if now.hour >= 9:
                queue_digest()
            process_notifications()
            time.sleep(30)
