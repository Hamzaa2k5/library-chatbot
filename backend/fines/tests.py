from django.test import TestCase
from decimal import Decimal
from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from fines.models import Fine


class FinesAPITests(APITestCase):
    def setUp(self):
        # Normal user + staff user
        self.user = User.objects.create_user(username="user1", password="pass12345")
        self.staff = User.objects.create_user(username="staff1", password="pass12345", is_staff=True)

        # Some fines
        self.user_fine = Fine.objects.create(
            user=self.user,
            amount=Decimal("60.00"),
            reason="Test fine",
            paid=False,
        )
        self.other_user = User.objects.create_user(username="user2", password="pass12345")
        self.other_fine = Fine.objects.create(
            user=self.other_user,
            amount=Decimal("10.00"),
            reason="Other user fine",
            paid=False,
        )

    def test_list_requires_auth(self):
        res = self.client.get("/api/fines/")
        self.assertIn(res.status_code, [status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN])

    def test_list_as_user_only_sees_own(self):
        self.client.force_authenticate(user=self.user)
        res = self.client.get("/api/fines/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        # Expect only own fine 
        returned_ids = [item["id"] for item in res.data]
        self.assertIn(self.user_fine.id, returned_ids)
        self.assertNotIn(self.other_fine.id, returned_ids)

    def test_list_as_staff_sees_all(self):
        self.client.force_authenticate(user=self.staff)
        res = self.client.get("/api/fines/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        returned_ids = [item["id"] for item in res.data]
        self.assertIn(self.user_fine.id, returned_ids)
        self.assertIn(self.other_fine.id, returned_ids)

    def test_status_endpoint_returns_block_fields(self):
        self.client.force_authenticate(user=self.user)
        res = self.client.get("/api/fines/status/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        
        self.assertIn("unpaid_total", res.data)
        self.assertIn("threshold", res.data)
        self.assertIn("is_blocked", res.data)

    def test_pay_endpoint_marks_paid(self):
        self.client.force_authenticate(user=self.user)

        res = self.client.post(f"/api/fines/{self.user_fine.id}/pay/", data={})
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        self.user_fine.refresh_from_db()
        self.assertTrue(self.user_fine.paid)

    def test_waive_requires_staff(self):
        self.client.force_authenticate(user=self.user)
        res = self.client.post(f"/api/fines/{self.user_fine.id}/waive/", data={"reason": "waiver"})
        self.assertIn(res.status_code, [status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN])

    def test_waive_as_staff_sets_waived_fields(self):
        self.client.force_authenticate(user=self.staff)
        res = self.client.post(f"/api/fines/{self.user_fine.id}/waive/", data={"reason": "waived for testing"})
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        self.user_fine.refresh_from_db()
     
        self.assertTrue(self.user_fine.waived)
        self.assertIsNotNone(self.user_fine.waived_at)
        self.assertEqual(self.user_fine.waived_reason, "waived for testing")
