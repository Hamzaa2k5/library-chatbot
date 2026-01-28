from django.conf import settings
from django.db import models
from django.db.models import Q

from catalog.models import Book


class Hold(models.Model):
    class Status(models.TextChoices):
        QUEUED = "QUEUED", "Queued"
        READY = "READY", "Ready"
        CANCELLED = "CANCELLED", "Cancelled"
        EXPIRED = "EXPIRED", "Expired"
        FULFILLED = "FULFILLED", "Fulfilled"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="holds"
    )
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="holds")
    created_at = models.DateTimeField(auto_now_add=True)
    pickup_deadline = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.QUEUED
    )

    def __str__(self):
        return f"Hold {self.id} - {self.user} - {self.book}"

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "book"],
                condition=Q(status__in=[Status.QUEUED, Status.READY]),
                name="unique_active_hold_per_user_book",
            )
        ]
