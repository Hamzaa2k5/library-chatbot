from django.contrib.auth.models import User
from django.urls import reverse
from django.test import override_settings
from django.conf import settings
from unittest.mock import patch
from rest_framework import status
from rest_framework.test import APITestCase
from .throttles import LoginThrottle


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

    def test_login_endpoint_throttling(self):
        """
        Test that login endpoint enforces IP-based throttling.
        With rate of 1/min, the 2nd request should return 429.
        """
        # Preserve existing settings and only override login throttle rate
        modified_rest_framework = {
            **settings.REST_FRAMEWORK,
            'DEFAULT_THROTTLE_RATES': {
                **settings.REST_FRAMEWORK['DEFAULT_THROTTLE_RATES'],
                'login': '1/min',
            }
        }
        
        with override_settings(REST_FRAMEWORK=modified_rest_framework):
            url = reverse("login")
            payload = {
                "username": "throttle_test_user",
                "password": "testpass123",
            }
            
            # Create a test user to attempt login
            User.objects.create_user(username="throttle_test_user", password="testpass123")
            
            with patch.object(LoginThrottle, "get_rate", return_value="1/min"):
                # Send 2 requests; the 2nd should be throttled
                response1 = self.client.post(
                    url,
                    payload,
                    format="json",
                    HTTP_X_FORWARDED_FOR="1.2.3.4",
                )
                response2 = self.client.post(
                    url,
                    payload,
                    format="json",
                    HTTP_X_FORWARDED_FOR="1.2.3.4",
                )
            
            # First request should succeed (200 or 401 depending on credentials, not 429)
            self.assertNotEqual(response1.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
            
            # Second request should be throttled
            self.assertEqual(response2.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

