import csv
from datetime import datetime, time

from django.db.models import Count, Q
from django.http import HttpResponse
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from catalog.models import AuditLog, Book, BookCopy
from circulation.models import Loan
from holds.models import Hold
from holds.services import get_queue_position


def _require_admin(request):
    if not (request.user.is_staff or request.user.is_superuser):
        return Response({"detail": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)
    return None


def _to_dt_start(value):
    if not value:
        return None
    dt = parse_datetime(value)
    if dt:
        return dt if timezone.is_aware(dt) else timezone.make_aware(dt)
    d = parse_date(value)
    if d:
        return timezone.make_aware(datetime.combine(d, time.min))
    return None


def _to_dt_end(value):
    if not value:
        return None
    dt = parse_datetime(value)
    if dt:
        return dt if timezone.is_aware(dt) else timezone.make_aware(dt)
    d = parse_date(value)
    if d:
        return timezone.make_aware(datetime.combine(d, time.max))
    return None


def _want_csv(request):
    return (
        (request.query_params.get("export") or "").lower() == "csv"
        or (request.query_params.get("format") or "").lower() == "csv"
    )


def _csv_response(filename, fieldnames, rows):
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    writer = csv.DictWriter(response, fieldnames=fieldnames)
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return response


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def admin_report_overdues_view(request):
    deny = _require_admin(request)
    if deny:
        return deny

    now = timezone.now()
    due_from = _to_dt_start(request.query_params.get("due_from"))
    due_to = _to_dt_end(request.query_params.get("due_to"))

    loans = Loan.objects.filter(returned_at__isnull=True, due_date__lt=now).select_related("user", "copy__book")
    if due_from:
        loans = loans.filter(due_date__gte=due_from)
    if due_to:
        loans = loans.filter(due_date__lte=due_to)

    rows = []
    for loan in loans.order_by("due_date", "id"):
        delta_days = (now.date() - loan.due_date.date()).days
        rows.append(
            {
                "loan_id": loan.id,
                "user_id": loan.user_id,
                "username": loan.user.username,
                "book_id": loan.copy.book_id,
                "title": loan.copy.book.title,
                "copy_id": loan.copy_id,
                "barcode": loan.copy.barcode,
                "due_date": loan.due_date.isoformat(),
                "days_overdue": max(delta_days, 0),
            }
        )

    if _want_csv(request):
        fields = ["loan_id", "user_id", "username", "book_id", "title", "copy_id", "barcode", "due_date", "days_overdue"]
        return _csv_response("overdues.csv", fields, rows)
    return Response({"count": len(rows), "results": rows}, status=status.HTTP_200_OK)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def admin_report_holds_view(request):
    deny = _require_admin(request)
    if deny:
        return deny

    status_filter = (request.query_params.get("status") or "").strip().upper()
    holds = Hold.objects.select_related("user", "book").all()
    if status_filter:
        holds = holds.filter(status=status_filter)

    rows = []
    for hold in holds.order_by("-created_at", "-id"):
        rows.append(
            {
                "hold_id": hold.id,
                "user_id": hold.user_id,
                "username": hold.user.username,
                "book_id": hold.book_id,
                "title": hold.book.title,
                "status": hold.status,
                "queue_position": get_queue_position(hold),
                "created_at": hold.created_at.isoformat() if hold.created_at else None,
                "pickup_deadline": hold.pickup_deadline.isoformat() if hold.pickup_deadline else None,
            }
        )

    if _want_csv(request):
        fields = ["hold_id", "user_id", "username", "book_id", "title", "status", "queue_position", "created_at", "pickup_deadline"]
        return _csv_response("holds.csv", fields, rows)
    return Response({"count": len(rows), "results": rows}, status=status.HTTP_200_OK)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def admin_report_popular_titles_view(request):
    deny = _require_admin(request)
    if deny:
        return deny

    date_from = _to_dt_start(request.query_params.get("date_from"))
    date_to = _to_dt_end(request.query_params.get("date_to"))
    top_n = int(request.query_params.get("top", 20))

    loans = Loan.objects.all()
    if date_from:
        loans = loans.filter(borrowed_at__gte=date_from)
    if date_to:
        loans = loans.filter(borrowed_at__lte=date_to)

    loan_counts = (
        loans.values("copy__book_id")
        .annotate(checkouts=Count("id"))
        .order_by("-checkouts")[:top_n]
    )
    book_ids = [x["copy__book_id"] for x in loan_counts if x["copy__book_id"]]
    books = Book.objects.filter(id__in=book_ids).prefetch_related("copies")
    book_map = {book.id: book for book in books}
    count_map = {x["copy__book_id"]: x["checkouts"] for x in loan_counts}

    rows = []
    for book_id in book_ids:
        book = book_map.get(book_id)
        if not book:
            continue
        copies = list(book.copies.all())
        rows.append(
            {
                "book_id": book.id,
                "title": book.title,
                "author": book.author,
                "checkouts": count_map.get(book.id, 0),
                "copies_total": len(copies),
                "on_shelf": sum(1 for c in copies if c.status == BookCopy.Status.ON_SHELF),
                "loaned": sum(1 for c in copies if c.status == BookCopy.Status.LOANED),
            }
        )

    if _want_csv(request):
        fields = ["book_id", "title", "author", "checkouts", "copies_total", "on_shelf", "loaned"]
        return _csv_response("popular_titles.csv", fields, rows)
    return Response({"count": len(rows), "results": rows}, status=status.HTTP_200_OK)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def admin_report_inventory_view(request):
    deny = _require_admin(request)
    if deny:
        return deny

    books = Book.objects.prefetch_related("copies").all().order_by("title", "id")
    rows = []
    for book in books:
        copies = list(book.copies.all())
        rows.append(
            {
                "book_id": book.id,
                "title": book.title,
                "author": book.author,
                "copies_total": len(copies),
                "on_shelf": sum(1 for c in copies if c.status == BookCopy.Status.ON_SHELF),
                "loaned": sum(1 for c in copies if c.status == BookCopy.Status.LOANED),
                "in_transit": sum(1 for c in copies if c.status == BookCopy.Status.IN_TRANSIT),
                "lost": sum(1 for c in copies if c.status == BookCopy.Status.LOST),
                "removed": sum(1 for c in copies if c.status == BookCopy.Status.REMOVED),
            }
        )

    if _want_csv(request):
        fields = ["book_id", "title", "author", "copies_total", "on_shelf", "loaned", "in_transit", "lost", "removed"]
        return _csv_response("inventory.csv", fields, rows)
    return Response({"count": len(rows), "results": rows}, status=status.HTTP_200_OK)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def admin_audit_logs_view(request):
    deny = _require_admin(request)
    if deny:
        return deny

    action = (request.query_params.get("action") or "").strip().upper()
    target_model = (request.query_params.get("target_model") or "").strip()
    actor_id = request.query_params.get("actor_id")
    date_from = _to_dt_start(request.query_params.get("date_from"))
    date_to = _to_dt_end(request.query_params.get("date_to"))
    q = (request.query_params.get("q") or "").strip()

    logs = AuditLog.objects.select_related("actor").all().order_by("-timestamp", "-id")
    if action:
        logs = logs.filter(action=action)
    if target_model:
        logs = logs.filter(target_model__iexact=target_model)
    if actor_id:
        logs = logs.filter(actor_id=actor_id)
    if date_from:
        logs = logs.filter(timestamp__gte=date_from)
    if date_to:
        logs = logs.filter(timestamp__lte=date_to)
    if q:
        logs = logs.filter(Q(target_pk__icontains=q) | Q(reason__icontains=q))

    rows = []
    for log in logs[:500]:
        rows.append(
            {
                "id": log.id,
                "timestamp": log.timestamp.isoformat(),
                "actor_id": log.actor_id,
                "action": log.action,
                "target_model": log.target_model,
                "target_pk": log.target_pk,
                "reason": log.reason,
            }
        )

    if _want_csv(request):
        fields = ["id", "timestamp", "actor_id", "action", "target_model", "target_pk", "reason"]
        return _csv_response("audit_logs.csv", fields, rows)
    return Response({"count": len(rows), "results": rows}, status=status.HTTP_200_OK)
