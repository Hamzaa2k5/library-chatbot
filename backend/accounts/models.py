from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone

class Profile(models.Model):
    class Role(models.TextChoices):
        STUDENT = "STUDENT", "Student"
        LIBRARIAN = "LIBRARIAN", "Librarian"
        ADMIN = "ADMIN", "Admin"

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.STUDENT)
    avatar_file = models.FileField(upload_to="avatars/", blank=True, null=True)

    def __str__(self):
        return f"{self.user.username} ({self.role})"


class BorrowBlock(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="borrow_blocks")
    reason = models.TextField()
    set_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="issued_borrow_blocks"
    )
    starts_at = models.DateTimeField(default=timezone.now)
    ends_at = models.DateTimeField(null=True, blank=True)
    cleared_at = models.DateTimeField(null=True, blank=True)
    cleared_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="cleared_borrow_blocks"
    )
    cleared_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def is_active(self, now=None):
        current = now or timezone.now()
        if self.cleared_at is not None:
            return False
        if self.ends_at is None:
            return True
        return self.ends_at > current


class StudentAdminNote(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="admin_notes")
    created_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="created_student_admin_notes"
    )
    note = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"Note {self.id} for {self.user.username}"


class EventRegistration(models.Model):
    class Status(models.TextChoices):
        REGISTERED = "REGISTERED", "Registered"
        CANCELLED = "CANCELLED", "Cancelled"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="event_registrations")
    event_id = models.CharField(max_length=80)
    event_title = models.CharField(max_length=200)
    event_date = models.DateField(null=True, blank=True)
    event_location = models.CharField(max_length=180, blank=True)
    note = models.TextField(blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.REGISTERED)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["user", "event_id"], name="uniq_event_registration_per_user"),
        ]

    def __str__(self):
        return f"{self.user.username} -> {self.event_id} ({self.status})"


class SystemSetting(models.Model):
    library_name = models.CharField(max_length=120, default="LibManage")
    overdue_days_limit = models.PositiveIntegerField(default=14)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="updated_system_settings"
    )

    def __str__(self):
        return f"{self.library_name} ({self.overdue_days_limit} days)"
