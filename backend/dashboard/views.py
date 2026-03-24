from datetime import timedelta

from django.contrib.auth import get_user_model
from django.conf import settings
from django.core.cache import cache
from django.db.models import Count, Sum
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.models import EventRegistration, Profile
from catalog.models import BookCopy
from circulation.models import Loan
from fines.models import Fine
from holds.models import Hold


User = get_user_model()


def _get_role(user):
    try:
        return user.profile.role
    except Profile.DoesNotExist:
        return Profile.Role.STUDENT
    except AttributeError:
        return Profile.Role.STUDENT


def _require_role(user, allowed_roles):
    role = _get_role(user)
    if role in allowed_roles:
        return True
    if user.is_staff or user.is_superuser:
        return True
    return False


def _loan_status(loan):
    if loan.returned_at:
        return "RETURNED"
    now = timezone.now()
    if loan.due_date < now:
        return "OVERDUE"
    if loan.due_date < now + timedelta(days=3):
        return "DUE_SOON"
    return "OK"


@extend_schema(responses={200: OpenApiTypes.OBJECT, 403: OpenApiTypes.OBJECT})
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def student_dashboard(request):
    user = request.user
    active_loans = Loan.objects.filter(user=user, returned_at__isnull=True).select_related("copy__book")
    holds = Hold.objects.filter(user=user).select_related("book")
    fines = Fine.objects.filter(user=user, paid=False)

    loans_payload = [
        {
            "loan_id": loan.id,
            "title": loan.copy.book.title if loan.copy and loan.copy.book else "",
            "due_date": loan.due_date,
            "status": _loan_status(loan),
        }
        for loan in active_loans
    ]
    holds_payload = [
        {
            "hold_id": hold.id,
            "title": hold.book.title if hold.book else "",
            "status": hold.status,
        }
        for hold in holds
    ]
    fines_total = fines.aggregate(total=Sum("amount")).get("total") or 0
    fines_payload = {
        "total": float(fines_total),
        "items": [
            {
                "fine_id": fine.id,
                "amount": float(fine.amount),
                "reason": fine.reason,
                "paid": fine.paid,
            }
            for fine in fines
        ],
    }

    profile = {
        "id": user.id,
        "username": user.username,
        "role": _get_role(user),
    }

    return Response(
        {
            "profile": profile,
            "loans": loans_payload,
            "holds": holds_payload,
            "fines": fines_payload,
            "links": {
                "search": "/api/v1/catalog/search/",
                "new_arrivals": "/api/v1/catalog/feeds/new-arrivals/",
                "trending": "/api/v1/catalog/feeds/trending/",
            },
        }
    )


@extend_schema(responses={200: OpenApiTypes.OBJECT, 403: OpenApiTypes.OBJECT})
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def librarian_dashboard(request):
    if not _require_role(request.user, {Profile.Role.LIBRARIAN, Profile.Role.ADMIN}):
        return Response({"detail": "Forbidden"}, status=403)

    now = timezone.now()
    due_today = Loan.objects.filter(
        returned_at__isnull=True, due_date__date=now.date()
    ).count()
    overdues = Loan.objects.filter(
        returned_at__isnull=True, due_date__lt=now
    ).count()
    holds_ready = Hold.objects.filter(status=Hold.Status.READY).count()
    on_shelf = BookCopy.objects.filter(status=BookCopy.Status.ON_SHELF).count()

    return Response(
        {
            "counts": {
                "due_today": due_today,
                "overdues": overdues,
                "holds_ready": holds_ready,
                "on_shelf": on_shelf,
            },
            "quick_actions": {
                "issue": "/api/loans/borrow/",
                "return": "/api/loans/loans/{loan_id}/return/",
                "renew": "/api/loans/loans/{loan_id}/renew/",
            },
        }
    )


@extend_schema(responses={200: OpenApiTypes.OBJECT, 403: OpenApiTypes.OBJECT})
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def admin_dashboard(request):
    if not _require_role(request.user, {Profile.Role.ADMIN}):
        return Response({"detail": "Forbidden"}, status=403)

    now = timezone.now()
    active_loans = Loan.objects.filter(returned_at__isnull=True).count()
    new_users_30d = User.objects.filter(date_joined__gte=now - timedelta(days=30)).count()
    fines_total = Fine.objects.filter(paid=False).aggregate(total=Sum("amount")).get("total") or 0
    event_registrations = EventRegistration.objects.filter(status=EventRegistration.Status.REGISTERED).count()

    return Response(
        {
            "metrics": {
                "active_loans": active_loans,
                "new_users_30d": new_users_30d,
                "fines_total_unpaid": float(fines_total),
                "event_registrations": event_registrations,
            },
            "integrations": {
                "notifications": "enabled" if cache.get("holds_notification_dispatch_last_run") else "pending_worker",
                "sso": "configured" if bool(getattr(settings, "SSO_CLIENT_ID", "")) else "disabled",
            },
        }
    )
