from datetime import timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Q, Sum
from django.utils import timezone

from catalog.models import AuditLog, BookCopy, LoanRule
from config import settings
from fines.models import Fine
from fines.utils import calculate_fine_amount
from holds.models import Hold

from .models import BorrowingBlock, Loan


# Policy Matrix:
# - ISSUE: copy must be ON_SHELF; patron has no overdue loans; patron has no active block;
#   patron has unpaid fines below threshold. Due date uses loan rule period.
# - RENEW: loan must belong to patron and be active; not overdue; under max renewals;
#   patron has no overdue loans/active block; no active hold queue by another user for same title.
# - RETURN: loan must exist and is idempotent if already returned; transition is atomic;
#   copy status updated; overdue fine created once; holds queue progressed once.


def user_has_overdue_loans(user):
    return Loan.objects.filter(
        user=user, returned_at__isnull=True, due_date__lt=timezone.now()
    ).exists()


def user_has_active_borrowing_block(user):
    if BorrowingBlock.objects.filter(user=user, cleared_at__isnull=True).exists():
        return True

    # Backward-compatible check for admin blocks stored in accounts app.
    try:
        from accounts.models import BorrowBlock
    except Exception:
        return False

    now = timezone.now()
    return BorrowBlock.objects.filter(
        user=user,
        cleared_at__isnull=True,
    ).filter(Q(ends_at__isnull=True) | Q(ends_at__gt=now)).exists()


def active_hold_by_other_user(book, user):
    return Hold.objects.filter(
        book=book, status__in=[Hold.Status.QUEUED, Hold.Status.READY]
    ).exclude(user=user).exists()


def _loan_policy(book):
    rule = book.loan_rule or LoanRule.objects.first()
    loan_period = rule.loan_period_days if rule else 14
    max_renewals = rule.max_renewals if rule else 2
    return loan_period, max_renewals


def _unpaid_fines_total(user):
    return Fine.objects.filter(user=user, paid=False, waived=False).aggregate(
        total=Sum("amount")
    )["total"] or Decimal("0.00")


@transaction.atomic
def issue_loan(*, copy_id, patron, actor):
    copy = (
        BookCopy.objects.select_for_update(of=("self",))
        .select_related("book", "book__loan_rule")
        .filter(id=copy_id)
        .first()
    )
    if not copy:
        raise ValueError("copy_not_found")
    if copy.status != BookCopy.Status.ON_SHELF:
        raise ValueError("copy_not_available")
    if user_has_overdue_loans(patron):
        raise ValueError("overdue_block")
    if user_has_active_borrowing_block(patron):
        raise ValueError("borrowing_block")
    if _unpaid_fines_total(patron) > settings.FINE_BLOCK_THRESHOLD:
        raise ValueError("fines_block")

    loan_period, _ = _loan_policy(copy.book)
    due_date = timezone.now() + timedelta(days=loan_period)
    loan = Loan.objects.create(user=patron, copy=copy, due_date=due_date)
    copy.status = BookCopy.Status.LOANED
    copy.save(update_fields=["status"])

    AuditLog.objects.create(
        actor=actor,
        action=AuditLog.Action.CREATE,
        target_model="Loan",
        target_pk=str(loan.id),
        before=None,
        after={"due_date": due_date.isoformat(), "copy_status": copy.status},
        reason="Loan issued",
    )
    return loan


@transaction.atomic
def renew_loan(*, loan_id, patron, actor=None):
    loan = (
        Loan.objects.select_for_update(of=("self",))
        .select_related("copy", "copy__book", "copy__book__loan_rule")
        .filter(id=loan_id)
        .first()
    )
    if not loan or loan.user_id != patron.id:
        raise ValueError("loan_not_found")
    if loan.returned_at:
        raise ValueError("loan_already_returned")
    if loan.due_date < timezone.now():
        raise ValueError("loan_overdue")
    if user_has_overdue_loans(patron):
        raise ValueError("overdue_block")
    if user_has_active_borrowing_block(patron):
        raise ValueError("borrowing_block")

    if active_hold_by_other_user(loan.copy.book, patron):
        raise ValueError("hold_queue_block")

    loan_period, max_renewals = _loan_policy(loan.copy.book)
    if loan.renewal_count >= max_renewals:
        raise ValueError("max_renewals_reached")

    before_due = loan.due_date
    before_count = loan.renewal_count
    loan.due_date += timedelta(days=loan_period)
    loan.renewal_count += 1
    loan.save(update_fields=["due_date", "renewal_count"])
    AuditLog.objects.create(
        actor=actor or patron,
        action=AuditLog.Action.UPDATE,
        target_model="Loan",
        target_pk=str(loan.id),
        before={"due_date": before_due.isoformat(), "renewal_count": before_count},
        after={"due_date": loan.due_date.isoformat(), "renewal_count": loan.renewal_count},
        reason="Loan renewed",
    )
    return loan


@transaction.atomic
def return_loan(*, loan_id, actor):
    loan = Loan.objects.select_for_update().select_related("copy", "copy__book", "user").filter(id=loan_id).first()
    if not loan:
        raise ValueError("loan_not_found")
    if loan.returned_at:
        return loan, False

    copy = BookCopy.objects.select_for_update().get(id=loan.copy_id)
    before_status = copy.status
    loan.returned_at = timezone.now()
    loan.save(update_fields=["returned_at"])
    copy.status = BookCopy.Status.ON_SHELF
    copy.save(update_fields=["status"])

    if loan.due_date and loan.returned_at > loan.due_date:
        if not Fine.objects.filter(loan=loan).exists():
            amount = calculate_fine_amount(
                due_date=loan.due_date,
                end_dt=loan.returned_at,
                rate_per_day=settings.FINE_RATE_PER_DAY,
                grace_days=settings.FINE_GRACE_DAYS,
            )
            if amount > 0:
                fine = Fine.objects.create(
                    user=loan.user, loan=loan, amount=amount, reason="Overdue return"
                )
                AuditLog.objects.create(
                    actor=actor,
                    action=AuditLog.Action.CREATE,
                    target_model="Fine",
                    target_pk=str(fine.id),
                    before=None,
                    after={"amount": str(fine.amount), "loan_id": loan.id},
                    reason="Fine created for overdue return",
                )

    AuditLog.objects.create(
        actor=actor,
        action=AuditLog.Action.UPDATE,
        target_model="Loan",
        target_pk=str(loan.id),
        before={"returned_at": None, "copy_status": before_status},
        after={"returned_at": loan.returned_at.isoformat(), "copy_status": copy.status},
        reason="Loan returned",
    )

    from holds.services import process_copy_returned

    process_copy_returned(copy, now=loan.returned_at)
    return loan, True


@transaction.atomic
def apply_borrowing_block(*, patron, actor, reason):
    cleaned_reason = (reason or "").strip()
    if not cleaned_reason:
        raise ValueError("reason_required")
    existing = BorrowingBlock.objects.select_for_update().filter(
        user=patron, cleared_at__isnull=True
    ).first()
    if existing:
        raise ValueError("block_exists")
    try:
        block = BorrowingBlock.objects.create(
            user=patron, reason=cleaned_reason, created_by=actor
        )
    except IntegrityError:
        raise ValueError("block_exists")
    AuditLog.objects.create(
        actor=actor,
        action=AuditLog.Action.CREATE,
        target_model="BorrowingBlock",
        target_pk=str(block.id),
        before=None,
        after={"user_id": patron.id, "reason": cleaned_reason},
        reason="Borrowing block applied",
    )
    return block


@transaction.atomic
def clear_borrowing_block(*, patron, actor, reason):
    cleaned_reason = (reason or "").strip()
    if not cleaned_reason:
        raise ValueError("reason_required")
    block = BorrowingBlock.objects.select_for_update().filter(
        user=patron, cleared_at__isnull=True
    ).first()
    if not block:
        raise ValueError("block_not_found")
    block.cleared_at = timezone.now()
    block.cleared_by = actor
    block.clear_reason = cleaned_reason
    block.save(update_fields=["cleared_at", "cleared_by", "clear_reason"])
    AuditLog.objects.create(
        actor=actor,
        action=AuditLog.Action.UPDATE,
        target_model="BorrowingBlock",
        target_pk=str(block.id),
        before={"cleared_at": None},
        after={"cleared_at": block.cleared_at.isoformat(), "clear_reason": cleaned_reason},
        reason="Borrowing block cleared",
    )
    return block
