from decimal import Decimal
from django.db.models import Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.permissions import IsAdminOrLibrarian

from django.contrib.auth.models import User
from catalog.models import AuditLog
from config import settings
from .models import Fine
from .serializers import FineSerializer, FineStatusSerializer


def _target_user_for_fines(request):
    """
    If staff passes user_id (future-proof for when borrow uses user_id),
    calculate/check fines for that user. Otherwise default to request.user.
    """
    user_id = request.data.get("user_id") or request.query_params.get("user_id")
    if user_id and request.user.is_staff:
        return get_object_or_404(User, id=user_id)
    return request.user


@extend_schema(responses={200: OpenApiTypes.OBJECT})
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def fines_list_view(request):
    """
    GET /api/fines/
    - Admin/staff: list all fines
    - Normal user: list own fines
    """
    qs = Fine.objects.all().order_by("-created_at")
    if not request.user.is_staff:
        qs = qs.filter(user=request.user)
    return Response(FineSerializer(qs, many=True).data, status=status.HTTP_200_OK)


@extend_schema(responses={200: OpenApiTypes.OBJECT})
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def fines_status_view(request):
    """
    GET /api/fines/status/
    Returns unpaid_total + threshold + is_blocked
    Unpaid = not paid AND not waived
    """
    user = request.user
    qs = Fine.objects.filter(user=user, paid=False, waived=False)
    unpaid_total = qs.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")

    payload = {
        "unpaid_total": unpaid_total.quantize(Decimal("0.01")),
        "threshold": settings.FINE_BLOCK_THRESHOLD.quantize(Decimal("0.01")),
        "is_blocked": unpaid_total > settings.FINE_BLOCK_THRESHOLD,
    }
    return Response(FineStatusSerializer(payload).data, status=status.HTTP_200_OK)


@extend_schema(request=OpenApiTypes.OBJECT, responses={200: OpenApiTypes.OBJECT, 403: OpenApiTypes.OBJECT})
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def fine_pay_view(request, fine_id: int):
    """
    POST /api/fines/<id>/pay/
    User can pay own fine; staff can pay any.
    """
    fine = get_object_or_404(Fine, id=fine_id)

    if (not request.user.is_staff) and fine.user_id != request.user.id:
        return Response({"detail": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

    before = {"paid": fine.paid, "waived": fine.waived}
    fine.paid = True
    fine.save(update_fields=["paid"])

    AuditLog.objects.create(
        actor=request.user,
        action=AuditLog.Action.UPDATE,
        target_model="Fine",
        target_pk=str(fine.id),
        before=before,
        after={"paid": fine.paid, "waived": fine.waived},
        reason="Fine paid"
    )

    return Response({"detail": "Fine paid"}, status=status.HTTP_200_OK)


@extend_schema(request=OpenApiTypes.OBJECT, responses={200: OpenApiTypes.OBJECT, 403: OpenApiTypes.OBJECT})
@api_view(["POST"])
@permission_classes([IsAdminOrLibrarian])
def fine_waive_view(request, fine_id: int):
    """
    POST /api/fines/<id>/waive/
    Staff only. Logs waiver event (Sprint requirement).
    """
    fine = get_object_or_404(Fine, id=fine_id)

    reason = request.data.get("reason", "Waived by staff")
    before = {"waived": fine.waived, "waived_reason": fine.waived_reason}

    fine.waived = True
    fine.waived_at = timezone.now()
    fine.waived_reason = reason
    fine.save(update_fields=["waived", "waived_at", "waived_reason"])

    AuditLog.objects.create(
        actor=request.user,
        action=AuditLog.Action.UPDATE,
        target_model="Fine",
        target_pk=str(fine.id),
        before=before,
        after={"waived": fine.waived, "waived_reason": fine.waived_reason},
        reason="Fine waived"
    )

    return Response({"detail": "Fine waived"}, status=status.HTTP_200_OK)
