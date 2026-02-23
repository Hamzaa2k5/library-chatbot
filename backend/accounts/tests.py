from django.contrib.auth.models import User
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import BorrowBlock, Profile
from catalog.models import AuditLog, Book, BookCopy
from circulation.models import Loan
from holds.models import Hold


class RegisterEndpointTests(APITestCase):
    def test_register_creates_user_and_profile(self):
        url = reverse("register")
        payload = {
            "username": "testuser",
            "email": "testuser@example.com",
            "password": "testpass123",
            "first_name": "Test",
            "last_name": "User",
        }

        response = self.client.post(url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(User.objects.filter(username="testuser").exists())
        user = User.objects.get(username="testuser")
        self.assertEqual(user.email, "testuser@example.com")
        self.assertTrue(hasattr(user, "profile"))

    def test_register_rejects_duplicate_username(self):
        User.objects.create_user(username="dupuser", password="pass12345")
        url = reverse("register")
        payload = {
            "username": "dupuser",
            "email": "dupuser@example.com",
            "password": "testpass123",
        }

        response = self.client.post(url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class AdminUserOpsTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="admin_ops", password="pass12345", is_staff=True
        )
        Profile.objects.get_or_create(user=self.admin, defaults={"role": Profile.Role.ADMIN})
        self.student = User.objects.create_user(username="student_ops", password="pass12345")
        Profile.objects.get_or_create(user=self.student, defaults={"role": Profile.Role.STUDENT})

    def test_admin_can_list_users_and_filter(self):
        self.client.force_authenticate(self.admin)
        response = self.client.get("/api/v1/admin/users/?q=student_ops")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["username"], "student_ops")

    def test_admin_can_update_role(self):
        self.client.force_authenticate(self.admin)
        response = self.client.patch(
            f"/api/v1/admin/users/{self.student.id}/role/",
            {"role": "LIBRARIAN"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.student.refresh_from_db()
        self.assertEqual(self.student.profile.role, Profile.Role.LIBRARIAN)

    def test_admin_can_set_and_clear_borrow_block(self):
        self.client.force_authenticate(self.admin)
        create_response = self.client.post(
            f"/api/v1/admin/users/{self.student.id}/borrow-block/",
            {"reason": "Policy violation"},
            format="json",
        )
        self.assertEqual(create_response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(BorrowBlock.objects.filter(user=self.student, cleared_at__isnull=True).exists())

        clear_response = self.client.delete(
            f"/api/v1/admin/users/{self.student.id}/borrow-block/",
            {"reason": "Cleared after review"},
            format="json",
        )
        self.assertEqual(clear_response.status_code, status.HTTP_200_OK)
        self.assertFalse(BorrowBlock.objects.filter(user=self.student, cleared_at__isnull=True).exists())


class AdminReportsTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="admin_reports", password="pass12345", is_staff=True
        )
        Profile.objects.get_or_create(user=self.admin, defaults={"role": Profile.Role.ADMIN})
        self.student = User.objects.create_user(username="student_reports", password="pass12345")
        Profile.objects.get_or_create(user=self.student, defaults={"role": Profile.Role.STUDENT})

        self.book = Book.objects.create(title="Reports Book", author="Reports Author")
        self.copy = BookCopy.objects.create(
            book=self.book,
            barcode="RPT-COPY-1",
            status=BookCopy.Status.LOANED,
        )
        self.loan = Loan.objects.create(
            user=self.student,
            copy=self.copy,
            due_date=timezone.now() - timezone.timedelta(days=2),
        )
        self.hold = Hold.objects.create(user=self.student, book=self.book, status=Hold.Status.QUEUED)
        AuditLog.objects.create(
            actor=self.admin,
            action=AuditLog.Action.UPDATE,
            target_model="Loan",
            target_pk=str(self.loan.id),
            before={"dummy": True},
            after={"dummy": False},
            reason="reports test log",
        )

    def test_reports_require_admin(self):
        self.client.force_authenticate(self.student)
        response = self.client.get("/api/v1/admin/reports/overdues/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_overdues_report_json_and_csv(self):
        self.client.force_authenticate(self.admin)
        response = self.client.get("/api/v1/admin/reports/overdues/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(response.data["count"], 1)

        csv_response = self.client.get("/api/v1/admin/reports/overdues/?export=csv")
        self.assertEqual(csv_response.status_code, status.HTTP_200_OK)
        self.assertIn("text/csv", csv_response["Content-Type"])

    def test_holds_report(self):
        self.client.force_authenticate(self.admin)
        response = self.client.get("/api/v1/admin/reports/holds/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(response.data["count"], 1)
        self.assertIn("meta", response.data)

    def test_reports_pagination_and_filters(self):
        self.client.force_authenticate(self.admin)
        overdue = self.client.get(
            f"/api/v1/admin/reports/overdues/?user_id={self.student.id}&page=1&page_size=1"
        )
        self.assertEqual(overdue.status_code, status.HTTP_200_OK)
        self.assertEqual(overdue.data["meta"]["page"], 1)
        self.assertEqual(overdue.data["meta"]["page_size"], 1)
        self.assertLessEqual(overdue.data["meta"]["returned"], 1)

        holds = self.client.get(
            f"/api/v1/admin/reports/holds/?status=QUEUED&book_id={self.book.id}&q=Reports"
        )
        self.assertEqual(holds.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(holds.data["count"], 1)

        inventory = self.client.get("/api/v1/admin/reports/inventory/?status=LOANED")
        self.assertEqual(inventory.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(inventory.data["count"], 1)

    def test_inventory_and_popular_reports(self):
        self.client.force_authenticate(self.admin)
        inv = self.client.get("/api/v1/admin/reports/inventory/")
        pop = self.client.get("/api/v1/admin/reports/popular-titles/")
        self.assertEqual(inv.status_code, status.HTTP_200_OK)
        self.assertEqual(pop.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(inv.data["count"], 1)
        self.assertGreaterEqual(pop.data["count"], 1)

    def test_audit_logs_filter_and_csv(self):
        self.client.force_authenticate(self.admin)
        response = self.client.get(
            f"/api/v1/admin/audit-logs/?target_model=Loan&target_pk={self.loan.id}&actor_username=admin_reports&include_changes=1&page=1&page_size=1"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(response.data["count"], 1)
        self.assertIn("before", response.data["results"][0])
        self.assertIn("after", response.data["results"][0])
        self.assertIn("before_json", response.data["results"][0])
        self.assertIn("after_json", response.data["results"][0])

        csv_response = self.client.get("/api/v1/admin/audit-logs/?export=csv")
        self.assertEqual(csv_response.status_code, status.HTTP_200_OK)
        self.assertIn("text/csv", csv_response["Content-Type"])

    def test_audit_logs_rejects_invalid_filters(self):
        self.client.force_authenticate(self.admin)
        bad_action = self.client.get("/api/v1/admin/audit-logs/?action=INVALID_ACTION")
        self.assertEqual(bad_action.status_code, status.HTTP_400_BAD_REQUEST)

        bad_actor = self.client.get("/api/v1/admin/audit-logs/?actor_id=not-an-int")
        self.assertEqual(bad_actor.status_code, status.HTTP_400_BAD_REQUEST)

        bad_date = self.client.get("/api/v1/admin/audit-logs/?date_from=bogus-date")
        self.assertEqual(bad_date.status_code, status.HTTP_400_BAD_REQUEST)

        unknown = self.client.get("/api/v1/admin/audit-logs/?unsupported_param=1")
        self.assertEqual(unknown.status_code, status.HTTP_400_BAD_REQUEST)

    def test_audit_logs_applies_default_window_metadata(self):
        self.client.force_authenticate(self.admin)
        response = self.client.get("/api/v1/admin/audit-logs/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["meta"]["default_window_applied"])
        self.assertEqual(response.data["meta"]["csv_limit_max"], 1000)


class ThrottleSecurityTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username="throttle_user", password="pass12345")
        self.admin = User.objects.create_user(username="throttle_admin", password="pass12345", is_staff=True)
        Profile.objects.get_or_create(user=self.admin, defaults={"role": Profile.Role.ADMIN})

    def tearDown(self):
        cache.clear()

    def test_login_endpoint_throttles_after_limit(self):
        payload = {"username": self.user.username, "password": "pass12345"}
        for _ in range(20):
            response = self.client.post("/api/auth/login/", payload, format="json")
            self.assertEqual(response.status_code, status.HTTP_200_OK)
        blocked = self.client.post("/api/auth/login/", payload, format="json")
        self.assertEqual(blocked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_admin_report_endpoint_throttles_after_limit(self):
        self.client.force_authenticate(self.admin)
        for _ in range(60):
            response = self.client.get("/api/v1/admin/reports/overdues/")
            self.assertEqual(response.status_code, status.HTTP_200_OK)
        blocked = self.client.get("/api/v1/admin/reports/overdues/")
        self.assertEqual(blocked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

