from rest_framework import serializers
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field

from .models import Book, BookCopy, Branch, LoanRule, Shelf, Subject


def _book_cover_url(isbn):
    token = (isbn or "").strip()
    if not token:
        return ""
    return f"https://covers.openlibrary.org/b/isbn/{token}-L.jpg"


class SubjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = Subject
        fields = ["id", "name"]


class BranchSerializer(serializers.ModelSerializer):
    class Meta:
        model = Branch
        fields = ["id", "name"]


class ShelfSerializer(serializers.ModelSerializer):
    branch = BranchSerializer(read_only=True)

    class Meta:
        model = Shelf
        fields = ["id", "branch", "code", "description", "range_start", "range_end"]


class LoanRuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = LoanRule
        fields = ["id", "name", "loan_period_days", "max_renewals", "notes"]


class BookCopySerializer(serializers.ModelSerializer):
    branch = BranchSerializer(read_only=True)
    shelf = ShelfSerializer(read_only=True)

    class Meta:
        model = BookCopy
        fields = [
            "id",
            "barcode",
            "status",
            "condition",
            "branch",
            "shelf",
            "created_at",
            "updated_at",
        ]


class BookCopyCreateUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = BookCopy
        fields = ["id", "book", "barcode", "status", "condition", "branch", "shelf"]
        read_only_fields = ["id"]


class BookListSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    title = serializers.CharField()
    author = serializers.CharField()
    year = serializers.IntegerField(allow_null=True)
    publication_date = serializers.DateField(allow_null=True)
    publisher = serializers.CharField(allow_blank=True)
    format = serializers.CharField(allow_blank=True)
    genre = serializers.CharField(allow_blank=True)
    isbn = serializers.CharField(allow_null=True, allow_blank=True)
    summary = serializers.CharField()
    author_description = serializers.CharField()
    ebook_pdf_url = serializers.CharField(allow_blank=True)
    ebook_read_url = serializers.CharField(allow_blank=True)
    cover_image_url = serializers.CharField()
    subjects = SubjectSerializer(many=True)
    availability_by_branch = serializers.DictField(child=serializers.DictField())
    why_this_result = serializers.DictField()

    def to_representation(self, instance):
        book = instance["book"]
        data = {
            "id": book.id,
            "title": book.title,
            "author": book.author,
            "year": book.year,
            "publication_date": book.publication_date,
            "publisher": book.publisher,
            "format": book.format,
            "genre": book.genre,
            "isbn": book.isbn,
            "summary": (book.summary or "")[:600],
            "author_description": (book.author_description or "")[:600],
            "ebook_pdf_url": book.ebook_pdf_url or "",
            "ebook_read_url": book.ebook_read_url or "",
            "cover_image_url": _book_cover_url(book.isbn),
            "subjects": SubjectSerializer(book.subjects.all(), many=True).data,
            "availability_by_branch": instance.get("availability_by_branch", {}),
            "why_this_result": instance.get("why_this_result", {}),
        }
        return data


class BookDetailSerializer(serializers.ModelSerializer):
    subjects = SubjectSerializer(many=True, read_only=True)
    loan_rule = LoanRuleSerializer(read_only=True)
    copies = BookCopySerializer(many=True, read_only=True)
    similar_titles = serializers.SerializerMethodField()
    cover_image_url = serializers.SerializerMethodField()

    class Meta:
        model = Book
        fields = [
            "id",
            "title",
            "author",
            "isbn",
            "publisher",
            "year",
            "publication_date",
            "format",
            "genre",
            "summary",
            "author_description",
            "ebook_pdf_url",
            "ebook_read_url",
            "cover_image_url",
            "call_number",
            "loan_rule",
            "subjects",
            "copies",
            "created_at",
            "updated_at",
            "similar_titles",
        ]

    @extend_schema_field(OpenApiTypes.OBJECT)
    def get_similar_titles(self, obj):
        items = self.context.get("similar_titles", [])
        return [
            {
                "id": item.id,
                "title": item.title,
                "author": item.author,
                "year": item.year,
            }
            for item in items
        ]

    @extend_schema_field(OpenApiTypes.URI)
    def get_cover_image_url(self, obj):
        return _book_cover_url(obj.isbn)


class BookCreateUpdateSerializer(serializers.ModelSerializer):
    subjects = serializers.ListField(
        child=serializers.CharField(), required=False, allow_empty=True
    )
    duplicate_action = serializers.CharField(write_only=True, required=False)
    copy = serializers.DictField(write_only=True, required=False)

    class Meta:
        model = Book
        fields = [
            "id",
            "title",
            "author",
            "isbn",
            "publisher",
            "year",
            "publication_date",
            "format",
            "genre",
            "summary",
            "author_description",
            "ebook_pdf_url",
            "ebook_read_url",
            "call_number",
            "loan_rule",
            "subjects",
            "duplicate_action",
            "copy",
        ]
        read_only_fields = ["id"]

    def _set_subjects(self, book, subjects):
        if subjects is None:
            return
        subject_objs = []
        for name in subjects:
            cleaned = name.strip()
            if not cleaned:
                continue
            subject, _ = Subject.objects.get_or_create(name=cleaned)
            subject_objs.append(subject)
        book.subjects.set(subject_objs)

    def create(self, validated_data):
        subjects = validated_data.pop("subjects", [])
        validated_data.pop("duplicate_action", None)
        validated_data.pop("copy", None)
        book = super().create(validated_data)
        self._set_subjects(book, subjects)
        return book

    def update(self, instance, validated_data):
        subjects = validated_data.pop("subjects", None)
        validated_data.pop("duplicate_action", None)
        validated_data.pop("copy", None)
        book = super().update(instance, validated_data)
        self._set_subjects(book, subjects)
        return book
