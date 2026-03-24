from django.conf import settings
from django.db import models


class Subject(models.Model):
    name = models.CharField(max_length=100, unique=True)

    def __str__(self):
        return self.name


class Branch(models.Model):
    name = models.CharField(max_length=100, unique=True)

    def __str__(self):
        return self.name


class Shelf(models.Model):
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name="shelves")
    code = models.CharField(max_length=50)
    description = models.CharField(max_length=255, blank=True)
    range_start = models.CharField(max_length=50, blank=True)
    range_end = models.CharField(max_length=50, blank=True)

    def __str__(self):
        return f"{self.branch.name} - {self.code}"


class LoanRule(models.Model):
    name = models.CharField(max_length=100)
    loan_period_days = models.PositiveIntegerField()
    max_renewals = models.PositiveIntegerField(default=0)
    notes = models.TextField(blank=True)

    def __str__(self):
        return self.name


class Book(models.Model):
    title = models.CharField(max_length=255)
    author = models.CharField(max_length=255)
    isbn = models.CharField(max_length=20, blank=True, null=True)
    publisher = models.CharField(max_length=255, blank=True)
    year = models.IntegerField(blank=True, null=True)
    publication_date = models.DateField(blank=True, null=True)
    format = models.CharField(max_length=100, blank=True)
    genre = models.CharField(max_length=100, blank=True)
    summary = models.TextField(blank=True)
    author_description = models.TextField(blank=True)
    ebook_pdf_url = models.URLField(blank=True)
    ebook_read_url = models.URLField(blank=True)
    call_number = models.CharField(max_length=100, blank=True)
    loan_rule = models.ForeignKey(LoanRule, on_delete=models.SET_NULL, null=True, blank=True)
    subjects = models.ManyToManyField(Subject, related_name="books", blank=True)
    created_at = models.DateTimeField(auto_now_add=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    def __str__(self):
        return f"{self.title} - {self.author}"


class BookCopy(models.Model):
    class Status(models.TextChoices):
        ON_SHELF = "ON_SHELF", "On shelf"
        LOANED = "LOANED", "Loaned"
        IN_TRANSIT = "IN_TRANSIT", "In transit"
        LOST = "LOST", "Lost"
        REMOVED = "REMOVED", "Removed"

    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="copies")
    barcode = models.CharField(max_length=50, unique=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ON_SHELF)
    condition = models.CharField(max_length=100, blank=True)
    branch = models.ForeignKey(Branch, on_delete=models.SET_NULL, null=True, blank=True)
    shelf = models.ForeignKey(Shelf, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    def __str__(self):
        return f"{self.barcode} ({self.status})"


class AuditLog(models.Model):
    class Action(models.TextChoices):
        CREATE = "CREATE", "Create"
        UPDATE = "UPDATE", "Update"
        DELETE = "DELETE", "Delete"
        LINK_COPY = "LINK_COPY", "Link copy"
        REPLACE = "REPLACE", "Replace"

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    action = models.CharField(max_length=20, choices=Action.choices)
    target_model = models.CharField(max_length=100)
    target_pk = models.CharField(max_length=100)
    timestamp = models.DateTimeField(auto_now_add=True)
    before = models.JSONField(null=True, blank=True)
    after = models.JSONField(null=True, blank=True)
    reason = models.TextField(blank=True)

    def __str__(self):
        return f"{self.action} {self.target_model}:{self.target_pk}"
