from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import Profile


class DashboardTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="student", password="pass12345"
        )
        self.librarian = get_user_model().objects.create_user(
            username="librarian", password="pass12345"
        )
        Profile.objects.get_or_create(user=self.librarian, defaults={"role": Profile.Role.LIBRARIAN})
        self.admin = get_user_model().objects.create_user(
            username="admin", password="pass12345"
        )
        Profile.objects.get_or_create(user=self.admin, defaults={"role": Profile.Role.ADMIN})

    def test_student_dashboard(self):
        self.client.force_authenticate(self.user)
        url = reverse("dashboard:student-dashboard")
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_librarian_dashboard_forbidden_for_student(self):
        self.client.force_authenticate(self.user)
        url = reverse("dashboard:librarian-dashboard")
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_librarian_dashboard_ok(self):
        self.client.force_authenticate(self.librarian)
        url = reverse("dashboard:librarian-dashboard")
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_admin_dashboard_ok(self):
        self.client.force_authenticate(self.admin)
        url = reverse("dashboard:admin-dashboard")
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
