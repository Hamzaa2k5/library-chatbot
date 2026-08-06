import json
import shutil
import tempfile
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.signing import TimestampSigner
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import BorrowBlock, EventRegistration, Profile, StudentAdminNote, SystemSetting
from accounts.sso_adapter import SSOAdapter
from catalog.models import AuditLog, Book, BookCopy
from circulation.models import Loan
from fines.models import Fine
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


class LoginEndpointTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="login_email_user",
            email="login.email.user@example.com",
            password="pass12345",
        )
        Profile.objects.get_or_create(user=self.user, defaults={"role": Profile.Role.STUDENT})

    def test_login_accepts_email_identity(self):
        response = self.client.post(
            "/api/auth/login/",
            {"username": "login.email.user@example.com", "password": "pass12345"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)


class LogoutEndpointTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="logout_user",
            email="logout.user@example.com",
            password="pass12345",
        )
        Profile.objects.get_or_create(user=self.user, defaults={"role": Profile.Role.STUDENT})

    def test_logout_blacklists_refresh_token(self):
        login = self.client.post(
            "/api/auth/login/",
            {"username": "logout_user", "password": "pass12345"},
            format="json",
        )
        self.assertEqual(login.status_code, status.HTTP_200_OK)
        refresh = login.data["refresh"]
        access = login.data["access"]

        logout = self.client.post(
            "/api/auth/logout/",
            {"refresh": refresh},
            format="json",
            HTTP_AUTHORIZATION=f"Bearer {access}",
        )
        self.assertEqual(logout.status_code, status.HTTP_200_OK)

        refresh_again = self.client.post(
            "/api/auth/refresh/",
            {"refresh": refresh},
            format="json",
        )
        self.assertEqual(refresh_again.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_logout_requires_refresh(self):
        login = self.client.post(
            "/api/auth/login/",
            {"username": "logout_user", "password": "pass12345"},
            format="json",
        )
        access = login.data["access"]
        response = self.client.post(
            "/api/auth/logout/",
            {},
            format="json",
            HTTP_AUTHORIZATION=f"Bearer {access}",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class MeEndpointTests(APITestCase):
    def setUp(self):
        self._media_dir = tempfile.mkdtemp(prefix="accounts-tests-media-")
        self._media_override = override_settings(MEDIA_ROOT=self._media_dir)
        self._media_override.enable()
        self.addCleanup(self._media_override.disable)
        self.addCleanup(lambda: shutil.rmtree(self._media_dir, ignore_errors=True))

        self.user = User.objects.create_user(
            username="me_user",
            email="me.user@example.com",
            password="pass12345",
            first_name="Me",
            last_name="User",
        )
        Profile.objects.get_or_create(user=self.user, defaults={"role": Profile.Role.STUDENT})
        self.other = User.objects.create_user(
            username="other_user",
            email="other.user@example.com",
            password="pass12345",
        )

    def test_me_get_returns_profile(self):
        self.client.force_authenticate(self.user)
        response = self.client.get("/api/me/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["username"], "me_user")
        self.assertEqual(response.data["email"], "me.user@example.com")
        self.assertEqual(response.data["role"], Profile.Role.STUDENT)
        self.assertIn("avatar_url", response.data)
        self.assertEqual(response.data["avatar_url"], "")

    def test_me_patch_updates_name_and_email(self):
        self.client.force_authenticate(self.user)
        response = self.client.patch(
            "/api/me/",
            {"first_name": "Updated", "last_name": "Name", "email": "updated.user@example.com"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "Updated")
        self.assertEqual(self.user.last_name, "Name")
        self.assertEqual(self.user.email, "updated.user@example.com")

    def test_me_patch_rejects_duplicate_email(self):
        self.client.force_authenticate(self.user)
        response = self.client.patch(
            "/api/me/",
            {"email": "other.user@example.com"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_me_patch_uploads_avatar_file(self):
        self.client.force_authenticate(self.user)
        avatar = SimpleUploadedFile(
            "avatar.png",
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01",
            content_type="image/png",
        )
        response = self.client.patch(
            "/api/me/",
            {"avatar_file": avatar},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertTrue(bool(self.user.profile.avatar_file))
        self.assertTrue(self.user.profile.avatar_file.name.startswith("avatars/"))
        self.assertIn("/media/avatars/", response.data["avatar_url"])

    def test_me_patch_rejects_invalid_avatar_file_type(self):
        self.client.force_authenticate(self.user)
        avatar = SimpleUploadedFile(
            "avatar.txt",
            b"not-an-image",
            content_type="text/plain",
        )
        response = self.client.patch(
            "/api/me/",
            {"avatar_file": avatar},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("image file", str(response.data.get("detail", "")).lower())

    def test_me_patch_can_remove_avatar(self):
        self.client.force_authenticate(self.user)
        avatar = SimpleUploadedFile(
            "avatar.png",
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01",
            content_type="image/png",
        )
        upload_response = self.client.patch(
            "/api/me/",
            {"avatar_file": avatar},
            format="multipart",
        )
        self.assertEqual(upload_response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertTrue(bool(self.user.profile.avatar_file))

        remove_response = self.client.patch(
            "/api/me/",
            {"remove_avatar": True},
            format="json",
        )
        self.assertEqual(remove_response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertFalse(bool(self.user.profile.avatar_file))
        self.assertEqual(remove_response.data["avatar_url"], "")

    def test_me_patch_without_avatar_keeps_existing_avatar(self):
        self.client.force_authenticate(self.user)
        avatar = SimpleUploadedFile(
            "avatar.png",
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01",
            content_type="image/png",
        )
        upload_response = self.client.patch(
            "/api/me/",
            {"avatar_file": avatar},
            format="multipart",
        )
        self.assertEqual(upload_response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        original_name = self.user.profile.avatar_file.name

        patch_response = self.client.patch(
            "/api/me/",
            {"first_name": "Still"},
            format="json",
        )
        self.assertEqual(patch_response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertEqual(self.user.profile.avatar_file.name, original_name)
        self.assertIn("/media/avatars/", patch_response.data["avatar_url"])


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
        Hold.objects.create(user=self.student, book=self.book, status=Hold.Status.QUEUED)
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


class AdminFrontendIntegrationTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="admin_frontend", password="pass12345", is_staff=True
        )
        Profile.objects.get_or_create(user=self.admin, defaults={"role": Profile.Role.ADMIN})

        self.student = User.objects.create_user(
            username="21887064",
            password="pass12345",
            first_name="Shrey",
            last_name="Soral",
            email="shrey@example.com",
        )
        Profile.objects.get_or_create(user=self.student, defaults={"role": Profile.Role.STUDENT})

        self.other_user = User.objects.create_user(username="not_admin", password="pass12345")
        Profile.objects.get_or_create(user=self.other_user, defaults={"role": Profile.Role.STUDENT})

        self.book = Book.objects.create(title="API Integration Book", author="Integration Author")
        self.copy = BookCopy.objects.create(
            book=self.book,
            barcode="INT-COPY-1",
            status=BookCopy.Status.ON_SHELF,
        )

    def test_frontend_contract_routes_require_admin(self):
        unauth = self.client.get("/api/books/")
        self.assertEqual(unauth.status_code, status.HTTP_401_UNAUTHORIZED)

        self.client.force_authenticate(self.other_user)
        forbidden = self.client.get("/api/books/")
        self.assertEqual(forbidden.status_code, status.HTTP_403_FORBIDDEN)

    def test_books_contract_crud(self):
        self.client.force_authenticate(self.admin)

        create_response = self.client.post(
            "/api/books/",
            {"title": "Dashboard Book", "author": "Frontend Team", "status": "Available"},
            format="json",
        )
        self.assertEqual(create_response.status_code, status.HTTP_201_CREATED)
        self.assertIn("id", create_response.data)

        book_id = create_response.data["id"]
        list_response = self.client.get("/api/books/?q=dashboard")
        self.assertEqual(list_response.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(list_response.data), 1)

        update_response = self.client.patch(
            f"/api/books/{book_id}/",
            {"status": "Issued", "title": "Dashboard Book Updated"},
            format="json",
        )
        self.assertEqual(update_response.status_code, status.HTTP_200_OK)
        self.assertEqual(update_response.data["status"], "Issued")

        prefixed_get = self.client.get(f"/api/books/B{book_id}/")
        self.assertEqual(prefixed_get.status_code, status.HTTP_200_OK)

        delete_response = self.client.delete(f"/api/books/{book_id}/")
        self.assertEqual(delete_response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Book.objects.filter(id=book_id).exists())

    def test_student_lookup_fine_note_and_status(self):
        self.client.force_authenticate(self.admin)

        student_response = self.client.get("/api/students/21887064/")
        self.assertEqual(student_response.status_code, status.HTTP_200_OK)
        self.assertEqual(student_response.data["studentNumber"], "21887064")
        self.assertEqual(student_response.data["status"], "ACTIVE")

        fine_response = self.client.post(
            "/api/students/21887064/fines/",
            {"amount": "12.50", "currency": "AED", "reason": "OVERDUE", "comment": "Late return"},
            format="json",
        )
        self.assertEqual(fine_response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(Fine.objects.filter(user=self.student, amount="12.50").exists())

        note_response = self.client.post(
            "/api/students/21887064/notes/",
            {"note": "Warning issued for repeated late returns."},
            format="json",
        )
        self.assertEqual(note_response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(StudentAdminNote.objects.filter(user=self.student).exists())

        suspended_response = self.client.patch(
            "/api/students/21887064/",
            {"status": "SUSPENDED", "reason": "Policy breach"},
            format="json",
        )
        self.assertEqual(suspended_response.status_code, status.HTTP_200_OK)
        self.assertEqual(suspended_response.data["status"], "SUSPENDED")
        self.assertTrue(BorrowBlock.objects.filter(user=self.student, cleared_at__isnull=True).exists())

        active_response = self.client.patch(
            "/api/students/21887064/",
            {"status": "ACTIVE", "reason": "Issue resolved"},
            format="json",
        )
        self.assertEqual(active_response.status_code, status.HTTP_200_OK)
        self.assertEqual(active_response.data["status"], "ACTIVE")
        self.assertFalse(BorrowBlock.objects.filter(user=self.student, cleared_at__isnull=True).exists())

    def test_suspension_blocks_borrow_until_reactivated(self):
        self.client.force_authenticate(self.admin)

        suspend = self.client.patch(
            "/api/students/21887064/",
            {"status": "SUSPENDED", "reason": "Manual suspension"},
            format="json",
        )
        self.assertEqual(suspend.status_code, status.HTTP_200_OK)

        blocked_borrow = self.client.post(
            "/api/loans/borrow/",
            {"copy_id": self.copy.id, "user_id": self.student.id},
            format="json",
        )
        self.assertEqual(blocked_borrow.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(blocked_borrow.data["error"], "borrowing_block")

        reactivate = self.client.patch(
            "/api/students/21887064/",
            {"status": "ACTIVE", "reason": "Manual reactivation"},
            format="json",
        )
        self.assertEqual(reactivate.status_code, status.HTTP_200_OK)

        allowed_borrow = self.client.post(
            "/api/loans/borrow/",
            {"copy_id": self.copy.id, "user_id": self.student.id},
            format="json",
        )
        self.assertEqual(allowed_borrow.status_code, status.HTTP_201_CREATED)

    def test_quick_action_create_user_accepts_minimal_frontend_payload(self):
        self.client.force_authenticate(self.admin)

        response = self.client.post(
            "/api/users/",
            {"fullName": "New Frontend User", "email": "frontend.new.user@example.com"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn("temporaryPassword", response.data)
        self.assertEqual(response.data["role"], "STUDENT")
        self.assertTrue(User.objects.filter(email="frontend.new.user@example.com").exists())

        created = User.objects.get(email="frontend.new.user@example.com")
        self.assertTrue(hasattr(created, "profile"))
        self.assertEqual(created.profile.role, Profile.Role.STUDENT)

    def test_quick_action_settings_get_and_patch(self):
        self.client.force_authenticate(self.admin)

        initial = self.client.get("/api/settings/")
        self.assertEqual(initial.status_code, status.HTTP_200_OK)
        self.assertEqual(initial.data["libraryName"], "LibManage")
        self.assertEqual(initial.data["overdueDaysLimit"], 14)

        patched = self.client.patch(
            "/api/settings/",
            {"libraryName": "LEXI Library", "overdueDaysLimit": 21},
            format="json",
        )
        self.assertEqual(patched.status_code, status.HTTP_200_OK)
        self.assertEqual(patched.data["libraryName"], "LEXI Library")
        self.assertEqual(patched.data["overdueDaysLimit"], 21)

        settings_row = SystemSetting.objects.first()
        self.assertIsNotNone(settings_row)
        self.assertEqual(settings_row.library_name, "LEXI Library")
        self.assertEqual(settings_row.overdue_days_limit, 21)

    def test_quick_action_endpoints_forbid_non_admin(self):
        self.client.force_authenticate(self.other_user)

        create_user = self.client.post(
            "/api/users/",
            {"fullName": "Unauthorized User", "email": "unauth@example.com"},
            format="json",
        )
        self.assertEqual(create_user.status_code, status.HTTP_403_FORBIDDEN)

        patch_settings = self.client.patch(
            "/api/settings/",
            {"libraryName": "Should Fail"},
            format="json",
        )
        self.assertEqual(patch_settings.status_code, status.HTTP_403_FORBIDDEN)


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



class SSOAdapterTests(APITestCase):
    def test_sso_adapter_creates_user_and_profile_from_user_data(self):
        """Test that SSOAdapter.create_or_update_user creates a user and profile correctly."""
        adapter = SSOAdapter()
        user_data = {
            "email": "sso_user@example.com",
            "username": "sso_user",
            "first_name": "SSO",
            "last_name": "User",
        }

        profile = adapter.create_or_update_user(user_data)

        self.assertIsNotNone(profile)
        self.assertTrue(hasattr(profile, "user"))
        user = profile.user
        self.assertEqual(user.email, "sso_user@example.com")
        self.assertEqual(user.username, "sso_user")
        self.assertEqual(user.first_name, "SSO")
        self.assertEqual(user.last_name, "User")
        self.assertEqual(profile.role, Profile.Role.STUDENT)

    def test_sso_adapter_updates_existing_user(self):
        """Test that SSOAdapter.create_or_update_user updates an existing user."""
        existing_user = User.objects.create_user(
            username="existing_user",
            email="existing@example.com",
            first_name="Old",
            last_name="Name",
        )
        Profile.objects.get_or_create(user=existing_user)

        adapter = SSOAdapter()
        user_data = {
            "email": "existing@example.com",
            "first_name": "Updated",
            "last_name": "Name",
        }

        profile = adapter.create_or_update_user(user_data)

        self.assertEqual(profile.user.id, existing_user.id)
        existing_user.refresh_from_db()
        self.assertEqual(existing_user.first_name, "Updated")
        self.assertEqual(existing_user.last_name, "Name")

    def test_sso_adapter_requires_email(self):
        """Test that SSOAdapter.create_or_update_user raises ValueError without email."""
        adapter = SSOAdapter()
        user_data = {"first_name": "No Email", "last_name": "User"}

        with self.assertRaises(ValueError):
            adapter.create_or_update_user(user_data)

    def test_sso_adapter_handles_duplicate_username(self):
        """Test that SSOAdapter.create_or_update_user handles duplicate usernames by appending."""
        User.objects.create_user(username="user", email="first@example.com")

        adapter = SSOAdapter()
        user_data = {
            "email": "second@example.com",
            "username": "user",
            "first_name": "Second",
            "last_name": "User",
        }

        profile = adapter.create_or_update_user(user_data)

        self.assertNotEqual(profile.user.username, "user")
        self.assertTrue(profile.user.username.startswith("user"))
        self.assertEqual(profile.user.email, "second@example.com")


@override_settings(
    SSO_CLIENT_ID="test-client-id",
    SSO_CLIENT_SECRET="test-client-secret",
    SSO_ISSUER_URL="https://sso.example.com",
    SSO_REDIRECT_URI="https://app.example.com/auth/sso/callback",
)
class SSOAuthFlowTests(APITestCase):
    def test_sso_login_url_returns_state_and_authorize_url(self):
        with patch("accounts.views.SSOAdapter.build_authorize_url", return_value="https://sso.example.com/authorize?x=1"):
            response = self.client.get("/api/auth/sso/login-url/")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("authorize_url", response.data)
        self.assertIn("state", response.data)
        self.assertEqual(response.data["authorize_url"], "https://sso.example.com/authorize?x=1")

    def test_sso_callback_exchanges_code_and_returns_local_tokens(self):
        with patch("accounts.views.SSOAdapter.build_authorize_url", return_value="https://sso.example.com/authorize?x=1"):
            login_url_response = self.client.get("/api/auth/sso/login-url/")
        self.assertEqual(login_url_response.status_code, status.HTTP_200_OK)
        state = login_url_response.data["state"]
        state_payload = json.loads(TimestampSigner(salt="sso-state").unsign(state))
        nonce = state_payload["nonce"]

        with patch(
            "accounts.views.SSOAdapter.exchange_code_for_tokens",
            return_value={"id_token": "dummy-id-token"},
        ), patch(
            "accounts.views.SSOAdapter.validate_token",
            return_value={
                "email": "sso.flow@example.com",
                "preferred_username": "sso_flow",
                "given_name": "SSO",
                "family_name": "Flow",
                "nonce": nonce,
            },
        ):
            response = self.client.post(
                "/api/auth/sso/callback/",
                {"code": "provider-auth-code", "state": state},
                format="json",
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)
        self.assertEqual(response.data["user"]["email"], "sso.flow@example.com")
        self.assertTrue(User.objects.filter(email="sso.flow@example.com").exists())

    def test_sso_callback_rejects_invalid_state(self):
        response = self.client.post(
            "/api/auth/sso/callback/",
            {"code": "provider-auth-code", "state": "invalid-state"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class LoginAuditLoggingTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="audit_user",
            password="pass12345",
            email="audit@example.com",
        )
        Profile.objects.get_or_create(user=self.user, defaults={"role": Profile.Role.STUDENT})
        AuditLog.objects.all().delete()

    def test_successful_login_creates_audit_log(self):
        """Test that a successful login creates an AuditLog entry."""
        payload = {"username": "audit_user", "password": "pass12345"}
        response = self.client.post("/api/auth/login/", payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)

        audit_logs = AuditLog.objects.filter(
            actor=self.user,
            action=AuditLog.Action.CREATE,
            target_model="UserSession",
        )
        self.assertEqual(audit_logs.count(), 1)
        audit_log = audit_logs.first()
        self.assertEqual(audit_log.target_pk, str(self.user.id))
        self.assertEqual(audit_log.reason, "User login")

    def test_failed_login_creates_audit_log(self):
        """Test that a failed login creates an AuditLog entry without exposing secrets."""
        payload = {"username": "audit_user", "password": "wrongpassword"}
        response = self.client.post("/api/auth/login/", payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

        audit_logs = AuditLog.objects.filter(
            actor__isnull=True,
            action=AuditLog.Action.CREATE,
            target_model="UserSession",
            target_pk="unknown",
        )
        self.assertEqual(audit_logs.count(), 1)
        audit_log = audit_logs.first()
        self.assertIn("Failed login attempt", audit_log.reason)
        self.assertIn("audit_user", audit_log.reason)
        self.assertNotIn("password", audit_log.reason.lower())

    def test_failed_login_with_nonexistent_user_creates_audit_log(self):
        """Test that a failed login with nonexistent username is logged safely."""
        payload = {"username": "nonexistent_user", "password": "anypassword"}
        response = self.client.post("/api/auth/login/", payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

        audit_logs = AuditLog.objects.filter(
            actor__isnull=True,
            action=AuditLog.Action.CREATE,
            target_model="UserSession",
        )
        self.assertEqual(audit_logs.count(), 1)
        audit_log = audit_logs.first()
        self.assertIn("nonexistent_user", audit_log.reason)

class PublicEventsFeedTests(APITestCase):
    def test_events_news_feed_is_public(self):
        response = self.client.get("/api/events-news/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("upcomingEvents", response.data)
        self.assertIn("news", response.data)


class EventRegistrationApiTests(APITestCase):
    def setUp(self):
        self.student = User.objects.create_user(
            username="event_student",
            email="event.student@example.com",
            password="pass12345",
            first_name="Event",
            last_name="Student",
        )
        Profile.objects.get_or_create(user=self.student, defaults={"role": Profile.Role.STUDENT})

        self.admin = User.objects.create_user(
            username="event_admin",
            email="event.admin@example.com",
            password="pass12345",
            is_staff=True,
        )
        Profile.objects.get_or_create(user=self.admin, defaults={"role": Profile.Role.ADMIN})

    def test_event_registration_requires_authentication(self):
        post_response = self.client.post(
            "/api/events-registrations/",
            {"eventId": "evt-research-workshop"},
            format="json",
        )
        self.assertEqual(post_response.status_code, status.HTTP_401_UNAUTHORIZED)

        get_response = self.client.get("/api/events-registrations/")
        self.assertEqual(get_response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_student_can_register_and_list_own_registrations(self):
        self.client.force_authenticate(self.student)
        post_response = self.client.post(
            "/api/events-registrations/",
            {"eventId": "evt-research-workshop", "note": "Please reserve a seat."},
            format="json",
        )
        self.assertEqual(post_response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(post_response.data["eventId"], "evt-research-workshop")

        list_response = self.client.get("/api/events-registrations/")
        self.assertEqual(list_response.status_code, status.HTTP_200_OK)
        self.assertEqual(list_response.data["scope"], "mine")
        self.assertEqual(list_response.data["count"], 1)
        self.assertEqual(list_response.data["results"][0]["eventId"], "evt-research-workshop")

    def test_duplicate_registration_returns_conflict(self):
        self.client.force_authenticate(self.student)
        first = self.client.post(
            "/api/events-registrations/",
            {"eventId": "evt-library-orientation"},
            format="json",
        )
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)

        duplicate = self.client.post(
            "/api/events-registrations/",
            {"eventId": "evt-library-orientation"},
            format="json",
        )
        self.assertEqual(duplicate.status_code, status.HTTP_409_CONFLICT)
        self.assertIn("registration", duplicate.data)

    def test_unknown_event_rejected(self):
        self.client.force_authenticate(self.student)
        response = self.client.post(
            "/api/events-registrations/",
            {"eventId": "evt-does-not-exist"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_admin_can_view_all_registrations(self):
        EventRegistration.objects.create(
            user=self.student,
            event_id="evt-research-workshop",
            event_title="Research Workshop",
            event_location="Academic Writing Lab",
        )

        self.client.force_authenticate(self.admin)
        response = self.client.get("/api/events-registrations/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["scope"], "all")
        self.assertEqual(response.data["count"], 1)
        self.assertIn("student", response.data["results"][0])

