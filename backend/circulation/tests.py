from decimal import Decimal
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from catalog.models import Book, BookCopy
from accounts.models import BorrowBlock
from circulation.models import Loan
from fines.models import Fine


User = get_user_model()


class CirculationApiTests(APITestCase):
    def setUp(self):
        self.student = User.objects.create_user(username="circ_student", password="pass12345")
        self.staff = User.objects.create_user(
            username="circ_staff", password="pass12345", is_staff=True
        )

        self.book = Book.objects.create(title="Circ Book", author="Circ Author")
        self.copy = BookCopy.objects.create(
            book=self.book,
            barcode="CIRC-COPY-1",
            status=BookCopy.Status.ON_SHELF,
        )

    def test_borrow_requires_staff(self):
        self.client.force_authenticate(self.student)
        response = self.client.post("/api/loans/borrow/", {"copy_id": self.copy.id}, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_borrow_success_for_staff(self):
        self.client.force_authenticate(self.staff)
        response = self.client.post("/api/loans/borrow/", {"copy_id": self.copy.id}, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.copy.refresh_from_db()
        self.assertEqual(self.copy.status, BookCopy.Status.LOANED)

    def test_borrow_blocked_by_fines_threshold(self):
        Fine.objects.create(
            user=self.staff,
            amount=Decimal("99.00"),
            paid=False,
            waived=False,
            reason="old fine",
        )
        self.client.force_authenticate(self.staff)
        response = self.client.post("/api/loans/borrow/", {"copy_id": self.copy.id}, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_borrow_blocked_by_admin_policy(self):
        BorrowBlock.objects.create(
            user=self.staff,
            reason="Suspended account",
            set_by=self.staff,
        )
        self.client.force_authenticate(self.staff)
        response = self.client.post("/api/loans/borrow/", {"copy_id": self.copy.id}, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_staff_can_issue_to_specific_user(self):
        self.client.force_authenticate(self.staff)
        response = self.client.post(
            "/api/loans/borrow/",
            {"copy_id": self.copy.id, "user_id": self.student.id},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        loan = Loan.objects.get(id=response.data["id"])
        self.assertEqual(loan.user_id, self.student.id)

    def test_renew_owner_only(self):
        loan = Loan.objects.create(
            user=self.staff,
            copy=self.copy,
            due_date=timezone.now() + timedelta(days=2),
        )
        self.client.force_authenticate(self.staff)
        response = self.client.post(f"/api/loans/loans/{loan.id}/renew/", {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        loan.refresh_from_db()
        self.assertEqual(loan.renewal_count, 1)

    def test_return_overdue_creates_fine(self):
        loan = Loan.objects.create(
            user=self.staff,
            copy=self.copy,
            due_date=timezone.now() - timedelta(days=3),
        )
        self.copy.status = BookCopy.Status.LOANED
        self.copy.save(update_fields=["status"])

        self.client.force_authenticate(self.staff)
        response = self.client.post(f"/api/loans/loans/{loan.id}/return/", {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        loan.refresh_from_db()
        self.copy.refresh_from_db()
        self.assertIsNotNone(loan.returned_at)
        self.assertEqual(self.copy.status, BookCopy.Status.ON_SHELF)
        self.assertTrue(Fine.objects.filter(loan=loan).exists())
