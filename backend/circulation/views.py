from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db.models import Q, Sum
from django.utils import timezone

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, IsAdminUser
from rest_framework.response import Response

from catalog.models import BookCopy, AuditLog, LoanRule
from fines.models import Fine
from fines.utils import calculate_fine_amount
from config import settings
from accounts.models import BorrowBlock

from .models import Loan
from .serializers import LoanSerializer, ReturnLoanSerializer, RenewLoanSerializer

User = get_user_model()

# Helper to check overdue
def user_has_overdue_loans(user):
    return Loan.objects.filter(
        user=user,
        returned_at__isnull=True,
        due_date__lt=timezone.now()
    ).exists()


def user_has_active_borrow_block(user):
    now = timezone.now()
    return BorrowBlock.objects.filter(
        user=user,
        cleared_at__isnull=True,
    ).filter(Q(ends_at__isnull=True) | Q(ends_at__gt=now)).exists()


# Return endpoint (staff only)
@api_view(["POST"])
@permission_classes([IsAdminUser])
def return_loan_view(request, loan_id):
    try:
        loan = Loan.objects.get(id=loan_id)
    except Loan.DoesNotExist:
        return Response({"detail": "Loan not found"}, status=status.HTTP_404_NOT_FOUND)

    if loan.returned_at:
        return Response({"detail": "Loan already returned"}, status=status.HTTP_400_BAD_REQUEST)

    copy = loan.copy
    before_status = copy.status

    # Put copy back on shelf
    copy.status = BookCopy.Status.ON_SHELF
    copy.save(update_fields=["status"])

    # Mark returned
    loan.returned_at = timezone.now()
    loan.save(update_fields=["returned_at"])

    # Create fine if overdue and no fine exists yet for this loan
    if loan.due_date and loan.returned_at and loan.returned_at > loan.due_date:
        if not Fine.objects.filter(loan=loan).exists():
            amount = calculate_fine_amount(
                due_date=loan.due_date,
                end_dt=loan.returned_at,
                rate_per_day=settings.FINE_RATE_PER_DAY,
                grace_days=settings.FINE_GRACE_DAYS
            )
            if amount > 0:
                fine = Fine.objects.create(
                    user=loan.user,
                    loan=loan,
                    amount=amount,
                    reason="Overdue return"
                )
                AuditLog.objects.create(
                    actor=request.user,
                    action=AuditLog.Action.CREATE,
                    target_model="Fine",
                    target_pk=str(fine.id),
                    before=None,
                    after={"amount": str(fine.amount), "loan_id": loan.id, "user": loan.user.username},
                    reason="Fine created for overdue return"
                )

    # Audit log for return
    AuditLog.objects.create(
        actor=request.user,
        action=AuditLog.Action.UPDATE,
        target_model="Loan",
        target_pk=str(loan.id),
        before={"returned_at": None, "copy_status": before_status},
        after={"returned_at": loan.returned_at.isoformat(), "copy_status": copy.status},
        reason="Loan returned"
    )

    serializer = ReturnLoanSerializer(loan)
    return Response(serializer.data, status=status.HTTP_200_OK)


# Renew endpoint
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def renew_loan_view(request, loan_id):
    try:
        loan = Loan.objects.get(id=loan_id, user=request.user)
    except Loan.DoesNotExist:
        return Response({"detail": "Loan not found"}, status=status.HTTP_404_NOT_FOUND)

    if loan.returned_at:
        return Response({"detail": "Loan already returned"}, status=status.HTTP_400_BAD_REQUEST)

    if loan.due_date < timezone.now():
        return Response({"detail": "Cannot renew overdue loan"}, status=status.HTTP_400_BAD_REQUEST)

    rule = loan.copy.book.loan_rule or LoanRule.objects.first()
    max_renewals = rule.max_renewals if rule else 2
    loan_period = rule.loan_period_days if rule else 14

    if loan.renewal_count >= max_renewals:
        return Response({"detail": "Max renewals reached"}, status=status.HTTP_400_BAD_REQUEST)

    if user_has_overdue_loans(request.user):
        return Response({"detail": "User has overdue loans"}, status=status.HTTP_403_FORBIDDEN)

    before_due = loan.due_date
    loan.due_date += timedelta(days=loan_period)
    loan.renewal_count += 1
    loan.save(update_fields=["due_date", "renewal_count"])

    AuditLog.objects.create(
        actor=request.user,
        action=AuditLog.Action.UPDATE,
        target_model="Loan",
        target_pk=str(loan.id),
        before={"due_date": before_due.isoformat(), "renewal_count": loan.renewal_count - 1},
        after={"due_date": loan.due_date.isoformat(), "renewal_count": loan.renewal_count},
        reason="Loan renewed"
    )

    serializer = RenewLoanSerializer(loan)
    return Response(serializer.data, status=status.HTTP_200_OK)


# My loans endpoint
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def my_loans_view(request):
    loans = Loan.objects.filter(user=request.user).order_by("-borrowed_at")
    serializer = LoanSerializer(loans, many=True)
    return Response(serializer.data, status=status.HTTP_200_OK)


# Borrow endpoint (staff only)
@api_view(["POST"])
@permission_classes([IsAdminUser])
def borrow_view(request):
    """
    POST /api/loans/borrow
    Body: {"copy_id": <int>}
    Creates a loan, sets due date (now + loan_period), marks copy as LOANED.
    """
    copy_id = request.data.get("copy_id")
    if not copy_id:
        return Response({"detail": "copy_id is required"}, status=status.HTTP_400_BAD_REQUEST)

    borrower = request.user
    requested_user_id = request.data.get("user_id")
    if requested_user_id:
        try:
            borrower = User.objects.get(id=requested_user_id)
        except User.DoesNotExist:
            return Response({"detail": "user not found"}, status=status.HTTP_404_NOT_FOUND)

    try:
        copy = BookCopy.objects.get(id=copy_id)
    except BookCopy.DoesNotExist:
        return Response({"detail": "copy not found"}, status=status.HTTP_404_NOT_FOUND)

    if copy.status != BookCopy.Status.ON_SHELF:
        return Response({"detail": "Copy not available"}, status=status.HTTP_400_BAD_REQUEST)

    if user_has_overdue_loans(borrower):
        return Response({"detail": "User has overdue loans"}, status=status.HTTP_403_FORBIDDEN)

    if user_has_active_borrow_block(borrower):
        return Response(
            {"detail": "Borrowing blocked by admin policy."},
            status=status.HTTP_403_FORBIDDEN
        )

    # Borrow block if unpaid fines exceed threshold
    unpaid_total = Fine.objects.filter(
        user=borrower,
        paid=False,
        waived=False
    ).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")

    if unpaid_total > settings.FINE_BLOCK_THRESHOLD:
        return Response(
            {"detail": "Borrowing blocked due to outstanding fines."},
            status=status.HTTP_403_FORBIDDEN
        )

    rule = copy.book.loan_rule or LoanRule.objects.first()
    loan_period = rule.loan_period_days if rule else 14
    due_date = timezone.now() + timedelta(days=loan_period)

    loan = Loan.objects.create(user=borrower, copy=copy, due_date=due_date)

    copy.status = BookCopy.Status.LOANED
    copy.save(update_fields=["status"])

    AuditLog.objects.create(
        actor=request.user,
        action=AuditLog.Action.CREATE,
        target_model="Loan",
        target_pk=str(loan.id),
        before=None,
        after={"user_id": borrower.id, "due_date": loan.due_date.isoformat(), "copy_status": copy.status},
        reason="Loan issued"
    )

    serializer = LoanSerializer(loan)
    return Response(serializer.data, status=status.HTTP_201_CREATED)
