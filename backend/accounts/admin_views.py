import csv
import json
import re
from datetime import datetime, time

from django.db.models import Count, Q
from django.http import HttpResponse
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from catalog.models import AuditLog, Book, BookCopy
from circulation.models import Loan
from holds.models import Hold
from holds.services import get_queue_position
from .throttles import AdminAuditRateThrottle, AdminReportsRateThrottle

AUDIT_ALLOWED_QUERY_PARAMS = {
    "action",
    "target_model",
    "target_pk",
    "actor_id",
    "actor_username",
    "date_from",
    "date_to",
    "q",
    "include_changes",
    "page",
    "page_size",
    "export",
    "format",
    "limit",
}
AUDIT_DEFAULT_LOOKBACK_DAYS = 90
AUDIT_CSV_MAX_ROWS = 1000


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


def _parse_positive_int_strict(raw_value, default, max_value, field_name):
    if raw_value is None or raw_value == "":
        return default, None
    try:
        value = int(raw_value)
    except (TypeError, ValueError):
        return None, f"Invalid {field_name}: must be a positive integer."
    if value < 1:
        return None, f"Invalid {field_name}: must be >= 1."
    if value > max_value:
        return max_value, None
    return value, None


def _parse_dt_strict(raw_value, label, parser):
    if raw_value is None or raw_value == "":
        return None, None
    dt = parser(raw_value)
    if dt is None:
        return None, f"Invalid {label}: use ISO datetime or YYYY-MM-DD."
    return dt, None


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


@extend_schema(exclude=True)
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


@extend_schema(exclude=True)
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


@extend_schema(exclude=True)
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


@extend_schema(exclude=True)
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


@extend_schema(exclude=True)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
@throttle_classes([AdminAuditRateThrottle])
def admin_audit_logs_view(request):
    deny = _require_admin(request)
    if deny:
        return deny

    unknown_params = set(request.query_params.keys()) - AUDIT_ALLOWED_QUERY_PARAMS
    if unknown_params:
        return Response(
            {"detail": "Unknown query parameters.", "unknown": sorted(unknown_params)},
            status=status.HTTP_400_BAD_REQUEST,
        )

    action = (request.query_params.get("action") or "").strip().upper()
    target_model = (request.query_params.get("target_model") or "").strip()
    actor_id = request.query_params.get("actor_id")
    actor_username = (request.query_params.get("actor_username") or "").strip()
    target_pk = (request.query_params.get("target_pk") or "").strip()
    date_from, date_from_err = _parse_dt_strict(
        request.query_params.get("date_from"), "date_from", _to_dt_start
    )
    date_to, date_to_err = _parse_dt_strict(
        request.query_params.get("date_to"), "date_to", _to_dt_end
    )
    if date_from_err or date_to_err:
        return Response(
            {"detail": date_from_err or date_to_err},
            status=status.HTTP_400_BAD_REQUEST,
        )
    q = (request.query_params.get("q") or "").strip()
    include_changes = (request.query_params.get("include_changes") or "").strip().lower() in {"1", "true", "yes"}
    export_limit, export_limit_err = _parse_positive_int_strict(
        request.query_params.get("limit"), 500, AUDIT_CSV_MAX_ROWS, "limit"
    )
    if export_limit_err:
        return Response({"detail": export_limit_err}, status=status.HTTP_400_BAD_REQUEST)
    page, page_err = _parse_positive_int_strict(
        request.query_params.get("page"), 1, 100000, "page"
    )
    if page_err:
        return Response({"detail": page_err}, status=status.HTTP_400_BAD_REQUEST)
    page_size, page_size_err = _parse_positive_int_strict(
        request.query_params.get("page_size"), 25, 200, "page_size"
    )
    if page_size_err:
        return Response({"detail": page_size_err}, status=status.HTTP_400_BAD_REQUEST)

    allowed_actions = {choice[0] for choice in AuditLog.Action.choices}
    if action and action not in allowed_actions:
        return Response(
            {"detail": f"Invalid action. Allowed: {sorted(allowed_actions)}"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if actor_id and not actor_id.isdigit():
        return Response(
            {"detail": "Invalid actor_id: must be numeric."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if target_model and not re.match(r"^[A-Za-z_][A-Za-z0-9_]{0,99}$", target_model):
        return Response(
            {"detail": "Invalid target_model format."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if len(target_pk) > 100:
        return Response(
            {"detail": "Invalid target_pk length."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if date_from and date_to and date_from > date_to:
        return Response(
            {"detail": "Invalid date range: date_from cannot be after date_to."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    default_window_applied = False
    if date_from is None and date_to is None:
        date_from = timezone.now() - timezone.timedelta(days=AUDIT_DEFAULT_LOOKBACK_DAYS)
        default_window_applied = True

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
        iter_logs = logs[:export_limit]
    else:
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
    return Response(
        {
            "count": total,
            "meta": {
                "page": page,
                "page_size": page_size,
                "returned": len(rows),
                "default_window_applied": default_window_applied,
                "csv_limit_max": AUDIT_CSV_MAX_ROWS,
            },
            "results": rows,
        },
        status=status.HTTP_200_OK,
    )
