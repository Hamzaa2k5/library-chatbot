from rest_framework.decorators import api_view, throttle_classes
from rest_framework.response import Response

from .throttles import HealthRateThrottle

@api_view(["GET"])
@throttle_classes([HealthRateThrottle])
def health_check(request):
    """Simple health check endpoint to verify API is running."""
    return Response({"status": "ok"})
