from django.contrib.auth import get_user_model
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAdminUser, IsAuthenticated
from rest_framework.response import Response

from .models import BorrowingBlock, Loan
from .serializers import (
    BorrowingBlockSerializer,
    LoanSerializer,
    RenewLoanSerializer,
    ReturnLoanSerializer,
)
from .services import (
    apply_borrowing_block,
    clear_borrowing_block,
    issue_loan,
    renew_loan,
    return_loan,
)

User = get_user_model()


def _policy_error(exc):
    code = str(exc)
    details = {
        "copy_not_found": (status.HTTP_404_NOT_FOUND, "copy not found"),
        "copy_not_available": (status.HTTP_400_BAD_REQUEST, "Copy not available"),
        "loan_not_found": (status.HTTP_404_NOT_FOUND, "Loan not found"),
        "loan_already_returned": (status.HTTP_400_BAD_REQUEST, "Loan already returned"),
        "loan_overdue": (status.HTTP_400_BAD_REQUEST, "Cannot renew overdue loan"),
        "max_renewals_reached": (status.HTTP_400_BAD_REQUEST, "Max renewals reached"),
        "overdue_block": (status.HTTP_403_FORBIDDEN, "User has overdue loans"),
        "borrowing_block": (status.HTTP_403_FORBIDDEN, "Borrowing blocked by admin"),
        "fines_block": (status.HTTP_403_FORBIDDEN, "Borrowing blocked due to outstanding fines."),
        "hold_queue_block": (status.HTTP_400_BAD_REQUEST, "Renewal denied: active hold queue exists for this title."),
        "reason_required": (status.HTTP_400_BAD_REQUEST, "Reason is required"),
        "block_exists": (status.HTTP_400_BAD_REQUEST, "Active borrowing block already exists"),
        "block_not_found": (status.HTTP_404_NOT_FOUND, "No active borrowing block found"),
    }
    status_code, detail = details.get(code, (status.HTTP_400_BAD_REQUEST, "Invalid request"))
    return Response({"detail": detail, "error": code}, status=status_code)


def _target_user_or_request_user(request):
    user_id = request.data.get("user_id")
    if not user_id:
        return request.user
    try:
        return User.objects.get(id=user_id)
    except User.DoesNotExist:
        return None


def _target_user_for_renew(request):
    user_id = request.data.get("user_id")
    if not user_id:
        return request.user
    if not request.user.is_staff:
        return "forbidden"
    try:
        return User.objects.get(id=user_id)
    except User.DoesNotExist:
        return None


@extend_schema(request=OpenApiTypes.OBJECT, responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT})
@api_view(["POST"])
@permission_classes([IsAdminUser])
def borrow_view(request):
    copy_id = request.data.get("copy_id")
    if not copy_id:
        return Response({"detail": "copy_id is required"}, status=status.HTTP_400_BAD_REQUEST)

    patron = _target_user_or_request_user(request)
    if not patron:
        return Response({"detail": "user not found", "error": "user_not_found"}, status=status.HTTP_404_NOT_FOUND)

    try:
        loan = issue_loan(copy_id=copy_id, patron=patron, actor=request.user)
    except ValueError as exc:
        return _policy_error(exc)

    serializer = LoanSerializer(loan)
    return Response(serializer.data, status=status.HTTP_201_CREATED)


@extend_schema(request=OpenApiTypes.OBJECT, responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT})
@api_view(["POST"])
@permission_classes([IsAdminUser])
def return_loan_view(request, loan_id):
    try:
        loan, changed = return_loan(loan_id=loan_id, actor=request.user)
    except ValueError as exc:
        return _policy_error(exc)

    serializer = ReturnLoanSerializer(loan)
    payload = serializer.data
    payload["idempotent"] = not changed
    return Response(payload, status=status.HTTP_200_OK)


@extend_schema(request=OpenApiTypes.OBJECT, responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT})
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def renew_loan_view(request, loan_id):
    patron = _target_user_for_renew(request)
    if patron == "forbidden":
        return Response(
            {"detail": "Only staff can renew on behalf of another user", "error": "forbidden"},
            status=status.HTTP_403_FORBIDDEN,
        )
    if patron is None:
        return Response(
            {"detail": "user not found", "error": "user_not_found"},
            status=status.HTTP_404_NOT_FOUND,
        )
    try:
        loan = renew_loan(loan_id=loan_id, patron=patron, actor=request.user)
    except ValueError as exc:
        return _policy_error(exc)

    serializer = RenewLoanSerializer(loan)
    return Response(serializer.data, status=status.HTTP_200_OK)


@extend_schema(responses={200: OpenApiTypes.OBJECT})
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def my_loans_view(request):
    loans = Loan.objects.filter(user=request.user).order_by("-borrowed_at")
    serializer = LoanSerializer(loans, many=True)
    return Response(serializer.data, status=status.HTTP_200_OK)


@extend_schema(responses={200: OpenApiTypes.OBJECT})
@api_view(["GET"])
@permission_classes([IsAdminUser])
def active_blocks_view(request):
    blocks = BorrowingBlock.objects.filter(cleared_at__isnull=True).order_by("-created_at")
    serializer = BorrowingBlockSerializer(blocks, many=True)
    return Response(serializer.data, status=status.HTTP_200_OK)


@extend_schema(request=OpenApiTypes.OBJECT, responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT})
@api_view(["POST"])
@permission_classes([IsAdminUser])
def apply_block_view(request):
    if not request.user.is_superuser:
        return Response({"detail": "Admin only", "error": "admin_only"}, status=status.HTTP_403_FORBIDDEN)

    user_id = request.data.get("user_id")
    reason = request.data.get("reason")
    if not user_id:
        return Response({"detail": "user_id is required", "error": "user_id_required"}, status=status.HTTP_400_BAD_REQUEST)

    try:
        patron = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return Response({"detail": "user not found", "error": "user_not_found"}, status=status.HTTP_404_NOT_FOUND)

    try:
        block = apply_borrowing_block(patron=patron, actor=request.user, reason=reason)
    except ValueError as exc:
        return _policy_error(exc)

    serializer = BorrowingBlockSerializer(block)
    return Response(serializer.data, status=status.HTTP_201_CREATED)


@extend_schema(request=OpenApiTypes.OBJECT, responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT})
@api_view(["POST"])
@permission_classes([IsAdminUser])
def clear_block_view(request):
    if not request.user.is_superuser:
        return Response({"detail": "Admin only", "error": "admin_only"}, status=status.HTTP_403_FORBIDDEN)

    user_id = request.data.get("user_id")
    reason = request.data.get("reason")
    if not user_id:
        return Response({"detail": "user_id is required", "error": "user_id_required"}, status=status.HTTP_400_BAD_REQUEST)

    try:
        patron = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return Response({"detail": "user not found", "error": "user_not_found"}, status=status.HTTP_404_NOT_FOUND)

    try:
        block = clear_borrowing_block(patron=patron, actor=request.user, reason=reason)
    except ValueError as exc:
        return _policy_error(exc)

    serializer = BorrowingBlockSerializer(block)
    return Response(serializer.data, status=status.HTTP_200_OK)
