from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import BorrowBlock
from catalog.models import AuditLog, Book, BookCopy, LoanRule
from fines.models import Fine
from holds.models import Hold

from .models import BorrowingBlock, Loan


User = get_user_model()


class CirculationApiTests(APITestCase):
    def setUp(self):
        self.student = User.objects.create_user(username="circ_student", password="pass12345")
        self.staff = User.objects.create_user(
            username="circ_staff", password="pass12345", is_staff=True
        )
        self.admin = User.objects.create_superuser(
            username="circ_admin", password="pass12345", email="admin@example.com"
        )
        self.patron = User.objects.create_user(username="patron", password="pass12345")
        self.other = User.objects.create_user(username="other_user", password="pass12345")

        self.rule = LoanRule.objects.create(name="Standard", loan_period_days=14, max_renewals=1)
        self.book = Book.objects.create(title="Circ Book", author="Circ Author", loan_rule=self.rule)
        self.copy = BookCopy.objects.create(
            book=self.book,
            barcode="CIRC-COPY-1",
            status=BookCopy.Status.ON_SHELF,
        )

    def _borrow_as_staff(self, user_id=None):
        self.client.force_authenticate(self.staff)
        payload = {"copy_id": self.copy.id}
        if user_id is not None:
            payload["user_id"] = user_id
        return self.client.post("/api/loans/borrow/", payload, format="json")

    def test_borrow_requires_staff(self):
        self.client.force_authenticate(self.student)
        response = self.client.post("/api/loans/borrow/", {"copy_id": self.copy.id}, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_borrow_success_for_staff_and_due_date_from_policy(self):
        response = self._borrow_as_staff(user_id=self.patron.id)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        loan = Loan.objects.get(id=response.json()["id"])
        self.copy.refresh_from_db()
        self.assertEqual(self.copy.status, BookCopy.Status.LOANED)
        due_delta = loan.due_date - timezone.now()
        self.assertTrue(
            timedelta(days=13, hours=23) <= due_delta <= timedelta(days=14, minutes=1)
        )
        self.assertTrue(
            AuditLog.objects.filter(target_model="Loan", target_pk=str(loan.id), reason="Loan issued").exists()
        )

    def test_staff_can_issue_to_specific_user(self):
        response = self._borrow_as_staff(user_id=self.student.id)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        loan = Loan.objects.get(id=response.json()["id"])
        self.assertEqual(loan.user_id, self.student.id)

    def test_borrow_denied_for_lost_removed_and_in_transit(self):
        for disallowed in [BookCopy.Status.LOST, BookCopy.Status.REMOVED, BookCopy.Status.IN_TRANSIT]:
            self.copy.status = disallowed
            self.copy.save(update_fields=["status"])
            response = self._borrow_as_staff(user_id=self.patron.id)
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_borrow_denied_on_overdue_block(self):
        Loan.objects.create(
            user=self.patron,
            copy=self.copy,
            due_date=timezone.now() - timedelta(days=2),
        )
        response = self._borrow_as_staff(user_id=self.patron.id)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(response.json()["error"], "overdue_block")

    def test_borrow_denied_on_fine_threshold(self):
        Fine.objects.create(
            user=self.patron,
            amount=Decimal("99.00"),
            paid=False,
            waived=False,
            reason="old fine",
        )
        response = self._borrow_as_staff(user_id=self.patron.id)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(response.json()["error"], "fines_block")

    def test_borrow_denied_on_admin_block(self):
        BorrowingBlock.objects.create(user=self.patron, reason="manual block", created_by=self.admin)
        response = self._borrow_as_staff(user_id=self.patron.id)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(response.json()["error"], "borrowing_block")

    def test_borrow_denied_on_legacy_accounts_block(self):
        BorrowBlock.objects.create(
            user=self.patron,
            reason="legacy admin block",
            set_by=self.admin,
        )
        response = self._borrow_as_staff(user_id=self.patron.id)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(response.json()["error"], "borrowing_block")

    def test_renew_requires_owner(self):
        loan = Loan.objects.create(
            user=self.patron,
            copy=self.copy,
            due_date=timezone.now() + timedelta(days=2),
        )
        self.client.force_authenticate(self.other)
        response = self.client.post(f"/api/loans/loans/{loan.id}/renew/", {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_staff_can_renew_on_behalf(self):
        loan = Loan.objects.create(
            user=self.patron,
            copy=self.copy,
            due_date=timezone.now() + timedelta(days=2),
        )
        self.client.force_authenticate(self.staff)
        response = self.client.post(
            f"/api/loans/loans/{loan.id}/renew/",
            {"user_id": self.patron.id},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        loan.refresh_from_db()
        self.assertEqual(loan.renewal_count, 1)

    def test_non_staff_cannot_renew_for_other_user(self):
        loan = Loan.objects.create(
            user=self.patron,
            copy=self.copy,
            due_date=timezone.now() + timedelta(days=2),
        )
        self.client.force_authenticate(self.other)
        response = self.client.post(
            f"/api/loans/loans/{loan.id}/renew/",
            {"user_id": self.patron.id},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_renew_denied_on_hold_queue_for_other_patron(self):
        loan = Loan.objects.create(
            user=self.patron,
            copy=self.copy,
            due_date=timezone.now() + timedelta(days=2),
        )
        Hold.objects.create(user=self.other, book=self.book, status=Hold.Status.QUEUED)
        self.client.force_authenticate(self.patron)
        response = self.client.post(f"/api/loans/loans/{loan.id}/renew/", {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.json()["error"], "hold_queue_block")

    def test_renew_denied_max_renewals_reached(self):
        loan = Loan.objects.create(
            user=self.patron,
            copy=self.copy,
            due_date=timezone.now() + timedelta(days=2),
            renewal_count=1,
        )
        self.client.force_authenticate(self.patron)
        response = self.client.post(f"/api/loans/loans/{loan.id}/renew/", {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.json()["error"], "max_renewals_reached")

    def test_renew_success_and_audit(self):
        loan = Loan.objects.create(
            user=self.patron,
            copy=self.copy,
            due_date=timezone.now() + timedelta(days=2),
            renewal_count=0,
        )
        self.client.force_authenticate(self.patron)
        response = self.client.post(f"/api/loans/loans/{loan.id}/renew/", {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        loan.refresh_from_db()
        self.assertEqual(loan.renewal_count, 1)
        self.assertTrue(
            AuditLog.objects.filter(target_model="Loan", target_pk=str(loan.id), reason="Loan renewed").exists()
        )

    def test_return_idempotent_and_single_audit(self):
        loan = Loan.objects.create(
            user=self.patron,
            copy=self.copy,
            due_date=timezone.now() + timedelta(days=1),
        )
        self.copy.status = BookCopy.Status.LOANED
        self.copy.save(update_fields=["status"])

        self.client.force_authenticate(self.staff)
        first = self.client.post(f"/api/loans/loans/{loan.id}/return/", {}, format="json")
        second = self.client.post(f"/api/loans/loans/{loan.id}/return/", {}, format="json")

        self.assertEqual(first.status_code, status.HTTP_200_OK)
        self.assertEqual(second.status_code, status.HTTP_200_OK)
        self.assertFalse(first.json()["idempotent"])
        self.assertTrue(second.json()["idempotent"])
        self.assertEqual(
            AuditLog.objects.filter(target_model="Loan", target_pk=str(loan.id), reason="Loan returned").count(),
            1,
        )

    def test_return_unknown_loan(self):
        self.client.force_authenticate(self.staff)
        response = self.client.post("/api/loans/loans/99999/return/", {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(response.json()["error"], "loan_not_found")

    def test_block_apply_clear_admin_only_with_reason_and_audit(self):
        self.client.force_authenticate(self.staff)
        response = self.client.post(
            "/api/loans/blocks/apply/",
            {"user_id": self.patron.id, "reason": "policy"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(self.admin)
        response = self.client.post(
            "/api/loans/blocks/apply/",
            {"user_id": self.patron.id, "reason": "policy"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(BorrowingBlock.objects.filter(user=self.patron, cleared_at__isnull=True).exists())
        self.assertTrue(
            AuditLog.objects.filter(target_model="BorrowingBlock", reason="Borrowing block applied").exists()
        )

        response = self.client.post(
            "/api/loans/blocks/clear/",
            {"user_id": self.patron.id, "reason": "resolved"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(BorrowingBlock.objects.filter(user=self.patron, cleared_at__isnull=True).exists())
        self.assertTrue(
            AuditLog.objects.filter(target_model="BorrowingBlock", reason="Borrowing block cleared").exists()
        )
