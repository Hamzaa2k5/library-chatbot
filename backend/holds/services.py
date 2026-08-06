from django.conf import settings
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.utils import timezone

from catalog.models import AuditLog, BookCopy
from circulation.models import Loan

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
    return BookCopy.objects.filter(book=book, status=BookCopy.Status.ON_SHELF).exists()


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
        hold = Hold.objects.select_for_update().select_related("reserved_copy").get(id=hold.id)
        was_ready = hold.status == Hold.Status.READY
        reserved_copy = hold.reserved_copy
        hold.status = Hold.Status.CANCELLED
        hold.pickup_deadline = None
        hold.terminal_reason = "Cancelled by user"
        hold.reserved_copy = None
        hold.save(update_fields=["status", "pickup_deadline", "terminal_reason", "reserved_copy"])
        if was_ready:
            progress_queue_for_book(hold.book, now=timezone.now(), preferred_copy=reserved_copy)
    return hold


def skip_hold(hold, staff_user, reason, now=None):
    if not getattr(staff_user, "is_staff", False):
        raise PermissionError("forbidden")
    cleaned_reason = (reason or "").strip()
    if not cleaned_reason:
        raise ValueError("reason_required")
    if hold.status not in [Hold.Status.QUEUED, Hold.Status.READY]:
        raise ValueError("invalid_status")
    current = now or timezone.now()
    with transaction.atomic():
        hold = Hold.objects.select_for_update().select_related("reserved_copy").get(id=hold.id)
        if hold.status not in [Hold.Status.QUEUED, Hold.Status.READY]:
            raise ValueError("invalid_status")
        reserved_copy = hold.reserved_copy
        hold.status = Hold.Status.SKIPPED
        hold.staff_action_reason = cleaned_reason
        hold.staff_action_at = current
        hold.staff_action_by = staff_user
        hold.terminal_reason = cleaned_reason
        hold.pickup_deadline = None
        hold.reserved_copy = None
        hold.save(
            update_fields=[
                "status",
                "staff_action_reason",
                "staff_action_at",
                "staff_action_by",
                "terminal_reason",
                "pickup_deadline",
                "reserved_copy",
            ]
        )
        _audit_hold_action(hold, actor=staff_user, reason=cleaned_reason)
        progress_queue_for_book(hold.book, now=current, preferred_copy=reserved_copy)
    return hold


def mark_hold_uncollectable(hold, staff_user, reason, now=None):
    if not getattr(staff_user, "is_staff", False):
        raise PermissionError("forbidden")
    cleaned_reason = (reason or "").strip()
    if not cleaned_reason:
        raise ValueError("reason_required")
    if hold.status != Hold.Status.READY:
        raise ValueError("invalid_status")
    current = now or timezone.now()
    with transaction.atomic():
        hold = Hold.objects.select_for_update().select_related("reserved_copy").get(id=hold.id)
        if hold.status != Hold.Status.READY:
            raise ValueError("invalid_status")
        reserved_copy = hold.reserved_copy
        hold.status = Hold.Status.UNCOLLECTABLE
        hold.staff_action_reason = cleaned_reason
        hold.staff_action_at = current
        hold.staff_action_by = staff_user
        hold.terminal_reason = cleaned_reason
        hold.pickup_deadline = None
        hold.reserved_copy = None
        hold.save(
            update_fields=[
                "status",
                "staff_action_reason",
                "staff_action_at",
                "staff_action_by",
                "terminal_reason",
                "pickup_deadline",
                "reserved_copy",
            ]
        )
        _audit_hold_action(hold, actor=staff_user, reason=cleaned_reason)
        progress_queue_for_book(hold.book, now=current, preferred_copy=reserved_copy)
    return hold


def process_copy_returned(copy, now=None):
    with transaction.atomic():
        copy = BookCopy.objects.select_for_update().select_related("book").get(id=copy.id)
        return progress_queue_for_book(copy.book, now=now, preferred_copy=copy)


def progress_queue_for_book(book, now=None, preferred_copy=None):
    current = now or timezone.now()
    existing_ready = (
        Hold.objects.select_for_update()
        .filter(book=book, status=Hold.Status.READY)
        .order_by("created_at", "id")
        .first()
    )
    if existing_ready:
        return existing_ready

    next_hold = (
        Hold.objects.select_for_update()
        .filter(book=book, status=Hold.Status.QUEUED)
        .order_by("created_at", "id")
        .first()
    )
    if not next_hold:
        if preferred_copy:
            preferred_copy.status = BookCopy.Status.ON_SHELF
            preferred_copy.save(update_fields=["status"])
        return None

    assigned_copy = preferred_copy
    if assigned_copy is None:
        assigned_copy = (
            BookCopy.objects.select_for_update()
            .filter(book=book, status__in=[BookCopy.Status.ON_SHELF, BookCopy.Status.IN_TRANSIT])
            .order_by("id")
            .first()
        )
    if assigned_copy:
        assigned_copy.status = BookCopy.Status.IN_TRANSIT
        assigned_copy.save(update_fields=["status"])

    next_hold.status = Hold.Status.READY
    next_hold.pickup_deadline = _pickup_deadline(now=current)
    next_hold.reserved_copy = assigned_copy
    next_hold.save(update_fields=["status", "pickup_deadline", "reserved_copy"])
    _notify_ready(next_hold)
    return next_hold


def expire_overdue_holds(now=None):
    current = now or timezone.now()
    stats = {"expired": 0, "advanced": 0, "released": 0}
    overdue_ids = list(
        Hold.objects.filter(status=Hold.Status.READY, pickup_deadline__lt=current).values_list(
            "id", flat=True
        )
    )
    for hold_id in overdue_ids:
        with transaction.atomic():
            hold = (
                Hold.objects.select_for_update()
                .select_related("book", "user", "reserved_copy")
                .filter(id=hold_id)
                .first()
            )
            if not hold or hold.status != Hold.Status.READY:
                continue

            if Loan.objects.filter(
                user=hold.user, copy__book=hold.book, returned_at__isnull=True
            ).exists():
                hold.status = Hold.Status.FULFILLED
                hold.pickup_deadline = None
                hold.reserved_copy = None
                hold.save(update_fields=["status", "pickup_deadline", "reserved_copy"])
                continue

            reserved_copy = hold.reserved_copy
            hold.status = Hold.Status.EXPIRED
            hold.expired_at = current
            hold.pickup_deadline = None
            hold.terminal_reason = "Pickup deadline passed"
            hold.reserved_copy = None
            hold.save(
                update_fields=[
                    "status",
                    "expired_at",
                    "pickup_deadline",
                    "terminal_reason",
                    "reserved_copy",
                ]
            )
            _audit_hold_action(hold, actor=None, reason="Pickup deadline passed")
            _notify_expired(hold)
            stats["expired"] += 1

            next_hold = progress_queue_for_book(hold.book, now=current, preferred_copy=reserved_copy)
            if next_hold:
                stats["advanced"] += 1
            elif reserved_copy:
                stats["released"] += 1
    return stats


def _notify_ready(hold):
    payload = {
        "hold_id": hold.id,
        "book_id": hold.book_id,
        "book_title": hold.book.title,
        "pickup_deadline": hold.pickup_deadline.isoformat() if hold.pickup_deadline else None,
    }
    try:
        notification = HoldNotification.objects.create(
            hold=hold,
            user=hold.user,
            event_type=HoldNotification.Event.READY,
            payload=payload,
        )
    except IntegrityError:
        return None
    _deliver_notification(notification)
    return payload


def _notify_expired(hold):
    payload = {
        "hold_id": hold.id,
        "book_id": hold.book_id,
        "book_title": hold.book.title,
        "detail": "Hold expired. Next patron will be notified if applicable.",
    }
    try:
        notification = HoldNotification.objects.create(
            hold=hold,
            user=hold.user,
            event_type=HoldNotification.Event.EXPIRED,
            payload=payload,
        )
    except IntegrityError:
        return None
    _deliver_notification(notification)
    return payload


def _deliver_notification(notification):
    """Best-effort email delivery with stored delivery status for operational visibility."""
    user_email = (notification.user.email or "").strip()
    if not user_email:
        notification.delivery_status = "SKIPPED"
        notification.delivery_error = "User has no email address."
        notification.delivered_at = timezone.now()
        notification.save(update_fields=["delivery_status", "delivery_error", "delivered_at"])
        return False

    subject = (
        "LEXI: Hold ready for pickup"
        if notification.event_type == HoldNotification.Event.READY
        else "LEXI: Hold expired"
    )
    message = (
        f"Book: {notification.payload.get('book_title', '')}\n"
        f"Event: {notification.event_type}\n"
        f"Details: {notification.payload}"
    )
    try:
        send_mail(
            subject=subject,
            message=message,
            from_email=getattr(settings, "DEFAULT_FROM_EMAIL", "noreply@lexi.local"),
            recipient_list=[user_email],
            fail_silently=False,
        )
    except Exception as exc:
        notification.delivery_status = "FAILED"
        notification.delivery_error = str(exc)[:500]
        notification.save(update_fields=["delivery_status", "delivery_error"])
        return False

    notification.delivery_status = "SENT"
    notification.delivery_error = ""
    notification.delivered_at = timezone.now()
    notification.save(update_fields=["delivery_status", "delivery_error", "delivered_at"])
    return True


def dispatch_pending_notifications(limit=200):
    qs = HoldNotification.objects.filter(delivered_at__isnull=True).order_by("created_at", "id")[:limit]
    attempted = 0
    sent = 0
    failed = 0
    for notification in qs:
        attempted += 1
        if _deliver_notification(notification):
            sent += 1
        else:
            failed += 1
    return {"attempted": attempted, "sent": sent, "failed": failed}


def _audit_hold_action(hold, actor=None, reason=""):
    AuditLog.objects.create(
        actor=actor,
        action=AuditLog.Action.UPDATE,
        target_model="Hold",
        target_pk=str(hold.id),
        before=None,
        after={
            "status": hold.status,
            "pickup_deadline": hold.pickup_deadline.isoformat() if hold.pickup_deadline else None,
            "reserved_copy_id": hold.reserved_copy_id,
        },
        reason=reason or "",
    )
