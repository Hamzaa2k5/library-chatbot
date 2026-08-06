from decimal import Decimal
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import Profile
from catalog.models import AuditLog, Book, BookCopy
from circulation.models import Loan
from fines.models import Fine


User = get_user_model()


class FineApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="fine_user", password="pass12345")
        self.other_user = User.objects.create_user(username="fine_other", password="pass12345")
        self.admin_user = User.objects.create_user(username="fine_admin", password="pass12345")
        Profile.objects.create(user=self.admin_user, role=Profile.Role.ADMIN)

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

        # For listing all fines, still use is_staff since the view checks is_staff
        admin_user_staff = User.objects.create_user(username="fine_admin_staff", password="pass12345", is_staff=True)
        self.client.force_authenticate(admin_user_staff)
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

    def test_waive_requires_admin_or_librarian(self):
        fine = Fine.objects.create(user=self.user, amount=Decimal("7.00"), paid=False, waived=False)

        self.client.force_authenticate(self.user)
        response = self.client.post(f"/api/fines/{fine.id}/waive/", {"reason": "policy"})
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(self.admin_user)
        response = self.client.post(f"/api/fines/{fine.id}/waive/", {"reason": "policy"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        fine.refresh_from_db()
        self.assertTrue(fine.waived)
        self.assertEqual(fine.waived_reason, "policy")


class FineWaiveRbacTests(APITestCase):
    """Test role-based access control for the fine waive endpoint."""

    def setUp(self):
        """Create test users with different Profile roles."""
        # Create student user
        self.student_user = User.objects.create_user(
            username="rbac_student", password="pass12345"
        )
        Profile.objects.create(user=self.student_user, role=Profile.Role.STUDENT)

        # Create librarian user
        self.librarian_user = User.objects.create_user(
            username="rbac_librarian", password="pass12345"
        )
        Profile.objects.create(user=self.librarian_user, role=Profile.Role.LIBRARIAN)

        # Create admin user
        self.admin_user = User.objects.create_user(
            username="rbac_admin", password="pass12345"
        )
        Profile.objects.create(user=self.admin_user, role=Profile.Role.ADMIN)

        # Create a fine for testing
        self.fine = Fine.objects.create(
            user=self.student_user, amount=Decimal("15.00"), paid=False, waived=False
        )

    def test_waive_student_forbidden(self):
        """Verify STUDENT receives 403 when attempting to waive a fine."""
        self.client.force_authenticate(self.student_user)
        response = self.client.post(
            f"/api/fines/{self.fine.id}/waive/", {"reason": "test waive"}
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.fine.refresh_from_db()
        self.assertFalse(self.fine.waived)

    def test_waive_librarian_allowed(self):
        """Verify LIBRARIAN receives 200 when waiving a fine."""
        self.client.force_authenticate(self.librarian_user)
        response = self.client.post(
            f"/api/fines/{self.fine.id}/waive/", {"reason": "librarian waive"}
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.fine.refresh_from_db()
        self.assertTrue(self.fine.waived)
        self.assertEqual(self.fine.waived_reason, "librarian waive")
        self.assertIsNotNone(self.fine.waived_at)

    def test_waive_admin_allowed(self):
        """Verify ADMIN receives 200 when waiving a fine."""
        self.client.force_authenticate(self.admin_user)
        response = self.client.post(
            f"/api/fines/{self.fine.id}/waive/", {"reason": "admin waive"}
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.fine.refresh_from_db()
        self.assertTrue(self.fine.waived)
        self.assertEqual(self.fine.waived_reason, "admin waive")
        self.assertIsNotNone(self.fine.waived_at)

    def test_waive_creates_audit_log(self):
        """Verify that waiving a fine creates an AuditLog entry."""
        self.client.force_authenticate(self.librarian_user)
        response = self.client.post(
            f"/api/fines/{self.fine.id}/waive/", {"reason": "audit test"}
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(
            AuditLog.objects.filter(
                target_model="Fine", target_pk=str(self.fine.id)
            ).exists()
        )
