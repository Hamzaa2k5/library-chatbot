from django.db import models
from django.contrib.auth.models import User
from catalog.models import BookCopy

class Loan(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="loans")
    copy = models.ForeignKey(BookCopy, on_delete=models.CASCADE, related_name="loans")
    borrowed_at = models.DateTimeField(auto_now_add=True)
    due_date = models.DateTimeField()
    returned_at = models.DateTimeField(blank=True, null=True)
    renewal_count = models.PositiveIntegerField(default=0)

    def __str__(self):
        return f"Loan {self.id} — {self.user.username} — {self.copy.barcode}"
