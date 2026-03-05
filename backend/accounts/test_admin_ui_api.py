from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.utils import timezone
from rest_framework.test import APITestCase

from catalog.models import Book, BookCopy
from circulation.models import Loan
from fines.models import Fine
from accounts.models import StudentAdminNote


class MohibAdminUICompatibilityTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin1", password="pass123")
        self.admin.is_staff = True
        self.admin.save()

        self.student = User.objects.create_user(username="21750000", password="pass123", email="s@curtin.edu")

        self.book = Book.objects.create(title="Clean Code", author="Robert Martin")
        self.copy = BookCopy.objects.create(book=self.book, barcode="BC-001", status=BookCopy.Status.LOANED)

        self.loan = Loan.objects.create(
            user=self.student,
            copy=self.copy,
            due_date=timezone.now() + timedelta(days=7),
        )

        self.fine = Fine.objects.create(user=self.student, amount=Decimal("20.00"), reason="OVERDUE")

        self.note = StudentAdminNote.objects.create(user=self.student, created_by=self.admin, note="Test note")

        self.client.force_authenticate(user=self.admin)

    def test_get_student_fines(self):
        res = self.client.get(f"/api/students/{self.student.username}/fines/")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIsInstance(data, list)
        self.assertTrue(any(item.get("fineId") == self.fine.id for item in data))

    def test_get_student_notes(self):
        res = self.client.get(f"/api/students/{self.student.username}/notes/")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIsInstance(data, list)
        self.assertTrue(any(item.get("noteId") == self.note.id for item in data))

    def test_get_student_active_loans(self):
        res = self.client.get(f"/api/students/{self.student.username}/loans/?status=ACTIVE")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIsInstance(data, list)
        self.assertTrue(any(item.get("transactionId") == self.loan.id for item in data))

    def test_post_return_transaction(self):
        res = self.client.post("/api/transactions/return/", {"transactionId": self.loan.id}, format="json")
        self.assertEqual(res.status_code, 200)

        self.loan.refresh_from_db()
        self.copy.refresh_from_db()

        self.assertIsNotNone(self.loan.returned_at)
        self.assertEqual(self.copy.status, BookCopy.Status.ON_SHELF)

    def test_patch_fine_paid(self):
        res = self.client.patch(f"/api/fines/{self.fine.id}/", {"status": "PAID"}, format="json")
        self.assertEqual(res.status_code, 200)

        self.fine.refresh_from_db()
        self.assertTrue(self.fine.paid)