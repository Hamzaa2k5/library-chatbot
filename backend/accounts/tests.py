from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import BorrowBlock, Profile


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

