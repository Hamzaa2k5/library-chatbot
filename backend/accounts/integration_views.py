from decimal import Decimal, InvalidOperation

from django.contrib.auth.models import User
from django.db.models import Count, Q, Sum
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAdminUser, IsAuthenticated
from rest_framework.response import Response

from catalog.audit import audit_create, audit_delete, audit_link_copy, audit_update
from catalog.models import AuditLog, Book, BookCopy
from fines.models import Fine

from .models import BorrowBlock, Profile, StudentAdminNote


def _active_borrow_block(user):
    now = timezone.now()
    return (
        BorrowBlock.objects.filter(user=user, cleared_at__isnull=True)
        .filter(Q(ends_at__isnull=True) | Q(ends_at__gt=now))
        .order_by("-created_at")
        .first()
    )


def _student_status(user):
    return "SUSPENDED" if _active_borrow_block(user) else "ACTIVE"


def _student_payload(user):
    full_name = f"{user.first_name} {user.last_name}".strip() or user.username
    profile = getattr(user, "profile", None)
    unpaid_total = Fine.objects.filter(user=user, paid=False, waived=False).aggregate(total=Sum("amount"))["total"]
    unpaid_total = unpaid_total or Decimal("0.00")
    return {
        "id": user.id,
        "studentNumber": user.username,
        "fullName": full_name,
        "email": user.email or "",
        "phone": "",
        "course": "",
        "status": _student_status(user),
        "role": profile.role if profile else "UNKNOWN",
        "unpaidFines": str(unpaid_total.quantize(Decimal("0.01"))),
    }


def _resolve_student(student_number):
    token = (student_number or "").strip()
    if not token:
        return None

    user = User.objects.filter(username__iexact=token).select_related("profile").first()
    if user:
        return user

    if token.isdigit():
        user = User.objects.filter(id=int(token)).select_related("profile").first()
        if user:
            return user

    if token.upper().startswith("S") and token[1:].isdigit():
        user = User.objects.filter(username__iexact=token[1:]).select_related("profile").first()
        if user:
            return user

    return User.objects.filter(email__iexact=token).select_related("profile").first()


def _normalized_dashboard_status(status_value):
    value = (status_value or "").strip().upper()
    if value in {"ISSUED", "LOANED"}:
        return "ISSUED"
    return "AVAILABLE"


def _book_status_for_dashboard(book):
    counts = book.copies.values("status").annotate(total=Count("id"))
    on_shelf = 0
    loaned = 0
    for row in counts:
        if row["status"] == BookCopy.Status.ON_SHELF:
            on_shelf = row["total"] or 0
        if row["status"] == BookCopy.Status.LOANED:
            loaned = row["total"] or 0
    if on_shelf > 0:
        return "Available"
    if loaned > 0:
        return "Issued"
    return "Available"


def _book_payload(book):
    return {
        "id": book.id,
        "title": book.title,
        "author": book.author,
        "status": _book_status_for_dashboard(book),
    }


def _parse_book_ref(book_ref):
    token = (book_ref or "").strip()
    if not token:
        return None

    if token.startswith("#"):
        token = token[1:]
    if token.upper().startswith("B"):
        token = token[1:]

    if not token.isdigit():
        return None
    return int(token)


def _ensure_copy_for_status(book, dashboard_status, actor=None):
    copy = book.copies.order_by("id").first()
    if not copy:
        barcode = f"AUTO-{book.id}-{int(timezone.now().timestamp())}"
        copy = BookCopy.objects.create(
            book=book,
            barcode=barcode,
            status=BookCopy.Status.ON_SHELF,
        )
        audit_link_copy(
            copy,
            actor=actor,
            reason="Created for /api/books compatibility",
        )

    expected = BookCopy.Status.LOANED if dashboard_status == "ISSUED" else BookCopy.Status.ON_SHELF
    if copy.status != expected:
        before = {"status": copy.status}
        copy.status = expected
        copy.save(update_fields=["status"])
        AuditLog.objects.create(
            actor=actor,
            action=AuditLog.Action.UPDATE,
            target_model="BookCopy",
            target_pk=str(copy.id),
            before=before,
            after={"status": copy.status},
            reason="Updated via /api/books compatibility endpoint",
        )


def _parse_amount(raw_amount):
    try:
        amount = Decimal(str(raw_amount))
    except (InvalidOperation, TypeError, ValueError):
        return None
    if amount <= 0:
        return None
    return amount.quantize(Decimal("0.01"))


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated, IsAdminUser])
def books_collection_view(request):
    if request.method == "GET":
        books = Book.objects.prefetch_related("copies").all().order_by("title", "id")
        q = (request.query_params.get("q") or "").strip().lower()
        status_filter = _normalized_dashboard_status(request.query_params.get("status"))
        if q:
            books = books.filter(
                Q(title__icontains=q) | Q(author__icontains=q) | Q(isbn__icontains=q)
            )

        results = []
        for book in books:
            payload = _book_payload(book)
            if request.query_params.get("status"):
                if status_filter == "ISSUED" and payload["status"] != "Issued":
                    continue
                if status_filter == "AVAILABLE" and payload["status"] != "Available":
                    continue
            results.append(payload)
        return Response(results, status=status.HTTP_200_OK)

    title = (request.data.get("title") or "").strip()
    author = (request.data.get("author") or "").strip()
    if not title or not author:
        return Response(
            {"detail": "title and author are required"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    book = Book.objects.create(title=title, author=author, isbn=request.data.get("isbn") or None)
    audit_create(book, actor=request.user, reason="Created via /api/books compatibility endpoint")

    requested_status = _normalized_dashboard_status(request.data.get("status"))
    _ensure_copy_for_status(book, requested_status, actor=request.user)

    book = Book.objects.prefetch_related("copies").get(id=book.id)
    return Response(_book_payload(book), status=status.HTTP_201_CREATED)


@api_view(["GET", "PATCH", "PUT", "DELETE"])
@permission_classes([IsAuthenticated, IsAdminUser])
def book_detail_view(request, book_ref):
    book_id = _parse_book_ref(book_ref)
    if book_id is None:
        return Response({"detail": "Book not found"}, status=status.HTTP_404_NOT_FOUND)

    book = Book.objects.prefetch_related("copies").filter(id=book_id).first()
    if not book:
        return Response({"detail": "Book not found"}, status=status.HTTP_404_NOT_FOUND)

    if request.method == "GET":
        return Response(_book_payload(book), status=status.HTTP_200_OK)

    if request.method == "DELETE":
        before = {"title": book.title, "author": book.author, "isbn": book.isbn}
        audit_delete(book, actor=request.user, before=before, reason="Deleted via /api/books compatibility endpoint")
        book.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    title = request.data.get("title")
    author = request.data.get("author")
    isbn = request.data.get("isbn")
    requested_status = request.data.get("status")

    if request.method == "PUT":
        if (title is None) or (author is None):
            return Response(
                {"detail": "title and author are required for PUT"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    before = {"title": book.title, "author": book.author, "isbn": book.isbn}

    if title is not None:
        cleaned_title = str(title).strip()
        if not cleaned_title:
            return Response({"detail": "title cannot be blank"}, status=status.HTTP_400_BAD_REQUEST)
        book.title = cleaned_title
    if author is not None:
        cleaned_author = str(author).strip()
        if not cleaned_author:
            return Response({"detail": "author cannot be blank"}, status=status.HTTP_400_BAD_REQUEST)
        book.author = cleaned_author
    if isbn is not None:
        book.isbn = str(isbn).strip() or None
    book.save(update_fields=["title", "author", "isbn", "updated_at"])
    audit_update(book, actor=request.user, before=before, reason="Updated via /api/books compatibility endpoint")

    if requested_status is not None:
        _ensure_copy_for_status(
            book,
            _normalized_dashboard_status(requested_status),
            actor=request.user,
        )

    book = Book.objects.prefetch_related("copies").get(id=book.id)
    return Response(_book_payload(book), status=status.HTTP_200_OK)


@api_view(["GET", "PATCH"])
@permission_classes([IsAuthenticated, IsAdminUser])
def student_detail_view(request, student_number):
    student = _resolve_student(student_number)
    if not student:
        return Response({"detail": "Student not found"}, status=status.HTTP_404_NOT_FOUND)

    if request.method == "GET":
        return Response(_student_payload(student), status=status.HTTP_200_OK)

    requested_status = (request.data.get("status") or "").strip().upper()
    if requested_status not in {"ACTIVE", "SUSPENDED"}:
        return Response(
            {"detail": "status must be ACTIVE or SUSPENDED"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    before_status = _student_status(student)
    active_block = _active_borrow_block(student)
    if requested_status == "SUSPENDED":
        if not active_block:
            reason = (request.data.get("reason") or "Suspended via admin dashboard").strip()
            block = BorrowBlock.objects.create(
                user=student, reason=reason, set_by=request.user
            )
            AuditLog.objects.create(
                actor=request.user,
                action=AuditLog.Action.CREATE,
                target_model="BorrowBlock",
                target_pk=str(block.id),
                before=None,
                after={"user_id": student.id, "reason": block.reason},
                reason="Student suspended via /api/students endpoint",
            )
    else:
        if active_block:
            clear_reason = (request.data.get("reason") or "Reactivated via admin dashboard").strip()
            active_block.cleared_at = timezone.now()
            active_block.cleared_by = request.user
            active_block.cleared_reason = clear_reason
            active_block.save(update_fields=["cleared_at", "cleared_by", "cleared_reason"])
            AuditLog.objects.create(
                actor=request.user,
                action=AuditLog.Action.UPDATE,
                target_model="BorrowBlock",
                target_pk=str(active_block.id),
                before={"cleared_at": None, "cleared_reason": ""},
                after={
                    "cleared_at": active_block.cleared_at.isoformat(),
                    "cleared_reason": active_block.cleared_reason,
                },
                reason="Student reactivated via /api/students endpoint",
            )

    after_status = _student_status(student)
    if before_status != after_status:
        AuditLog.objects.create(
            actor=request.user,
            action=AuditLog.Action.UPDATE,
            target_model="StudentStatus",
            target_pk=str(student.id),
            before={"status": before_status},
            after={"status": after_status},
            reason="Student status changed via /api/students endpoint",
        )

    return Response(_student_payload(student), status=status.HTTP_200_OK)


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsAdminUser])
def student_fines_view(request, student_number):
    student = _resolve_student(student_number)
    if not student:
        return Response({"detail": "Student not found"}, status=status.HTTP_404_NOT_FOUND)

    amount = _parse_amount(request.data.get("amount"))
    if amount is None:
        return Response({"detail": "amount must be a positive number"}, status=status.HTTP_400_BAD_REQUEST)

    reason = (request.data.get("reason") or "OTHER").strip().upper()
    comment = (request.data.get("comment") or "").strip()
    currency = (request.data.get("currency") or "AED").strip().upper() or "AED"
    fine_reason = reason if not comment else f"{reason}: {comment}"

    fine = Fine.objects.create(user=student, amount=amount, reason=fine_reason)
    AuditLog.objects.create(
        actor=request.user,
        action=AuditLog.Action.CREATE,
        target_model="Fine",
        target_pk=str(fine.id),
        before=None,
        after={
            "user_id": student.id,
            "amount": str(fine.amount),
            "reason": fine.reason,
            "currency": currency,
        },
        reason="Fine applied via /api/students endpoint",
    )
    return Response(
        {
            "id": fine.id,
            "studentNumber": student.username,
            "amount": str(fine.amount),
            "currency": currency,
            "reason": reason,
            "comment": comment,
            "paid": fine.paid,
            "waived": fine.waived,
            "createdAt": fine.created_at.isoformat() if fine.created_at else None,
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsAdminUser])
def student_notes_view(request, student_number):
    student = _resolve_student(student_number)
    if not student:
        return Response({"detail": "Student not found"}, status=status.HTTP_404_NOT_FOUND)

    note_text = (request.data.get("note") or "").strip()
    if not note_text:
        return Response({"detail": "note is required"}, status=status.HTTP_400_BAD_REQUEST)

    note = StudentAdminNote.objects.create(
        user=student,
        created_by=request.user,
        note=note_text,
    )
    AuditLog.objects.create(
        actor=request.user,
        action=AuditLog.Action.CREATE,
        target_model="StudentAdminNote",
        target_pk=str(note.id),
        before=None,
        after={"user_id": student.id, "note": note.note},
        reason="Admin note created via /api/students endpoint",
    )
    return Response(
        {
            "id": note.id,
            "studentNumber": student.username,
            "note": note.note,
            "adminId": request.user.id,
            "createdAt": note.created_at.isoformat() if note.created_at else None,
        },
        status=status.HTTP_201_CREATED,
    )
