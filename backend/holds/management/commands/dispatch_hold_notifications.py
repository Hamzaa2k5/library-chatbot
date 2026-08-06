from django.core.management.base import BaseCommand, CommandError
from django.core.cache import cache
from django.utils import timezone

from holds.services import dispatch_pending_notifications


class Command(BaseCommand):
    help = "Dispatch pending hold notifications (email delivery retry worker)."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=200)

    def handle(self, *args, **options):
        limit = max(1, int(options.get("limit", 200)))
        try:
            stats = dispatch_pending_notifications(limit=limit)
        except Exception as exc:
            raise CommandError(f"Notification dispatch failed: {exc}") from exc
        cache.set(
            "holds_notification_dispatch_last_run",
            timezone.now().isoformat(),
            timeout=60 * 60 * 24 * 7,
        )

        message = (
            f"Dispatch hold notifications: attempted={stats['attempted']} "
            f"sent={stats['sent']} failed={stats['failed']}"
        )
        self.stdout.write(self.style.SUCCESS(message))
