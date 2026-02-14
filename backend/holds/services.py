from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from catalog.models import BookCopy
from .models import Hold, HoldNotification


ACTIVE_STATUSES = [Hold.Status.QUEUED, Hold.Status.READY]
TERMINAL_STATUSES = [
    Hold.Status.CANCELLED,
    Hold.Status.EXPIRED,
    Hold.Status.FULFILLED,
    Hold.Status.SKIPPED,
    Hold.Status.UNCOLLECTABLE,
]


def _pickup_deadline(now=None):
    days = getattr(settings, "HOLD_PICKUP_DAYS", 3)
    base = now or timezone.now()
    return base + timezone.timedelta(days=days)


def _ordered_active_holds(book):
    return Hold.objects.filter(book=book, status__in=ACTIVE_STATUSES).order_by(
        "created_at", "id"
    )


def get_queue_position(hold):
    if hold.status not in ACTIVE_STATUSES:
        return None
    holds = list(_ordered_active_holds(hold.book).values_list("id", flat=True))
    try:
        return holds.index(hold.id) + 1
    except ValueError:
        return None


def book_has_available_copy(book):
    return BookCopy.objects.filter(
        book=book, status=BookCopy.Status.ON_SHELF
    ).exists()


def place_hold(user, book):
    if book_has_available_copy(book):
        raise ValueError("copies_available")
    existing = Hold.objects.filter(
        user=user, book=book, status__in=ACTIVE_STATUSES
    ).first()
    if existing:
        raise ValueError("duplicate_hold")
    return Hold.objects.create(user=user, book=book, status=Hold.Status.QUEUED)


def cancel_hold(user, hold, allow_staff=False):
    if hold.user_id != user.id and not (allow_staff and getattr(user, "is_staff", False)):
        raise PermissionError("forbidden")
    if hold.status in TERMINAL_STATUSES:
        return hold
    with transaction.atomic():
        was_ready = hold.status == Hold.Status.READY
        hold.status = Hold.Status.CANCELLED
        hold.pickup_deadline = None
        hold.save(update_fields=["status", "pickup_deadline"])
        if was_ready:
            _promote_next_hold(hold.book)
    return hold


def skip_hold(hold, staff_user, reason, now=None):
    if not getattr(staff_user, "is_staff", False):
        raise PermissionError("forbidden")
    if not reason or not str(reason).strip():
        raise ValueError("reason_required")
    if hold.status not in [Hold.Status.QUEUED, Hold.Status.READY]:
        raise ValueError("invalid_status")
    current = now or timezone.now()
    with transaction.atomic():
        hold = Hold.objects.select_for_update().get(id=hold.id)
        if hold.status not in [Hold.Status.QUEUED, Hold.Status.READY]:
            raise ValueError("invalid_status")
        hold.status = Hold.Status.SKIPPED
        hold.staff_action_reason = str(reason).strip()
        hold.staff_action_at = current
        hold.staff_action_by = staff_user
        hold.pickup_deadline = None
        hold.save(
            update_fields=[
                "status",
                "staff_action_reason",
                "staff_action_at",
                "staff_action_by",
                "pickup_deadline",
            ]
        )
        _promote_next_hold(hold.book, now=current)
    return hold


def mark_hold_uncollectable(hold, staff_user, reason, now=None):
    if not getattr(staff_user, "is_staff", False):
        raise PermissionError("forbidden")
    if not reason or not str(reason).strip():
        raise ValueError("reason_required")
    if hold.status != Hold.Status.READY:
        raise ValueError("invalid_status")
    current = now or timezone.now()
    with transaction.atomic():
        hold = Hold.objects.select_for_update().get(id=hold.id)
        if hold.status != Hold.Status.READY:
            raise ValueError("invalid_status")
        hold.status = Hold.Status.UNCOLLECTABLE
        hold.staff_action_reason = str(reason).strip()
        hold.staff_action_at = current
        hold.staff_action_by = staff_user
        hold.pickup_deadline = None
        hold.save(
            update_fields=[
                "status",
                "staff_action_reason",
                "staff_action_at",
                "staff_action_by",
                "pickup_deadline",
            ]
        )
        _promote_next_hold(hold.book, now=current)
    return hold


def process_copy_returned(copy, now=None):
    return _promote_next_hold(copy.book, now=now)


def _promote_next_hold(book, now=None):
    next_hold = (
        Hold.objects.filter(book=book, status=Hold.Status.QUEUED)
        .order_by("created_at", "id")
        .first()
    )
    if not next_hold:
        return None
    next_hold.status = Hold.Status.READY
    next_hold.pickup_deadline = _pickup_deadline(now=now)
    next_hold.save(update_fields=["status", "pickup_deadline"])
    _notify_ready(next_hold)
    return next_hold


def expire_overdue_holds(now=None):
    current = now or timezone.now()
    expired = []
    overdue = Hold.objects.filter(
        status=Hold.Status.READY, pickup_deadline__lt=current
    ).order_by("pickup_deadline", "created_at", "id")
    for hold in overdue:
        with transaction.atomic():
            hold.status = Hold.Status.EXPIRED
            hold.save(update_fields=["status"])
            expired.append(hold)
            _notify_expired(hold)
            _promote_next_hold(hold.book, now=current)
    return expired


def _notify_ready(hold):
    payload = {
        "hold_id": hold.id,
        "book_id": hold.book_id,
        "book_title": hold.book.title,
        "pickup_deadline": hold.pickup_deadline.isoformat()
        if hold.pickup_deadline
        else None,
    }
    try:
        HoldNotification.objects.create(
            hold=hold,
            user=hold.user,
            event_type=HoldNotification.Event.READY,
            payload=payload,
        )
    except IntegrityError:
        return None


def _notify_expired(hold):
    payload = {
        "hold_id": hold.id,
        "book_id": hold.book_id,
        "book_title": hold.book.title,
    }
    try:
        HoldNotification.objects.create(
            hold=hold,
            user=hold.user,
            event_type=HoldNotification.Event.EXPIRED,
            payload=payload,
        )
    except IntegrityError:
        return None
