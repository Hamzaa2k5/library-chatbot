from datetime import timedelta

from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from catalog.models import BookCopy
from .models import Loan
from .serializers import LoanSerializer


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def borrow_view(request):
    """
    POST /api/loans/borrow
    Body: {"copy_id": <int>}
    Creates a loan, sets due date (now + 14 days), marks copy as BORROWED.
    """
    copy_id = request.data.get("copy_id")
    if not copy_id:
        return Response({"detail": "copy_id is required"}, status=status.HTTP_400_BAD_REQUEST)

    try:
        copy = BookCopy.objects.get(id=copy_id)
    except BookCopy.DoesNotExist:
        return Response({"detail": "copy not found"}, status=status.HTTP_404_NOT_FOUND)

    due_date = timezone.now() + timedelta(days=14)
    loan = Loan.objects.create(user=request.user, copy=copy, due_date=due_date)

    copy.status = BookCopy.Status.BORROWED
    copy.save(update_fields=["status"])

    serializer = LoanSerializer(loan)
    return Response(serializer.data, status=status.HTTP_201_CREATED)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def my_loans_view(request):
    """
    GET /api/loans/me
    Returns current user's loans.
    """
    loans = Loan.objects.filter(user=request.user).order_by("-borrowed_at")
    serializer = LoanSerializer(loans, many=True)
    return Response(serializer.data, status=status.HTTP_200_OK)
