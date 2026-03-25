from datetime import datetime
from decimal import Decimal, InvalidOperation
import re
import secrets

from django.contrib.auth.models import User
from django.db.models import Count, Q, Sum
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAdminUser, IsAuthenticated
from rest_framework.response import Response

from catalog.audit import audit_create, audit_delete, audit_link_copy, audit_update
from catalog.models import AuditLog, Book, BookCopy
from fines.models import Fine
from circulation.models import Loan
from circulation.services import return_loan

from .models import BorrowBlock, EventRegistration, Profile, StudentAdminNote, SystemSetting

DEMO_UPCOMING_EVENTS = [
    {
        "id": "evt-research-workshop",
        "title": "Research Workshop",
        "date": "2026-03-10",
        "location": "Academic Writing Lab",
        "summary": "Practical guidance on citations, sources, and publication workflows.",
    },
    {
        "id": "evt-library-orientation",
        "title": "Library Orientation",
        "date": "2026-03-13",
        "location": "Main Library Hall",
        "summary": "Onboarding session for borrowing, digital resources, and help channels.",
    },
    {
        "id": "evt-digital-resources",
        "title": "Digital Resources Training",
        "date": "2026-03-18",
        "location": "Online Databases Lab",
        "summary": "Hands-on walkthrough for journal portals and research databases.",
    },
    {
        "id": "evt-thesis-clinic",
        "title": "Thesis Clinic: Methods and Citations",
        "date": "2026-03-20",
        "location": "Research Commons",
        "summary": "One-on-one support for thesis structure, references, and source quality.",
    },
    {
        "id": "evt-career-literacy",
        "title": "Career Literacy Session",
        "date": "2026-03-22",
        "location": "Learning Studio B",
        "summary": "How to use library resources for CV writing and interview preparation.",
    },
    {
        "id": "evt-data-visualization",
        "title": "Data Visualization Essentials",
        "date": "2026-03-24",
        "location": "Computer Lab 2",
        "summary": "Intro session on charts, storytelling, and dashboard design basics.",
    },
    {
        "id": "evt-ai-study-workshop",
        "title": "AI Study Workshop",
        "date": "2026-03-27",
        "location": "Learning Innovation Hub",
        "summary": "Hands-on workshop on responsible AI tools for research, note-taking, and revision.",
    },
    {
        "id": "evt-archive-tour",
        "title": "Special Collections Archive Tour",
        "date": "2026-03-26",
        "location": "Archive Room",
        "summary": "Guided tour of rare collections and historical academic material.",
    },
    {
        "id": "evt-writing-bootcamp",
        "title": "Academic Writing Bootcamp",
        "date": "2026-03-28",
        "location": "Seminar Room 4",
        "summary": "Focused writing sprint with peer review and librarian mentoring.",
    },
    {
        "id": "evt-cybersecurity-lab-night",
        "title": "Cybersecurity Lab Night",
        "date": "2026-04-02",
        "location": "Innovation Lab",
        "summary": "Hands-on challenge labs on password security and phishing defense.",
        "discoverableOnly": True,
    },
    {
        "id": "evt-econometrics-problem-clinic",
        "title": "Econometrics Problem Clinic",
        "date": "2026-04-03",
        "location": "Quant Study Hall",
        "summary": "Solve regression and hypothesis-testing questions with guided support.",
        "discoverableOnly": True,
    },
    {
        "id": "evt-psychology-review-circle",
        "title": "Psychology Review Circle",
        "date": "2026-04-04",
        "location": "Quiet Floor Group Pod",
        "summary": "Weekly review group for cognitive and behavioral psychology modules.",
        "discoverableOnly": True,
    },
    {
        "id": "evt-finance-case-night",
        "title": "Finance Case Night",
        "date": "2026-04-05",
        "location": "Business Learning Hub",
        "summary": "Case-based discussion on valuation, risk, and portfolio choices.",
        "discoverableOnly": True,
    },
    {
        "id": "evt-biomed-journal-club",
        "title": "Biomedical Journal Club",
        "date": "2026-04-06",
        "location": "Science Commons",
        "summary": "Student-led journal discussion on current biomedical publications.",
        "discoverableOnly": True,
    },
    {
        "id": "evt-legal-research-hour",
        "title": "Legal Research Office Hour",
        "date": "2026-04-07",
        "location": "Law Resource Desk",
        "summary": "Drop-in help for legal databases, citations, and case law tracking.",
        "discoverableOnly": True,
    },
]

DEMO_NEWS_ITEMS = [
    {
        "id": "news-db-collection",
        "title": "New Database Collection Available",
        "publishedAt": "2026-02-20",
        "summary": "Expanded access to peer-reviewed journals and indexed conference papers.",
    },
    {
        "id": "news-extended-hours",
        "title": "Extended Library Hours During Exams",
        "publishedAt": "2026-02-18",
        "summary": "Library opening hours have been extended for exam preparation.",
    },
    {
        "id": "news-service-award",
        "title": "Library Service Excellence Award",
        "publishedAt": "2026-02-15",
        "summary": "Library staff received recognition for student support outcomes.",
    },
    {
        "id": "news-study-space",
        "title": "Study Space Expansion",
        "publishedAt": "2026-02-12",
        "summary": "New quiet study desks and collaborative zones are now available.",
    },
    {
        "id": "news-cyber-lab-kits",
        "title": "Cybersecurity Lab Kits Added",
        "publishedAt": "2026-03-01",
        "summary": "Practice kits for secure coding, packet analysis, and threat modeling are now available.",
    },
    {
        "id": "news-physics-bundle",
        "title": "Theoretical Physics Reference Bundle Released",
        "publishedAt": "2026-03-02",
        "summary": "New advanced titles in relativity, quantum mechanics, and field theory were added.",
    },
    {
        "id": "news-accessibility-upgrade",
        "title": "Catalog Accessibility Upgrade",
        "publishedAt": "2026-03-03",
        "summary": "Improved keyboard navigation and contrast updates rolled out to search pages.",
    },
    {
        "id": "news-faculty-picks",
        "title": "Faculty Picks Shelf Live",
        "publishedAt": "2026-03-04",
        "summary": "A rotating shelf of faculty-recommended books now appears in new arrivals.",
    },
    {
        "id": "news-psychology-reading-list",
        "title": "Psychology Reading List Updated",
        "publishedAt": "2026-03-12",
        "summary": "Core and elective reading lists for behavioral psychology are refreshed for this term.",
        "discoverableOnly": True,
    },
    {
        "id": "news-finance-handbook-drop",
        "title": "Finance Handbook Collection Expanded",
        "publishedAt": "2026-03-14",
        "summary": "New derivative pricing and portfolio risk handbooks are available in catalog.",
        "discoverableOnly": True,
    },
    {
        "id": "news-medicine-atlas-update",
        "title": "Medical Atlas Set Update",
        "publishedAt": "2026-03-15",
        "summary": "Latest edition anatomy and pathology atlases are now in the library holdings.",
        "discoverableOnly": True,
    },
    {
        "id": "news-environmental-briefs",
        "title": "Environmental Briefs Collection Added",
        "publishedAt": "2026-03-16",
        "summary": "Policy and climate briefing documents were added for environmental sciences.",
        "discoverableOnly": True,
    },
    {
        "id": "news-law-report-digest",
        "title": "Law Report Digest Uploaded",
        "publishedAt": "2026-03-17",
        "summary": "A searchable digest of recent law reports is now available to students.",
        "discoverableOnly": True,
    },
    {
        "id": "news-design-spotlight",
        "title": "Design Collection Spotlight",
        "publishedAt": "2026-03-18",
        "summary": "Featured design and human factors titles are now grouped for faster discovery.",
        "discoverableOnly": True,
    },
]

DEMO_VIDEO_ITEMS = [
    {
        "id": "vid-research-skills-masterclass",
        "title": "Research Skills Masterclass",
        "summary": "A guided video series covering research planning, searching, and organizing sources.",
        "topics": ["research", "citations", "academic skills"],
        "duration": "18 min",
    },
    {
        "id": "vid-cybersecurity-fundamentals",
        "title": "Cybersecurity Fundamentals",
        "summary": "Covers threats, network defence, authentication, and essential cyber safety concepts.",
        "topics": ["cybersecurity", "security", "authentication"],
        "duration": "13 min",
    },
    {
        "id": "vid-database-search-workshop",
        "title": "Database Search Workshop",
        "summary": "Learn how to search journal databases, refine results, and save articles effectively.",
        "topics": ["database", "research", "search"],
        "duration": "14 min",
    },
    {
        "id": "vid-study-strategies-explained",
        "title": "Study Strategies Explained",
        "summary": "Short lessons on revision methods, focus techniques, and better time management.",
        "topics": ["study", "revision", "time management"],
        "duration": "10 min",
    },
    {
        "id": "vid-introduction-to-academic-databases",
        "title": "Introduction to Academic Databases",
        "summary": "A beginner-friendly guide to finding trusted academic material faster.",
        "topics": ["databases", "research", "academic"],
        "duration": "12 min",
    },
    {
        "id": "vid-library-orientation-walkthrough",
        "title": "Library Orientation Walkthrough",
        "summary": "See the borrowing desk, quiet zones, printing help, and group study rooms.",
        "topics": ["orientation", "library", "campus support"],
        "duration": "9 min",
    },
    {
        "id": "vid-referencing-made-easy",
        "title": "Referencing Made Easy",
        "summary": "A simple video guide to APA, IEEE, and common referencing mistakes.",
        "topics": ["citations", "apa", "ieee", "referencing"],
        "duration": "11 min",
    },
    {
        "id": "vid-using-ieee-xplore-efficiently",
        "title": "Using IEEE Xplore Efficiently",
        "summary": "Learn faster search methods for engineering articles, filters, and downloads.",
        "topics": ["ieee", "engineering", "research tools"],
        "duration": "12 min",
    },
    {
        "id": "vid-exam-revision-techniques",
        "title": "Exam Revision Techniques",
        "summary": "Covers active recall, spaced repetition, and better exam preparation habits.",
        "topics": ["exam", "revision", "study skills"],
        "duration": "10 min",
    },
]


def _event_definitions_by_id():
    return {str(item.get("id", "")).strip(): item for item in DEMO_UPCOMING_EVENTS if item.get("id")}


def _is_librarian_or_admin(user):
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if user.is_staff or user.is_superuser:
        return True
    profile = getattr(user, "profile", None)
    return bool(profile and profile.role in {Profile.Role.LIBRARIAN, Profile.Role.ADMIN})


def _parse_event_date(value):
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        return None


def _event_registration_payload(registration, include_user=False):
    payload = {
        "registrationId": registration.id,
        "eventId": registration.event_id,
        "eventTitle": registration.event_title,
        "eventDate": registration.event_date.isoformat() if registration.event_date else None,
        "eventLocation": registration.event_location,
        "note": registration.note,
        "status": registration.status,
        "createdAt": registration.created_at.isoformat() if registration.created_at else None,
    }
    if include_user:
        user = registration.user
        payload["student"] = {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "fullName": f"{user.first_name} {user.last_name}".strip() or user.username,
        }
    return payload


def _loan_payload(loan):
    book_id = loan.copy.book_id if loan.copy_id else None

    return {
        # camelCase 
        "transactionId": loan.id,
        "bookId": book_id,
        "studentId": loan.user_id,
        "borrowedAt": loan.borrowed_at.isoformat() if loan.borrowed_at else None,
        "dueDate": loan.due_date.isoformat() if loan.due_date else None,
        "returnedAt": loan.returned_at.isoformat() if loan.returned_at else None,
        "status": "RETURNED" if loan.returned_at else "ACTIVE",

        # snake_case 
        "loan_id": loan.id,
        "book_id": book_id,
        "user_id": loan.user_id,
        "borrowed_at": loan.borrowed_at,
        "due_date": loan.due_date,
        "returned_at": loan.returned_at,
    }


def _fine_payload(fine):
    
    status_value = "WAIVED" if fine.waived else ("PAID" if fine.paid else "UNPAID")

    return {
        # camelCase (frontend expected)
        "fineId": fine.id,
        "amount": str(fine.amount),
        "currency": "AED",
        "reason": fine.reason or "",
        "status": status_value,
        "createdAt": fine.created_at.isoformat() if fine.created_at else None,
        "waivedReason": getattr(fine, "waived_reason", "") or "",

        # snake_case 
        "fine_id": fine.id,
        "user_id": fine.user_id,
        "amount_raw": fine.amount,
        "paid": fine.paid,
        "waived": fine.waived,
        "waived_reason": getattr(fine, "waived_reason", None),
    }

def _note_payload(note):
    admin = note.created_by
    admin_name = (f"{admin.first_name} {admin.last_name}".strip() if admin else "") or (admin.username if admin else "")
    return {
        "noteId": note.id,
        "note": note.note,
        "createdAt": note.created_at.isoformat() if note.created_at else None,
        "adminName": admin_name,
    }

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
    cover_image_url = ""
    if book.isbn:
        cover_image_url = f"https://covers.openlibrary.org/b/isbn/{book.isbn}-L.jpg"
    return {
        "id": book.id,
        "title": book.title,
        "author": book.author,
        "status": _book_status_for_dashboard(book),
        "summary": (book.summary or "")[:240],
        "coverImageUrl": cover_image_url,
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


def _split_full_name(full_name):
    parts = [part for part in (full_name or "").split() if part]
    if not parts:
        return "", ""
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], " ".join(parts[1:])


def _unique_username(seed):
    base = re.sub(r"[^a-z0-9._-]", "", (seed or "").strip().lower())
    base = base[:24] or "user"
    candidate = base
    suffix = 1
    while User.objects.filter(username=candidate).exists():
        suffix += 1
        candidate = f"{base[:20]}{suffix}"
    return candidate


def _generate_temp_password():
    return secrets.token_urlsafe(10)


def _settings_row():
    row = SystemSetting.objects.order_by("id").first()
    if row:
        return row
    return SystemSetting.objects.create()


def _settings_payload(row):
    return {
        "id": row.id,
        "libraryName": row.library_name,
        "overdueDaysLimit": row.overdue_days_limit,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
        "updatedBy": row.updated_by_id,
    }


@extend_schema(exclude=True)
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


@extend_schema(exclude=True)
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


@extend_schema(exclude=True)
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


@extend_schema(exclude=True)
@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated, IsAdminUser])
def student_fines_view(request, student_number):
    student = _resolve_student(student_number)
    if not student:
        return Response({"detail": "Student not found"}, status=status.HTTP_404_NOT_FOUND)

    if request.method == "GET":
        fines = Fine.objects.filter(user=student).order_by("-created_at", "-id")
        return Response([_fine_payload(f) for f in fines], status=status.HTTP_200_OK)    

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


@extend_schema(exclude=True)
@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated, IsAdminUser])
def student_notes_view(request, student_number):
    student = _resolve_student(student_number)
    if not student:
        return Response({"detail": "Student not found"}, status=status.HTTP_404_NOT_FOUND)

    if request.method == "GET":
        notes = (
            StudentAdminNote.objects.filter(user=student)
            .select_related("created_by")
            .order_by("-created_at", "-id")
        )
        return Response([_note_payload(n) for n in notes], status=status.HTTP_200_OK)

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


@extend_schema(exclude=True)
@api_view(["POST"])
@permission_classes([IsAuthenticated, IsAdminUser])
def users_create_view(request):
    full_name = (request.data.get("fullName") or request.data.get("full_name") or "").strip()
    email = (request.data.get("email") or "").strip().lower()
    requested_role = (request.data.get("role") or Profile.Role.STUDENT).strip().upper()
    username = (request.data.get("username") or "").strip()
    password = request.data.get("password")

    if not email:
        return Response({"detail": "email is required"}, status=status.HTTP_400_BAD_REQUEST)
    if not full_name:
        return Response({"detail": "fullName is required"}, status=status.HTTP_400_BAD_REQUEST)
    if requested_role not in {Profile.Role.STUDENT, Profile.Role.LIBRARIAN, Profile.Role.ADMIN}:
        return Response(
            {"detail": "role must be STUDENT, LIBRARIAN, or ADMIN"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if User.objects.filter(email__iexact=email).exists():
        return Response({"detail": "email already exists"}, status=status.HTTP_400_BAD_REQUEST)

    if username:
        if User.objects.filter(username__iexact=username).exists():
            return Response({"detail": "username already exists"}, status=status.HTTP_400_BAD_REQUEST)
    else:
        seed = email.split("@")[0] if "@" in email else full_name.replace(" ", "").lower()
        username = _unique_username(seed)

    generated_password = False
    if password is None or str(password).strip() == "":
        password = _generate_temp_password()
        generated_password = True
    elif len(str(password)) < 6:
        return Response(
            {"detail": "password must be at least 6 characters"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    first_name, last_name = _split_full_name(full_name)
    user = User.objects.create_user(
        username=username,
        email=email,
        password=password,
        first_name=first_name,
        last_name=last_name,
    )
    profile, _ = Profile.objects.get_or_create(user=user)
    profile.role = requested_role
    profile.save(update_fields=["role"])

    user.is_staff = requested_role in {Profile.Role.LIBRARIAN, Profile.Role.ADMIN}
    user.save(update_fields=["is_staff"])

    AuditLog.objects.create(
        actor=request.user,
        action=AuditLog.Action.CREATE,
        target_model="User",
        target_pk=str(user.id),
        before=None,
        after={
            "username": user.username,
            "email": user.email,
            "role": profile.role,
            "is_staff": user.is_staff,
        },
        reason="User created via /api/users endpoint",
    )

    payload = {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "fullName": f"{user.first_name} {user.last_name}".strip(),
        "role": profile.role,
        "isStaff": user.is_staff,
    }
    if generated_password:
        payload["temporaryPassword"] = password
    return Response(payload, status=status.HTTP_201_CREATED)


@extend_schema(exclude=True)
@api_view(["GET", "PATCH"])
@permission_classes([IsAuthenticated, IsAdminUser])
def system_settings_view(request):
    row = _settings_row()
    if request.method == "GET":
        return Response(_settings_payload(row), status=status.HTTP_200_OK)

    library_name = request.data.get("libraryName", request.data.get("library_name"))
    overdue_limit = request.data.get("overdueDaysLimit", request.data.get("overdue_days_limit"))
    if library_name is None and overdue_limit is None:
        return Response(
            {"detail": "At least one field is required: libraryName or overdueDaysLimit"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    before = {
        "library_name": row.library_name,
        "overdue_days_limit": row.overdue_days_limit,
    }
    changed_fields = []
    if library_name is not None:
        value = str(library_name).strip()
        if not value:
            return Response({"detail": "libraryName cannot be blank"}, status=status.HTTP_400_BAD_REQUEST)
        if len(value) > 120:
            return Response({"detail": "libraryName is too long"}, status=status.HTTP_400_BAD_REQUEST)
        row.library_name = value
        changed_fields.append("library_name")

    if overdue_limit is not None:
        try:
            parsed_limit = int(overdue_limit)
        except (TypeError, ValueError):
            return Response({"detail": "overdueDaysLimit must be an integer"}, status=status.HTTP_400_BAD_REQUEST)
        if parsed_limit < 1 or parsed_limit > 365:
            return Response(
                {"detail": "overdueDaysLimit must be between 1 and 365"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        row.overdue_days_limit = parsed_limit
        changed_fields.append("overdue_days_limit")

    row.updated_by = request.user
    changed_fields.append("updated_by")
    row.save(update_fields=changed_fields + ["updated_at"])

    AuditLog.objects.create(
        actor=request.user,
        action=AuditLog.Action.UPDATE,
        target_model="SystemSetting",
        target_pk=str(row.id),
        before=before,
        after={
            "library_name": row.library_name,
            "overdue_days_limit": row.overdue_days_limit,
        },
        reason="Updated via /api/settings endpoint",
    )
    return Response(_settings_payload(row), status=status.HTTP_200_OK)

@extend_schema(exclude=True)
@api_view(["GET"])
@permission_classes([IsAdminUser])
def admin_loans(request):
    """
    Admin endpoint to list all loans.
    Supports optional query filters.
    """
    loans = Loan.objects.all().order_by("-borrowed_at")

    book_id = request.GET.get("bookId")
    student_id = request.GET.get("studentId")

    if book_id:
        loans = loans.filter(copy__book_id=book_id)

    if student_id:
        loans = loans.filter(user_id=student_id)

    data = [_loan_payload(loan) for loan in loans]

    return Response({
        "data": data
    })

@extend_schema(exclude=True)
@api_view(["GET"])
@permission_classes([IsAuthenticated, IsAdminUser])
def student_loans_view(request, student_number):
    student = _resolve_student(student_number)
    if not student:
        return Response({"detail": "Student not found"}, status=status.HTTP_404_NOT_FOUND)

    status_filter = (request.query_params.get("status") or "").strip().upper()

    loans = (
        Loan.objects.filter(user=student)
        .select_related("copy", "copy__book")
        .order_by("-borrowed_at", "-id")
    )

    if status_filter == "ACTIVE":
        loans = loans.filter(returned_at__isnull=True)

    if status_filter == "RETURNED":
        loans = loans.filter(returned_at__isnull=False)

    results = [_loan_payload(loan) for loan in loans]

    return Response(results, status=status.HTTP_200_OK)

@extend_schema(exclude=True)
@api_view(["GET"])
@permission_classes([IsAuthenticated, IsAdminUser])
def student_history_view(request, student_number):
    student = _resolve_student(student_number)
    if not student:
        return Response({"detail": "Student not found"}, status=status.HTTP_404_NOT_FOUND)

    loans = (
        Loan.objects.filter(user=student)
        .select_related("copy", "copy__book")
        .order_by("-borrowed_at", "-id")
    )

    results = []
    for loan in loans:
        book = loan.copy.book
        results.append({
            "bookId": book.id,
            "title": book.title,
            "issuedAt": loan.borrowed_at.isoformat() if loan.borrowed_at else None,
            "returnedAt": loan.returned_at.isoformat() if loan.returned_at else None,
            "status": "RETURNED" if loan.returned_at else "ACTIVE",
        })

    return Response(results, status=status.HTTP_200_OK)

@extend_schema(exclude=True)
@api_view(["POST"])
@permission_classes([IsAuthenticated, IsAdminUser])
def transactions_return_view(request):
    tx_id = request.data.get("transactionId")
    try:
        loan_id = int(tx_id)
    except (TypeError, ValueError):
        return Response({"detail": "transactionId must be an integer"}, status=status.HTTP_400_BAD_REQUEST)

    try:
        loan, changed = return_loan(loan_id=loan_id, actor=request.user)
    except ValueError as e:
        if str(e) == "loan_not_found":
            return Response({"detail": "Loan not found"}, status=status.HTTP_404_NOT_FOUND)
        return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    # Minimal frontend-friendly response
    return Response(
        {
            "transactionId": loan.id,
            "status": "RETURNED" if loan.returned_at else "ACTIVE",
            "returnedAt": loan.returned_at.isoformat() if loan.returned_at else None,
            "changed": changed,
        },
        status=status.HTTP_200_OK,
    )

@extend_schema(exclude=True)
@api_view(["PATCH"])
@permission_classes([IsAuthenticated, IsAdminUser])
def fine_patch_view(request, fine_id: int):
    fine = Fine.objects.filter(id=fine_id).first()
    if not fine:
        return Response({"detail": "Fine not found"}, status=status.HTTP_404_NOT_FOUND)

    requested_status = (request.data.get("status") or "").strip().upper()
    if requested_status != "PAID":
        return Response({"detail": "status must be PAID"}, status=status.HTTP_400_BAD_REQUEST)

    if fine.waived:
        return Response({"detail": "Cannot pay a waived fine"}, status=status.HTTP_400_BAD_REQUEST)

    before = {"paid": fine.paid, "waived": fine.waived}
    fine.paid = True
    fine.save(update_fields=["paid"])

    AuditLog.objects.create(
        actor=request.user,
        action=AuditLog.Action.UPDATE,
        target_model="Fine",
        target_pk=str(fine.id),
        before=before,
        after={"paid": fine.paid, "waived": fine.waived},
        reason="Fine marked PAID via /api/fines endpoint",
    )

    return Response(_fine_payload(fine), status=status.HTTP_200_OK)


@extend_schema(exclude=True)
@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def event_registrations_view(request):
    if request.method == "GET":
        include_all = _is_librarian_or_admin(request.user)
        registrations = EventRegistration.objects.select_related("user").order_by("-created_at", "-id")
        if not include_all:
            registrations = registrations.filter(user=request.user)

        return Response(
            {
                "scope": "all" if include_all else "mine",
                "count": registrations.count(),
                "results": [
                    _event_registration_payload(reg, include_user=include_all)
                    for reg in registrations
                ],
            },
            status=status.HTTP_200_OK,
        )

    event_id = str(request.data.get("eventId", "")).strip()
    note = str(request.data.get("note", "")).strip()
    if not event_id:
        return Response({"detail": "eventId is required"}, status=status.HTTP_400_BAD_REQUEST)

    event_map = _event_definitions_by_id()
    event_data = event_map.get(event_id)
    if not event_data:
        return Response({"detail": "Unknown eventId"}, status=status.HTTP_400_BAD_REQUEST)

    registration_defaults = {
        "event_title": str(event_data.get("title", "")).strip() or event_id,
        "event_date": _parse_event_date(event_data.get("date")),
        "event_location": str(event_data.get("location", "")).strip(),
        "note": note,
        "status": EventRegistration.Status.REGISTERED,
    }

    registration, created = EventRegistration.objects.get_or_create(
        user=request.user,
        event_id=event_id,
        defaults=registration_defaults,
    )

    if not created:
        if registration.status == EventRegistration.Status.CANCELLED:
            registration.status = EventRegistration.Status.REGISTERED
            registration.note = note
            registration.event_title = registration_defaults["event_title"]
            registration.event_date = registration_defaults["event_date"]
            registration.event_location = registration_defaults["event_location"]
            registration.save(
                update_fields=["status", "note", "event_title", "event_date", "event_location", "updated_at"]
            )
            return Response(_event_registration_payload(registration), status=status.HTTP_200_OK)
        return Response(
            {
                "detail": "Already registered for this event",
                "registration": _event_registration_payload(registration),
            },
            status=status.HTTP_409_CONFLICT,
        )

    return Response(_event_registration_payload(registration), status=status.HTTP_201_CREATED)


@extend_schema(exclude=True)
@api_view(["GET"])
@permission_classes([AllowAny])
def events_news_feed_view(request):
    return Response(
        {
            "generatedAt": timezone.now().isoformat(),
            "upcomingEvents": DEMO_UPCOMING_EVENTS,
            "news": DEMO_NEWS_ITEMS,
            "videos": DEMO_VIDEO_ITEMS,
        },
        status=status.HTTP_200_OK,
    )
