import csv
import json
from datetime import datetime, time

from django.db.models import Count, Q
from django.http import HttpResponse
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from catalog.models import AuditLog, Book, BookCopy
from circulation.models import Loan
from holds.models import Hold
from holds.services import get_queue_position
from .throttles import AdminAuditRateThrottle, AdminReportsRateThrottle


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


def _parse_positive_int(raw_value, default, max_value):
    try:
        value = int(raw_value)
    except (TypeError, ValueError):
        return default
    if value < 1:
        return default
    if value > max_value:
        return max_value
    return value


def _paginate_rows(rows, request):
    page = _parse_positive_int(request.query_params.get("page"), 1, 100000)
    page_size = _parse_positive_int(request.query_params.get("page_size"), 25, 200)
    total = len(rows)
    start = (page - 1) * page_size
    end = start + page_size
    page_rows = rows[start:end]
    return page, page_size, total, page_rows


def _json_or_csv_response(request, filename, fieldnames, rows):
    if _want_csv(request):
        return _csv_response(filename, fieldnames, rows)
    page, page_size, total, page_rows = _paginate_rows(rows, request)
    return Response(
        {
            "count": total,
            "meta": {"page": page, "page_size": page_size, "returned": len(page_rows)},
            "results": page_rows,
        },
        status=status.HTTP_200_OK,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
@throttle_classes([AdminReportsRateThrottle])
def admin_report_overdues_view(request):
    deny = _require_admin(request)
    if deny:
        return deny

    now = timezone.now()
    due_from = _to_dt_start(request.query_params.get("due_from"))
    due_to = _to_dt_end(request.query_params.get("due_to"))
    user_id = request.query_params.get("user_id")
    book_id = request.query_params.get("book_id")
    q = (request.query_params.get("q") or "").strip()
    min_days_overdue = _parse_positive_int(request.query_params.get("min_days_overdue"), 0, 10000)

    loans = Loan.objects.filter(returned_at__isnull=True, due_date__lt=now).select_related("user", "copy__book")
    if due_from:
        loans = loans.filter(due_date__gte=due_from)
    if due_to:
        loans = loans.filter(due_date__lte=due_to)
    if user_id:
        loans = loans.filter(user_id=user_id)
    if book_id:
        loans = loans.filter(copy__book_id=book_id)
    if q:
        loans = loans.filter(
            Q(user__username__icontains=q)
            | Q(copy__book__title__icontains=q)
            | Q(copy__barcode__icontains=q)
        )

    rows = []
    for loan in loans.order_by("due_date", "id"):
        delta_days = (now.date() - loan.due_date.date()).days
        if delta_days < min_days_overdue:
            continue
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

    fields = ["loan_id", "user_id", "username", "book_id", "title", "copy_id", "barcode", "due_date", "days_overdue"]
    return _json_or_csv_response(request, "overdues.csv", fields, rows)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
@throttle_classes([AdminReportsRateThrottle])
def admin_report_holds_view(request):
    deny = _require_admin(request)
    if deny:
        return deny

    status_filter = (request.query_params.get("status") or "").strip().upper()
    user_id = request.query_params.get("user_id")
    book_id = request.query_params.get("book_id")
    created_from = _to_dt_start(request.query_params.get("created_from"))
    created_to = _to_dt_end(request.query_params.get("created_to"))
    q = (request.query_params.get("q") or "").strip()
    holds = Hold.objects.select_related("user", "book").all()
    if status_filter:
        holds = holds.filter(status=status_filter)
    if user_id:
        holds = holds.filter(user_id=user_id)
    if book_id:
        holds = holds.filter(book_id=book_id)
    if created_from:
        holds = holds.filter(created_at__gte=created_from)
    if created_to:
        holds = holds.filter(created_at__lte=created_to)
    if q:
        holds = holds.filter(Q(user__username__icontains=q) | Q(book__title__icontains=q))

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

    fields = ["hold_id", "user_id", "username", "book_id", "title", "status", "queue_position", "created_at", "pickup_deadline"]
    return _json_or_csv_response(request, "holds.csv", fields, rows)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
@throttle_classes([AdminReportsRateThrottle])
def admin_report_popular_titles_view(request):
    deny = _require_admin(request)
    if deny:
        return deny

    date_from = _to_dt_start(request.query_params.get("date_from"))
    date_to = _to_dt_end(request.query_params.get("date_to"))
    top_n = _parse_positive_int(request.query_params.get("top"), 20, 200)
    q = (request.query_params.get("q") or "").strip().lower()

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
        if q and q not in book.title.lower() and q not in book.author.lower():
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

    fields = ["book_id", "title", "author", "checkouts", "copies_total", "on_shelf", "loaned"]
    return _json_or_csv_response(request, "popular_titles.csv", fields, rows)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
@throttle_classes([AdminReportsRateThrottle])
def admin_report_inventory_view(request):
    deny = _require_admin(request)
    if deny:
        return deny

    q = (request.query_params.get("q") or "").strip()
    status_filter = (request.query_params.get("status") or "").strip().upper()
    branch_id = request.query_params.get("branch_id")

    books = Book.objects.prefetch_related("copies").all().order_by("title", "id")
    if q:
        books = books.filter(
            Q(title__icontains=q) | Q(author__icontains=q) | Q(isbn__icontains=q)
        )
    if status_filter in {
        BookCopy.Status.ON_SHELF,
        BookCopy.Status.LOANED,
        BookCopy.Status.IN_TRANSIT,
        BookCopy.Status.LOST,
        BookCopy.Status.REMOVED,
    }:
        books = books.filter(copies__status=status_filter)
    if branch_id:
        books = books.filter(copies__branch_id=branch_id)

    books = books.distinct()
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

    fields = ["book_id", "title", "author", "copies_total", "on_shelf", "loaned", "in_transit", "lost", "removed"]
    return _json_or_csv_response(request, "inventory.csv", fields, rows)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
@throttle_classes([AdminAuditRateThrottle])
def admin_audit_logs_view(request):
    deny = _require_admin(request)
    if deny:
        return deny

    action = (request.query_params.get("action") or "").strip().upper()
    target_model = (request.query_params.get("target_model") or "").strip()
    actor_id = request.query_params.get("actor_id")
    actor_username = (request.query_params.get("actor_username") or "").strip()
    target_pk = (request.query_params.get("target_pk") or "").strip()
    date_from = _to_dt_start(request.query_params.get("date_from"))
    date_to = _to_dt_end(request.query_params.get("date_to"))
    q = (request.query_params.get("q") or "").strip()
    include_changes = (request.query_params.get("include_changes") or "").strip().lower() in {"1", "true", "yes"}

    logs = AuditLog.objects.select_related("actor").all().order_by("-timestamp", "-id")
    if action:
        logs = logs.filter(action=action)
    if target_model:
        logs = logs.filter(target_model__iexact=target_model)
    if actor_id:
        logs = logs.filter(actor_id=actor_id)
    if actor_username:
        logs = logs.filter(actor__username__icontains=actor_username)
    if target_pk:
        logs = logs.filter(target_pk=target_pk)
    if date_from:
        logs = logs.filter(timestamp__gte=date_from)
    if date_to:
        logs = logs.filter(timestamp__lte=date_to)
    if q:
        logs = logs.filter(Q(target_pk__icontains=q) | Q(reason__icontains=q))

    rows = []
    if _want_csv(request):
        iter_logs = logs[:2000]
    else:
        page = _parse_positive_int(request.query_params.get("page"), 1, 100000)
        page_size = _parse_positive_int(request.query_params.get("page_size"), 25, 200)
        start = (page - 1) * page_size
        end = start + page_size
        iter_logs = logs[start:end]

    for log in iter_logs:
        row = {
            "id": log.id,
            "timestamp": log.timestamp.isoformat(),
            "actor_id": log.actor_id,
            "actor_username": log.actor.username if log.actor else "",
            "action": log.action,
            "target_model": log.target_model,
            "target_pk": log.target_pk,
            "reason": log.reason,
            "before_json": json.dumps(log.before) if log.before is not None else "",
            "after_json": json.dumps(log.after) if log.after is not None else "",
        }
        if include_changes:
            row["before"] = log.before
            row["after"] = log.after
        rows.append(row)

    fields = [
        "id",
        "timestamp",
        "actor_id",
        "actor_username",
        "action",
        "target_model",
        "target_pk",
        "reason",
        "before_json",
        "after_json",
    ]
    if _want_csv(request):
        return _csv_response("audit_logs.csv", fields, rows)

    total = logs.count()
    page = _parse_positive_int(request.query_params.get("page"), 1, 100000)
    page_size = _parse_positive_int(request.query_params.get("page_size"), 25, 200)
    return Response(
        {
            "count": total,
            "meta": {"page": page, "page_size": page_size, "returned": len(rows)},
            "results": rows,
        },
        status=status.HTTP_200_OK,
    )
