import os
import sys
from datetime import timedelta
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

from django.contrib.auth.models import User  # noqa: E402
from django.utils import timezone  # noqa: E402

from accounts.models import Profile  # noqa: E402
from catalog.models import Book, BookCopy, Branch  # noqa: E402
from circulation.models import Loan  # noqa: E402
from fines.models import Fine  # noqa: E402
from holds.models import Hold  # noqa: E402


def ensure_user(username, password, email, first_name, last_name, role):
    user, _ = User.objects.get_or_create(
        username=username,
        defaults={
            "email": email,
            "first_name": first_name,
            "last_name": last_name,
        },
    )
    user.email = email
    user.first_name = first_name
    user.last_name = last_name
    user.is_staff = role in {Profile.Role.ADMIN, Profile.Role.LIBRARIAN}
    user.set_password(password)
    user.save(update_fields=["email", "first_name", "last_name", "is_staff", "password"])

    profile, _ = Profile.objects.get_or_create(user=user)
    profile.role = role
    profile.save(update_fields=["role"])
    return user


def ensure_book_with_copy(title, author, isbn, barcode, status, branch):
    book, _ = Book.objects.get_or_create(
        isbn=isbn,
        defaults={
            "title": title,
            "author": author,
            "format": "Book",
            "year": timezone.now().year,
        },
    )

    if book.title != title or book.author != author:
        book.title = title
        book.author = author
        book.save(update_fields=["title", "author", "updated_at"])

    copy, _ = BookCopy.objects.get_or_create(
        barcode=barcode,
        defaults={
            "book": book,
            "status": status,
            "branch": branch,
            "condition": "Good",
        },
    )
    copy.book = book
    copy.status = status
    copy.branch = branch
    copy.condition = "Good"
    copy.save(update_fields=["book", "status", "branch", "condition", "updated_at"])
    return book, copy


def ensure_open_loan(user, copy, due_days):
    due_date = timezone.now() + timedelta(days=due_days)
    loan = Loan.objects.filter(user=user, copy=copy, returned_at__isnull=True).order_by("-id").first()
    if loan is None:
        loan = Loan.objects.create(user=user, copy=copy, due_date=due_date)
    loan.due_date = due_date
    loan.returned_at = None
    loan.save(update_fields=["due_date", "returned_at"])
    return loan


def ensure_hold(user, book, status):
    hold, _ = Hold.objects.get_or_create(
        user=user,
        book=book,
        defaults={"status": status},
    )
    hold.status = status
    hold.save(update_fields=["status"])
    return hold


def ensure_fine(user, amount, reason, loan=None):
    fine, _ = Fine.objects.get_or_create(
        user=user,
        amount=amount,
        reason=reason,
        paid=False,
        waived=False,
        defaults={"loan": loan},
    )
    fine.loan = loan
    fine.paid = False
    fine.waived = False
    fine.save(update_fields=["loan", "paid", "waived"])
    return fine


def main():
    branch, _ = Branch.objects.get_or_create(name="Dubai Main Branch")

    admin = ensure_user(
        username=os.getenv("DEMO_ADMIN_USERNAME", "admin_frontend_live"),
        password=os.getenv("DEMO_ADMIN_PASSWORD", "AdminPass123"),
        email=os.getenv("DEMO_ADMIN_EMAIL", "admin_frontend_live@example.com"),
        first_name="Admin",
        last_name="Live",
        role=Profile.Role.ADMIN,
    )

    librarian = ensure_user(
        username=os.getenv("DEMO_LIBRARIAN_USERNAME", "librarian_frontend_live"),
        password=os.getenv("DEMO_LIBRARIAN_PASSWORD", "LibrarianPass123"),
        email=os.getenv("DEMO_LIBRARIAN_EMAIL", "librarian_frontend_live@example.com"),
        first_name="Library",
        last_name="Staff",
        role=Profile.Role.LIBRARIAN,
    )

    student = ensure_user(
        username=os.getenv("DEMO_STUDENT_USERNAME", "21887064"),
        password=os.getenv("DEMO_STUDENT_PASSWORD", "StudentPass123"),
        email=os.getenv("DEMO_STUDENT_EMAIL", "student21887064@example.com"),
        first_name="Shrey",
        last_name="Soral",
        role=Profile.Role.STUDENT,
    )

    _, copy_available = ensure_book_with_copy(
        title="Operating Systems Concepts",
        author="Silberschatz",
        isbn="9781119456339",
        barcode="DBX-OS-001",
        status=BookCopy.Status.ON_SHELF,
        branch=branch,
    )

    book_loaned, copy_loaned = ensure_book_with_copy(
        title="Database System Concepts",
        author="Korth",
        isbn="9780073523323",
        barcode="DBX-DB-001",
        status=BookCopy.Status.LOANED,
        branch=branch,
    )

    book_hold, _ = ensure_book_with_copy(
        title="Computer Networks",
        author="Tanenbaum",
        isbn="9780133594140",
        barcode="DBX-NET-001",
        status=BookCopy.Status.ON_SHELF,
        branch=branch,
    )

    open_loan = ensure_open_loan(student, copy_loaned, due_days=-2)
    ensure_hold(student, book_hold, Hold.Status.QUEUED)
    ensure_fine(student, amount="15.00", reason="OVERDUE", loan=open_loan)

    # Keep at least one on-shelf copy explicitly available in data set.
    copy_available.status = BookCopy.Status.ON_SHELF
    copy_available.save(update_fields=["status", "updated_at"])

    print("Demo seed complete")
    print(f"Admin: {admin.username} / AdminPass123")
    print(f"Librarian: {librarian.username} / LibrarianPass123")
    print(f"Student: {student.username} / StudentPass123")


if __name__ == "__main__":
    main()
