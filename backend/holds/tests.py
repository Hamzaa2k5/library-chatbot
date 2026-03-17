from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db.utils import OperationalError
from django.test import TestCase
from django.utils import timezone
from io import StringIO
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from rest_framework.test import APIClient

from catalog.models import AuditLog, Book, BookCopy, Branch, Shelf
from circulation.models import Loan
from .models import Hold, HoldNotification
from .services import expire_overdue_holds, process_copy_returned


class HoldApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user1 = get_user_model().objects.create_user(
            username="user1", password="pass", email="user1@example.com"
        )
        self.user2 = get_user_model().objects.create_user(
            username="user2", password="pass", email="user2@example.com"
        )
        self.staff = get_user_model().objects.create_user(
            username="staff", password="pass", is_staff=True, email="staff@example.com"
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

    def test_hold_rejected_when_copy_available(self):
        available_book = Book.objects.create(title="Available", author="Auth")
        BookCopy.objects.create(
            book=available_book,
            barcode="COPY-AVAILABLE",
            status=BookCopy.Status.ON_SHELF,
            branch=self.branch,
            shelf=self.shelf,
        )
        self.client.force_authenticate(user=self.user1)
        response = self.client.post(
            "/api/v1/holds/", {"book_id": available_book.id}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            Hold.objects.filter(user=self.user1, book=available_book).count(), 0
        )

    def test_hold_allowed_when_no_available_copies(self):
        loaned_book = Book.objects.create(title="Loaned", author="Auth")
        BookCopy.objects.create(
            book=loaned_book,
            barcode="COPY-LOANED",
            status=BookCopy.Status.LOANED,
            branch=self.branch,
            shelf=self.shelf,
        )
        self.client.force_authenticate(user=self.user1)
        response = self.client.post(
            "/api/v1/holds/", {"book_id": loaned_book.id}, format="json"
        )
        self.assertEqual(response.status_code, 201)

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

    @patch("holds.services.send_mail", return_value=1)
    def test_notification_delivery_status_is_sent(self, _mock_send):
        self.client.force_authenticate(user=self.user1)
        self.client.post("/api/v1/holds/", {"book_id": self.book.id}, format="json")
        process_copy_returned(self.copy)

        notification = HoldNotification.objects.filter(
            user=self.user1, event_type=HoldNotification.Event.READY
        ).first()
        self.assertIsNotNone(notification)
        self.assertEqual(notification.delivery_status, "SENT")
        self.assertIsNotNone(notification.delivered_at)

    @patch("holds.services.send_mail", side_effect=RuntimeError("smtp down"))
    def test_dispatch_hold_notifications_retries_failed(self, _mock_send):
        self.client.force_authenticate(user=self.user1)
        self.client.post("/api/v1/holds/", {"book_id": self.book.id}, format="json")
        process_copy_returned(self.copy)

        notification = HoldNotification.objects.filter(
            user=self.user1, event_type=HoldNotification.Event.READY
        ).first()
        self.assertEqual(notification.delivery_status, "FAILED")
        self.assertIsNone(notification.delivered_at)

        out = StringIO()
        call_command("dispatch_hold_notifications", stdout=out)
        self.assertIn("attempted=", out.getvalue())

    def test_permissions(self):
        response = self.client.post("/api/v1/holds/", {"book_id": self.book.id}, format="json")
        self.assertIn(response.status_code, [401, 403])

        self.client.force_authenticate(user=self.user1)
        response = self.client.get(f"/api/v1/holds/books/{self.book.id}/queue/")
        self.assertEqual(response.status_code, 403)

        self.client.force_authenticate(user=self.staff)
        response = self.client.get(f"/api/v1/holds/books/{self.book.id}/queue/")
        self.assertEqual(response.status_code, 200)

    def test_staff_can_skip_queued_hold(self):
        self.client.force_authenticate(user=self.user1)
        first = self.client.post("/api/v1/holds/", {"book_id": self.book.id}, format="json").json()
        self.client.force_authenticate(user=self.user2)
        self.client.post("/api/v1/holds/", {"book_id": self.book.id}, format="json")

        self.client.force_authenticate(user=self.staff)
        response = self.client.post(
            f"/api/v1/holds/{first['id']}/skip/",
            {"reason": "Patron unreachable"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        hold = Hold.objects.get(id=first["id"])
        self.assertEqual(hold.status, Hold.Status.SKIPPED)
        self.assertEqual(hold.staff_action_reason, "Patron unreachable")

        self.client.force_authenticate(user=self.user2)
        response = self.client.get("/api/v1/holds/mine/")
        self.assertEqual(response.json()[0]["queue_position"], 1)

    def test_staff_mark_uncollectable_promotes_next(self):
        self.client.force_authenticate(user=self.user1)
        self.client.post("/api/v1/holds/", {"book_id": self.book.id}, format="json")
        self.client.force_authenticate(user=self.user2)
        self.client.post("/api/v1/holds/", {"book_id": self.book.id}, format="json")

        process_copy_returned(self.copy)
        ready = Hold.objects.filter(user=self.user1).first()

        self.client.force_authenticate(user=self.staff)
        response = self.client.post(
            f"/api/v1/holds/{ready.id}/uncollectable/",
            {"reason": "Damaged copy"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        ready.refresh_from_db()
        self.assertEqual(ready.status, Hold.Status.UNCOLLECTABLE)
        self.assertEqual(ready.staff_action_reason, "Damaged copy")

        next_hold = Hold.objects.filter(user=self.user2).first()
        self.assertEqual(next_hold.status, Hold.Status.READY)
        self.assertIsNotNone(next_hold.pickup_deadline)
        ready_note = HoldNotification.objects.filter(
            hold=next_hold, event_type=HoldNotification.Event.READY
        )
        self.assertEqual(ready_note.count(), 1)

    def test_staff_actions_require_reason_and_staff(self):
        self.client.force_authenticate(user=self.user1)
        hold = self.client.post("/api/v1/holds/", {"book_id": self.book.id}, format="json").json()

        response = self.client.post(
            f"/api/v1/holds/{hold['id']}/skip/",
            {"reason": "Nope"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

        self.client.force_authenticate(user=self.staff)
        response = self.client.post(
            f"/api/v1/holds/{hold['id']}/skip/",
            {"reason": ""},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_skip_or_uncollectable_twice(self):
        self.client.force_authenticate(user=self.user1)
        hold = self.client.post("/api/v1/holds/", {"book_id": self.book.id}, format="json").json()

        self.client.force_authenticate(user=self.staff)
        response = self.client.post(
            f"/api/v1/holds/{hold['id']}/skip/",
            {"reason": "First"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        response = self.client.post(
            f"/api/v1/holds/{hold['id']}/skip/",
            {"reason": "Second"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_process_copy_returned_race_is_idempotent(self):
        self.client.force_authenticate(user=self.user1)
        self.client.post("/api/v1/holds/", {"book_id": self.book.id}, format="json")
        self.client.force_authenticate(user=self.user2)
        self.client.post("/api/v1/holds/", {"book_id": self.book.id}, format="json")

        errors = []

        def _worker():
            try:
                process_copy_returned(self.copy)
            except OperationalError as exc:
                # SQLite uses coarse table locks in tests; contention is acceptable here.
                errors.append(exc)

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(_worker), pool.submit(_worker)]
            for f in futures:
                f.result()

        process_copy_returned(self.copy)

        self.assertEqual(Hold.objects.filter(book=self.book, status=Hold.Status.READY).count(), 1)
        self.assertEqual(HoldNotification.objects.filter(event_type=HoldNotification.Event.READY).count(), 1)

    def test_expire_handles_already_collected_hold(self):
        self.client.force_authenticate(user=self.user1)
        self.client.post("/api/v1/holds/", {"book_id": self.book.id}, format="json")
        process_copy_returned(self.copy)
        ready = Hold.objects.get(user=self.user1, book=self.book)

        Loan.objects.create(
            user=self.user1,
            copy=self.copy,
            due_date=timezone.now() + timezone.timedelta(days=7),
            returned_at=None,
        )
        stats = expire_overdue_holds(now=ready.pickup_deadline + timezone.timedelta(seconds=1))
        ready.refresh_from_db()
        self.assertEqual(ready.status, Hold.Status.FULFILLED)
        self.assertEqual(stats["expired"], 0)

    def test_cancelled_ready_not_expired_again(self):
        self.client.force_authenticate(user=self.user1)
        first = self.client.post("/api/v1/holds/", {"book_id": self.book.id}, format="json").json()
        self.client.force_authenticate(user=self.user2)
        self.client.post("/api/v1/holds/", {"book_id": self.book.id}, format="json")
        process_copy_returned(self.copy)

        self.client.force_authenticate(user=self.user1)
        self.client.delete(f"/api/v1/holds/{first['id']}/")
        cancelled = Hold.objects.get(id=first["id"])
        self.assertEqual(cancelled.status, Hold.Status.CANCELLED)

        expire_overdue_holds(now=timezone.now() + timezone.timedelta(days=5))
        cancelled.refresh_from_db()
        self.assertEqual(cancelled.status, Hold.Status.CANCELLED)
        self.assertFalse(
            HoldNotification.objects.filter(
                hold=cancelled, event_type=HoldNotification.Event.EXPIRED
            ).exists()
        )

    def test_expire_holds_command_outputs_counts(self):
        self.client.force_authenticate(user=self.user1)
        self.client.post("/api/v1/holds/", {"book_id": self.book.id}, format="json")
        process_copy_returned(self.copy)
        ready = Hold.objects.get(user=self.user1, book=self.book)
        ready.pickup_deadline = timezone.now() - timezone.timedelta(minutes=1)
        ready.save(update_fields=["pickup_deadline"])

        out = StringIO()
        call_command("expire_holds", stdout=out)
        self.assertIn("expired=", out.getvalue())

    def test_expire_holds_command_surfaces_failures(self):
        with patch(
            "holds.management.commands.expire_holds.expire_overdue_holds",
            side_effect=RuntimeError("boom"),
        ):
            with self.assertRaises(CommandError):
                call_command("expire_holds")

    def test_skip_and_uncollectable_are_audited(self):
        self.client.force_authenticate(user=self.user1)
        hold = self.client.post("/api/v1/holds/", {"book_id": self.book.id}, format="json").json()

        self.client.force_authenticate(user=self.staff)
        self.client.post(
            f"/api/v1/holds/{hold['id']}/skip/",
            {"reason": "Inventory mismatch"},
            format="json",
        )
        self.assertTrue(
            AuditLog.objects.filter(target_model="Hold", reason="Inventory mismatch").exists()
        )

        self.client.force_authenticate(user=self.user1)
        self.client.post("/api/v1/holds/", {"book_id": self.book.id}, format="json")
        process_copy_returned(self.copy)
        ready = Hold.objects.filter(status=Hold.Status.READY).first()

        self.client.force_authenticate(user=self.staff)
        self.client.post(
            f"/api/v1/holds/{ready.id}/uncollectable/",
            {"reason": "Damaged at desk"},
            format="json",
        )
        self.assertTrue(
            AuditLog.objects.filter(target_model="Hold", reason="Damaged at desk").exists()
        )
