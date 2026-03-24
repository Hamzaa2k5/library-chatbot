from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view, throttle_classes
from rest_framework.response import Response
from django.core.cache import cache
from django.db import connection
from django.utils import timezone

from .throttles import HealthRateThrottle

@extend_schema(responses={200: OpenApiTypes.OBJECT})
@api_view(["GET"])
@throttle_classes([HealthRateThrottle])
def health_check(request):
    """Operational health check: API + DB + hold expiry scheduler heartbeat."""
    db_ok = True
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        db_ok = False

    scheduler_last_run = cache.get("holds_expire_last_run")
    notifier_last_run = cache.get("holds_notification_dispatch_last_run")
    scheduler_ok = scheduler_last_run is not None

    status_value = "ok" if db_ok else "degraded"
    return Response(
        {
            "status": status_value,
            "checks": {
                "database": "ok" if db_ok else "error",
                "holds_expire_scheduler": "ok" if scheduler_ok else "unknown",
                "holds_notification_dispatch": "ok" if notifier_last_run else "unknown",
            },
            "scheduler": {
                "holds_expire_last_run": scheduler_last_run,
                "holds_notification_dispatch_last_run": notifier_last_run,
                "generated_at": timezone.now().isoformat(),
            },
        }
    )
