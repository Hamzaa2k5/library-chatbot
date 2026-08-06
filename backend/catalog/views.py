import re
from collections import Counter, defaultdict
from datetime import timedelta

from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema, OpenApiParameter
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAdminUser, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .audit import audit_create, audit_delete, audit_link_copy, audit_replace, audit_update
from .isbn_provider import lookup_isbn
from .models import AuditLog, Book, BookCopy, Branch, Shelf
from .search import get_search_backend
from .serializers import (
    BookCopyCreateUpdateSerializer,
    BookCopySerializer,
    BookCreateUpdateSerializer,
    BookDetailSerializer,
    BookListSerializer,
    BranchSerializer,
    ShelfSerializer,
)


def _availability_by_branch(book):
    counts = defaultdict(lambda: {"on_shelf": 0, "loaned": 0, "in_transit": 0})
    for copy in book.copies.all():
        branch = copy.branch.name if copy.branch else "Unknown"
        if copy.status == BookCopy.Status.ON_SHELF:
            counts[branch]["on_shelf"] += 1
        elif copy.status == BookCopy.Status.LOANED:
            counts[branch]["loaned"] += 1
        elif copy.status == BookCopy.Status.IN_TRANSIT:
            counts[branch]["in_transit"] += 1
    return dict(counts)


def _paginate_list(items, page, page_size):
    total = len(items)
    start = (page - 1) * page_size
    end = start + page_size
    return items[start:end], total


def _parse_positive_int(value, default, max_value=None):
    try:
        value = int(value)
    except (TypeError, ValueError):
        return default
    if value < 1:
        return default
    if max_value and value > max_value:
        return max_value
    return value


def _error(message, details=None):
    payload = {"error": message}
    if details is not None:
        payload["details"] = details
    return payload


class BookViewSet(viewsets.ModelViewSet):
    queryset = Book.objects.all().prefetch_related("subjects", "copies__branch", "copies__shelf")

    def get_serializer_class(self):
        if self.action in ["create", "update", "partial_update"]:
            return BookCreateUpdateSerializer
        return BookDetailSerializer

    def get_permissions(self):
        if self.action in ["create", "update", "partial_update", "destroy", "create_copy"]:
            return [IsAuthenticated(), IsAdminUser()]
        return [AllowAny()]

    def retrieve(self, request, *args, **kwargs):
        book = self.get_object()
        similar_titles = self._similar_titles(book)
        serializer = BookDetailSerializer(book, context={"similar_titles": similar_titles})
        return Response(serializer.data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        isbn = serializer.validated_data.get("isbn")
        title = serializer.validated_data.get("title", "")
        author = serializer.validated_data.get("author", "")
        existing = None
        if isbn:
            existing = Book.objects.filter(isbn=isbn).first()
        if not existing and title and author:
            existing = Book.objects.filter(title__iexact=title, author__iexact=author).first()
        if existing:
            action = (request.data.get("duplicate_action") or "").strip().lower()
            if action == "replace":
                before = _snapshot_book(existing)
                update_data = serializer.validated_data.copy()
                update_data.pop("duplicate_action", None)
                update_data.pop("copy", None)
                update_serializer = BookCreateUpdateSerializer(existing, data=update_data)
                update_serializer.is_valid(raise_exception=True)
                book = update_serializer.save()
                audit_replace(book, actor=request.user, before=before)
                detail = BookDetailSerializer(book, context={"similar_titles": []})
                return Response(
                    {"action": "replace", "book": detail.data},
                    status=status.HTTP_200_OK,
                )
            if action == "link_copy":
                copy_data = request.data.get("copy") or {}
                if not isinstance(copy_data, dict):
                    return Response(_error("invalid_copy_payload"), status=status.HTTP_400_BAD_REQUEST)
                copy_data = copy_data.copy()
                copy_data["book"] = existing.id
                copy_serializer = BookCopyCreateUpdateSerializer(data=copy_data)
                copy_serializer.is_valid(raise_exception=True)
                copy = copy_serializer.save()
                audit_link_copy(copy, actor=request.user)
                return Response(
                    {
                        "action": "link_copy",
                        "book": BookDetailSerializer(existing, context={"similar_titles": []}).data,
                        "copy": BookCopySerializer(copy).data,
                    },
                    status=status.HTTP_201_CREATED,
                )
            return Response(
                {
                    "error": "duplicate",
                    "existing_book": {
                        "id": existing.id,
                        "title": existing.title,
                        "author": existing.author,
                        "isbn": existing.isbn,
                    },
                    "options": ["link_copy", "replace"],
                },
                status=status.HTTP_409_CONFLICT,
            )

        with transaction.atomic():
            book = serializer.save()
            audit_create(book, actor=request.user)

        detail = BookDetailSerializer(book, context={"similar_titles": []})
        return Response(detail.data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        book = self.get_object()
        before = _snapshot_book(book)
        response = super().update(request, *args, **kwargs)
        audit_update(book, actor=request.user, before=before)
        return response

    def destroy(self, request, *args, **kwargs):
        book = self.get_object()
        before = _snapshot_book(book)
        response = super().destroy(request, *args, **kwargs)
        audit_delete(book, actor=request.user, before=before)
        return response

    @action(detail=True, methods=["post"], url_path="copies")
    def create_copy(self, request, pk=None):
        book = self.get_object()
        data = request.data.copy()
        data["book"] = book.id
        serializer = BookCopyCreateUpdateSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        copy = serializer.save()
        audit_link_copy(copy, actor=request.user)
        return Response(BookCopySerializer(copy).data, status=status.HTTP_201_CREATED)

    def _similar_titles(self, book):
        subject_ids = book.subjects.values_list("id", flat=True)
        return (
            Book.objects.filter(Q(author=book.author) | Q(subjects__in=subject_ids))
            .exclude(id=book.id)
            .distinct()[:5]
        )


class BookCopyViewSet(mixins.RetrieveModelMixin, mixins.UpdateModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    queryset = BookCopy.objects.select_related("book", "branch", "shelf")
    serializer_class = BookCopyCreateUpdateSerializer
    permission_classes = [IsAuthenticated, IsAdminUser]
    http_method_names = ["patch", "put", "delete", "get", "head", "options"]

    def retrieve(self, request, *args, **kwargs):
        copy = self.get_object()
        return Response(BookCopySerializer(copy).data)

    def partial_update(self, request, *args, **kwargs):
        copy = self.get_object()
        before = _snapshot_copy(copy)
        serializer = self.get_serializer(copy, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        copy = serializer.save()
        audit_update(copy, actor=request.user, before=before)
        return Response(BookCopySerializer(copy).data)

    def update(self, request, *args, **kwargs):
        copy = self.get_object()
        before = _snapshot_copy(copy)
        serializer = self.get_serializer(copy, data=request.data)
        serializer.is_valid(raise_exception=True)
        copy = serializer.save()
        audit_update(copy, actor=request.user, before=before)
        return Response(BookCopySerializer(copy).data)

    def destroy(self, request, *args, **kwargs):
        copy = self.get_object()
        before = _snapshot_copy(copy)
        response = super().destroy(request, *args, **kwargs)
        audit_delete(copy, actor=request.user, before=before)
        return response


def _snapshot_book(book):
    return {
        "id": book.id,
        "title": book.title,
        "author": book.author,
        "isbn": book.isbn,
        "publisher": book.publisher,
        "year": book.year,
        "publication_date": book.publication_date.isoformat() if book.publication_date else None,
        "format": book.format,
        "genre": book.genre,
        "summary": book.summary,
        "author_description": book.author_description,
        "ebook_pdf_url": book.ebook_pdf_url,
        "ebook_read_url": book.ebook_read_url,
        "call_number": book.call_number,
        "loan_rule_id": book.loan_rule_id,
        "subjects": list(book.subjects.values_list("name", flat=True)),
    }


def _snapshot_copy(copy):
    return {
        "id": copy.id,
        "book_id": copy.book_id,
        "barcode": copy.barcode,
        "status": copy.status,
        "condition": copy.condition,
        "branch_id": copy.branch_id,
        "shelf_id": copy.shelf_id,
    }


class SearchView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        parameters=[
            OpenApiParameter(name="q", required=False, type=str),
            OpenApiParameter(name="title", required=False, type=str),
            OpenApiParameter(name="author", required=False, type=str),
            OpenApiParameter(name="subject", required=False, type=str),
            OpenApiParameter(name="year", required=False, type=str),
            OpenApiParameter(name="format", required=False, type=str),
            OpenApiParameter(name="sort", required=False, type=str),
            OpenApiParameter(name="page", required=False, type=int),
            OpenApiParameter(name="page_size", required=False, type=int),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request):
        backend = get_search_backend()
        results = backend.search(request.query_params)
        page = _parse_positive_int(request.query_params.get("page"), 1)
        page_size = _parse_positive_int(request.query_params.get("page_size"), 10, 500)

        hits = []
        for hit in results.hits:
            hit["availability_by_branch"] = _availability_by_branch(hit["book"])
            hits.append(hit)

        page_items, total = _paginate_list(hits, page, page_size)
        serializer = BookListSerializer(page_items, many=True)

        return Response(
            {
                "results": serializer.data,
                "facets": results.facets,
                "suggestions": results.suggestions,
                "meta": {"page": page, "page_size": page_size, "total": total},
            }
        )


class NewArrivalsView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        page = _parse_positive_int(request.query_params.get("page"), 1)
        page_size = _parse_positive_int(request.query_params.get("page_size"), 10, 500)
        books = list(
            Book.objects.all()
            .prefetch_related("subjects", "copies__branch", "copies__shelf")
            .order_by("-created_at")
        )
        hits = [
            {"book": book, "why_this_result": {}, "availability_by_branch": _availability_by_branch(book)}
            for book in books
        ]
        page_items, total = _paginate_list(hits, page, page_size)
        serializer = BookListSerializer(page_items, many=True)
        return Response(
            {
                "results": serializer.data,
                "meta": {"page": page, "page_size": page_size, "total": total},
            }
        )


class TrendingView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        page = _parse_positive_int(request.query_params.get("page"), 1)
        page_size = _parse_positive_int(request.query_params.get("page_size"), 10, 500)
        since = timezone.now() - timedelta(days=30)
        logs = AuditLog.objects.filter(
            target_model="BookCopy", timestamp__gte=since
        )
        counts = Counter()
        for log in logs:
            after = log.after or {}
            if after.get("status") == BookCopy.Status.LOANED:
                try:
                    counts[int(log.target_pk)] += 1
                except (TypeError, ValueError):
                    continue

        if counts:
            copies = BookCopy.objects.filter(id__in=counts.keys()).select_related("book")
            book_scores = Counter()
            for copy in copies:
                book_scores[copy.book_id] += counts[copy.id]
            books = (
                Book.objects.filter(id__in=book_scores.keys())
                .prefetch_related("subjects", "copies__branch", "copies__shelf")
                .order_by()
            )
            books = sorted(books, key=lambda b: book_scores.get(b.id, 0), reverse=True)
        else:
            books = list(
                Book.objects.annotate(copy_count=Count("copies"))
                .prefetch_related("subjects", "copies__branch", "copies__shelf")
                .order_by("-created_at", "-copy_count")
            )

        hits = [
            {"book": book, "why_this_result": {}, "availability_by_branch": _availability_by_branch(book)}
            for book in books
        ]
        page_items, total = _paginate_list(hits, page, page_size)
        serializer = BookListSerializer(page_items, many=True)
        return Response(
            {
                "results": serializer.data,
                "meta": {"page": page, "page_size": page_size, "total": total},
            }
        )


class ScanView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT})
    def get(self, request):
        code = (request.query_params.get("code") or "").strip()
        if not code:
            return Response(_error("missing_code"), status=status.HTTP_400_BAD_REQUEST)

        copy = BookCopy.objects.filter(barcode=code).select_related("book").first()
        if copy:
            book = copy.book
            book_data = BookDetailSerializer(book, context={"similar_titles": []}).data
            return Response(
                {
                    "type": "copy",
                    "book": book_data,
                    "copy": BookCopySerializer(copy).data,
                }
            )

        book = Book.objects.filter(isbn=code).first()
        if book:
            book_data = BookDetailSerializer(book, context={"similar_titles": []}).data
            return Response({"type": "isbn", "book": book_data})

        shelves = Shelf.objects.filter(code__iexact=code).select_related("branch")
        range_match = re.match(r"^(.+)-(.+)$", code)
        if not shelves and range_match:
            start, end = range_match.group(1).strip(), range_match.group(2).strip()
            shelves = Shelf.objects.filter(
                range_start__lte=end, range_end__gte=start
            ).select_related("branch")

        if shelves:
            shelves = list(shelves)
            branch = shelves[0].branch if shelves else None
            copies = BookCopy.objects.filter(shelf__in=shelves).select_related("book", "branch", "shelf")
            items = [
                {
                    "book": {
                        "id": copy.book.id,
                        "title": copy.book.title,
                        "author": copy.book.author,
                    },
                    "copy": BookCopySerializer(copy).data,
                }
                for copy in copies
            ]
            return Response(
                {
                    "type": "shelf_range",
                    "branch": BranchSerializer(branch).data if branch else None,
                    "shelves": ShelfSerializer(shelves, many=True).data,
                    "items": items,
                }
            )

        return Response(_error("not_found"), status=status.HTTP_404_NOT_FOUND)


class IsbnLookupView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT})
    def get(self, request):
        isbn = (request.query_params.get("isbn") or "").strip()
        if not isbn:
            return Response(_error("missing_isbn"), status=status.HTTP_400_BAD_REQUEST)
        data = lookup_isbn(isbn)
        if not data:
            return Response(_error("not_found"), status=status.HTTP_404_NOT_FOUND)
        return Response(data)
