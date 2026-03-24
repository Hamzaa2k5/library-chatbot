import logging

from django.core.cache import cache
from django.core.management.base import CommandError
from django.core.management.base import BaseCommand
from django.utils import timezone

from holds.services import expire_overdue_holds


logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Expire overdue READY holds and progress queue."

    def handle(self, *args, **options):
        try:
            stats = expire_overdue_holds()
            message = (
                f"Expired holds job: expired={stats['expired']} "
                f"advanced={stats['advanced']} released={stats['released']}"
            )
            cache.set("holds_expire_last_run", timezone.now().isoformat(), timeout=60 * 60 * 24 * 7)
            logger.info(message)
            self.stdout.write(self.style.SUCCESS(message))
        except Exception as exc:
            logger.exception("Expired holds job failed")
            raise CommandError(f"Expired holds job failed: {exc}")
