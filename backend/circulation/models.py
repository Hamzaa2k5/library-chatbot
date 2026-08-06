from django.contrib.auth.models import User
from django.db import models

from catalog.models import BookCopy


class Loan(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="loans")
    copy = models.ForeignKey(BookCopy, on_delete=models.CASCADE, related_name="loans")
    borrowed_at = models.DateTimeField(auto_now_add=True)
    due_date = models.DateTimeField()
    returned_at = models.DateTimeField(blank=True, null=True)
    renewal_count = models.PositiveIntegerField(default=0)

    def __str__(self):
        return f"Loan {self.id} - {self.user.username} - {self.copy.barcode}"


class BorrowingBlock(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="borrowing_blocks")
    reason = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_borrowing_blocks",
    )
    cleared_at = models.DateTimeField(null=True, blank=True)
    cleared_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cleared_borrowing_blocks",
    )
    clear_reason = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user"],
                condition=models.Q(cleared_at__isnull=True),
                name="unique_active_borrowing_block_per_user",
            )
        ]

    def __str__(self):
        return f"BorrowingBlock {self.id} - {self.user.username}"
