from django.core.cache import cache
from rest_framework import status
from rest_framework.test import APITestCase


class HealthThrottleTests(APITestCase):
    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    def test_health_endpoint_throttles_anonymous_requests(self):
        for _ in range(120):
            response = self.client.get("/api/health/")
            self.assertEqual(response.status_code, status.HTTP_200_OK)
        blocked = self.client.get("/api/health/")
        self.assertEqual(blocked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_health_endpoint_contains_operational_checks(self):
        response = self.client.get("/api/health/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("status", response.data)
        self.assertIn("checks", response.data)
        self.assertIn("database", response.data["checks"])
