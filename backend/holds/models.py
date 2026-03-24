from django.conf import settings
from django.db import models
from django.db.models import Q

from catalog.models import Book, BookCopy


class Hold(models.Model):
    class Status(models.TextChoices):
        QUEUED = "QUEUED", "Queued"
        READY = "READY", "Ready"
        CANCELLED = "CANCELLED", "Cancelled"
        EXPIRED = "EXPIRED", "Expired"
        SKIPPED = "SKIPPED", "Skipped"
        UNCOLLECTABLE = "UNCOLLECTABLE", "Uncollectable"
        FULFILLED = "FULFILLED", "Fulfilled"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="holds"
    )
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="holds")
    created_at = models.DateTimeField(auto_now_add=True)
    pickup_deadline = models.DateTimeField(null=True, blank=True)
    expired_at = models.DateTimeField(null=True, blank=True)
    terminal_reason = models.TextField(blank=True)
    reserved_copy = models.ForeignKey(
        BookCopy,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reserved_holds",
    )
    staff_action_reason = models.TextField(blank=True)
    staff_action_at = models.DateTimeField(null=True, blank=True)
    staff_action_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="staff_hold_actions",
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.QUEUED
    )

    def __str__(self):
        return f"Hold {self.id} - {self.user} - {self.book}"

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "book"],
                condition=Q(status__in=["QUEUED", "READY"]),
                name="unique_active_hold_per_user_book",
            )
        ]


class HoldNotification(models.Model):
    class Event(models.TextChoices):
        READY = "HOLD_READY", "Hold ready"
        EXPIRED = "HOLD_EXPIRED", "Hold expired"

    hold = models.ForeignKey(Hold, on_delete=models.CASCADE, related_name="notifications")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="hold_notifications"
    )
    event_type = models.CharField(max_length=20, choices=Event.choices)
    payload = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    delivery_status = models.CharField(max_length=20, default="PENDING")
    delivery_error = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["hold", "event_type"],
                name="unique_hold_notification_event",
            )
        ]
