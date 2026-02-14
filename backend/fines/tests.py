from decimal import Decimal
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from catalog.models import AuditLog, Book, BookCopy
from circulation.models import Loan
from fines.models import Fine


User = get_user_model()


class FineApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="fine_user", password="pass12345")
        self.other_user = User.objects.create_user(username="fine_other", password="pass12345")
        self.staff = User.objects.create_user(
            username="fine_staff", password="pass12345", is_staff=True
        )

        book = Book.objects.create(title="Fine Book", author="Author")
        copy = BookCopy.objects.create(book=book, barcode="FINE-COPY-1")
        self.loan = Loan.objects.create(
            user=self.user,
            copy=copy,
            due_date=timezone.now() + timedelta(days=7),
        )

    def test_list_permissions(self):
        Fine.objects.create(user=self.user, loan=self.loan, amount=Decimal("10.00"))
        Fine.objects.create(user=self.other_user, amount=Decimal("5.00"))

        self.client.force_authenticate(self.user)
        response = self.client.get("/api/fines/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

        self.client.force_authenticate(self.staff)
        response = self.client.get("/api/fines/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 2)

    def test_status_blocked_when_threshold_exceeded(self):
        Fine.objects.create(user=self.user, amount=Decimal("60.00"), paid=False, waived=False)
        self.client.force_authenticate(self.user)
        response = self.client.get("/api/fines/status/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["is_blocked"])

    def test_pay_own_fine_and_forbid_other_user(self):
        fine = Fine.objects.create(user=self.user, amount=Decimal("12.00"), paid=False, waived=False)

        self.client.force_authenticate(self.other_user)
        response = self.client.post(f"/api/fines/{fine.id}/pay/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(self.user)
        response = self.client.post(f"/api/fines/{fine.id}/pay/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        fine.refresh_from_db()
        self.assertTrue(fine.paid)
        self.assertTrue(AuditLog.objects.filter(target_model="Fine", target_pk=str(fine.id)).exists())

    def test_waive_requires_staff(self):
        fine = Fine.objects.create(user=self.user, amount=Decimal("7.00"), paid=False, waived=False)

        self.client.force_authenticate(self.user)
        response = self.client.post(f"/api/fines/{fine.id}/waive/", {"reason": "policy"})
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(self.staff)
        response = self.client.post(f"/api/fines/{fine.id}/waive/", {"reason": "policy"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        fine.refresh_from_db()
        self.assertTrue(fine.waived)
        self.assertEqual(fine.waived_reason, "policy")
