from django.db import models
from django.contrib.auth.models import User
from catalog.models import Book

class Hold(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        CANCELLED = "CANCELLED", "Cancelled"
        FULFILLED = "FULFILLED", "Fulfilled"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="holds")
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="holds")
    created_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)

    def __str__(self):
        return f"Hold {self.id} — {self.user.username} — {self.book.title}"
