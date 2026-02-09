from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from catalog.models import Book, BookCopy, Branch, Shelf
from .models import Hold, HoldNotification
from .services import expire_overdue_holds, process_copy_returned


class HoldApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user1 = get_user_model().objects.create_user(
            username="user1", password="pass"
        )
        self.user2 = get_user_model().objects.create_user(
            username="user2", password="pass"
        )
        self.staff = get_user_model().objects.create_user(
            username="staff", password="pass", is_staff=True
        )

        self.book = Book.objects.create(title="Dune", author="Frank Herbert")
        self.branch = Branch.objects.create(name="Main")
        self.shelf = Shelf.objects.create(
            branch=self.branch, code="A1", range_start="A", range_end="C"
        )
        self.copy = BookCopy.objects.create(
            book=self.book,
            barcode="COPY-100",
            status=BookCopy.Status.LOANED,
            branch=self.branch,
            shelf=self.shelf,
        )

    def test_place_hold_queue_and_return_ready(self):
        self.client.force_authenticate(user=self.user1)
        response = self.client.post("/api/v1/holds/", {"book_id": self.book.id}, format="json")
        self.assertEqual(response.status_code, 201)
        hold_id = response.json()["id"]

        response = self.client.get("/api/v1/holds/mine/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]["queue_position"], 1)

        process_copy_returned(self.copy)
        hold = Hold.objects.get(id=hold_id)
        self.assertEqual(hold.status, Hold.Status.READY)
        self.assertIsNotNone(hold.pickup_deadline)
        notification = HoldNotification.objects.filter(
            hold=hold, event_type=HoldNotification.Event.READY
        ).first()
        self.assertIsNotNone(notification)
        self.assertEqual(notification.payload["book_id"], self.book.id)
        self.assertIsNotNone(notification.payload["pickup_deadline"])

    def test_duplicate_hold_prevented(self):
        self.client.force_authenticate(user=self.user1)
        response = self.client.post("/api/v1/holds/", {"book_id": self.book.id}, format="json")
        self.assertEqual(response.status_code, 201)
        response = self.client.post("/api/v1/holds/", {"book_id": self.book.id}, format="json")
        self.assertEqual(response.status_code, 409)

    def test_cancel_hold_updates_queue_positions(self):
        self.client.force_authenticate(user=self.user1)
        first = self.client.post("/api/v1/holds/", {"book_id": self.book.id}, format="json").json()
        self.client.force_authenticate(user=self.user2)
        self.client.post("/api/v1/holds/", {"book_id": self.book.id}, format="json")

        self.client.force_authenticate(user=self.user1)
        response = self.client.delete(f"/api/v1/holds/{first['id']}/")
        self.assertEqual(response.status_code, 204)

        self.client.force_authenticate(user=self.user2)
        response = self.client.get("/api/v1/holds/mine/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]["queue_position"], 1)

    def test_expiry_advances_queue(self):
        self.client.force_authenticate(user=self.user1)
        self.client.post("/api/v1/holds/", {"book_id": self.book.id}, format="json")
        self.client.force_authenticate(user=self.user2)
        self.client.post("/api/v1/holds/", {"book_id": self.book.id}, format="json")

        process_copy_returned(self.copy)
        first = Hold.objects.filter(user=self.user1).first()
        deadline = first.pickup_deadline
        expire_overdue_holds(now=deadline + timezone.timedelta(seconds=1))

        first.refresh_from_db()
        second = Hold.objects.filter(user=self.user2).first()
        self.assertEqual(first.status, Hold.Status.EXPIRED)
        self.assertEqual(second.status, Hold.Status.READY)
        self.assertIsNotNone(second.pickup_deadline)
        expired_note = HoldNotification.objects.filter(
            hold=first, event_type=HoldNotification.Event.EXPIRED
        ).first()
        ready_note = HoldNotification.objects.filter(
            hold=second, event_type=HoldNotification.Event.READY
        ).first()
        self.assertIsNotNone(expired_note)
        self.assertIsNotNone(ready_note)

    def test_notifications_are_idempotent(self):
        self.client.force_authenticate(user=self.user1)
        self.client.post("/api/v1/holds/", {"book_id": self.book.id}, format="json")
        process_copy_returned(self.copy)
        process_copy_returned(self.copy)

        hold = Hold.objects.get(user=self.user1)
        ready_notes = HoldNotification.objects.filter(
            hold=hold, event_type=HoldNotification.Event.READY
        )
        self.assertEqual(ready_notes.count(), 1)

        deadline = hold.pickup_deadline
        expire_overdue_holds(now=deadline + timezone.timedelta(seconds=1))
        expire_overdue_holds(now=deadline + timezone.timedelta(seconds=2))

        expired_notes = HoldNotification.objects.filter(
            hold=hold, event_type=HoldNotification.Event.EXPIRED
        )
        self.assertEqual(expired_notes.count(), 1)

    def test_permissions(self):
        response = self.client.post("/api/v1/holds/", {"book_id": self.book.id}, format="json")
        self.assertIn(response.status_code, [401, 403])

        self.client.force_authenticate(user=self.user1)
        response = self.client.get(f"/api/v1/holds/books/{self.book.id}/queue/")
        self.assertEqual(response.status_code, 403)

        self.client.force_authenticate(user=self.staff)
        response = self.client.get(f"/api/v1/holds/books/{self.book.id}/queue/")
        self.assertEqual(response.status_code, 200)
