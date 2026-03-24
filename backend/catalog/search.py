import difflib
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from .models import AuditLog, Book, BookCopy


SEARCHABLE_FIELDS = ["title", "author", "summary", "genre", "publisher"]


def tokenize(text):
    return [token.lower() for token in re.findall(r"\w+", text or "")]


@dataclass
class SearchResults:
    hits: list
    facets: dict
    suggestions: list
    total: int


class SearchBackend:
    def search(self, params):
        raise NotImplementedError


class SQLiteSearchBackend(SearchBackend):
    def search(self, params):
        q = (params.get("q") or "").strip()
        title = (params.get("title") or "").strip()
        author = (params.get("author") or "").strip()
        subject = (params.get("subject") or "").strip()
        year = (params.get("year") or "").strip()
        format_value = (params.get("format") or "").strip()
        sort = (params.get("sort") or "relevance").strip()

        queryset = Book.objects.all().prefetch_related(
            "subjects", "copies__branch", "copies__shelf"
        )

        if title:
            queryset = queryset.filter(title__icontains=title)
        if author:
            queryset = queryset.filter(author__icontains=author)
        if subject:
            queryset = queryset.filter(subjects__name__icontains=subject)
        if year:
            try:
                queryset = queryset.filter(year=int(year))
            except ValueError:
                queryset = queryset.none()
        if format_value:
            queryset = queryset.filter(format__iexact=format_value)

        if q:
            q_filter = Q()
            for field in SEARCHABLE_FIELDS:
                q_filter |= Q(**{f"{field}__icontains": q})
            q_filter |= Q(subjects__name__icontains=q)
            queryset = queryset.filter(q_filter)

        queryset = queryset.distinct()
        books = list(queryset)

        tokens = tokenize(q)
        filter_terms = {
            "title": title,
            "author": author,
            "subject": subject,
            "year": year,
            "format": format_value,
        }
        scored_hits = []
        for book in books:
            score, why = self._score_book(book, tokens, q, filter_terms)
            scored_hits.append(
                {
                    "book": book,
                    "score": score,
                    "why_this_result": why,
                }
            )

        if sort == "title":
            scored_hits.sort(key=lambda hit: (hit["book"].title or "").lower())
        elif sort == "author":
            scored_hits.sort(key=lambda hit: (hit["book"].author or "").lower())
        elif sort == "year":
            scored_hits.sort(key=lambda hit: hit["book"].year or 0, reverse=True)
        elif sort == "newest":
            scored_hits.sort(key=lambda hit: hit["book"].created_at, reverse=True)
        elif sort == "trending":
            trending_scores = self._trending_scores()
            scored_hits.sort(
                key=lambda hit: trending_scores.get(hit["book"].id, 0), reverse=True
            )
        else:
            scored_hits.sort(key=lambda hit: hit["score"], reverse=True)

        facets = self._build_facets(books)
        suggestions = self._suggestions(books, q)
        return SearchResults(
            hits=scored_hits, facets=facets, suggestions=suggestions, total=len(scored_hits)
        )

    def _score_book(self, book, tokens, q, filter_terms):
        score = 0
        matched_fields = set()
        matched_terms = set()

        fields = {
            "title": book.title or "",
            "author": book.author or "",
            "summary": book.summary or "",
            "genre": book.genre or "",
            "publisher": book.publisher or "",
            "subject": " ".join(sub.name for sub in book.subjects.all()),
        }
        lowered = {key: value.lower() for key, value in fields.items()}

        if q:
            if q.lower() in lowered["title"]:
                score += 3
                matched_fields.add("title")
            if q.lower() in lowered["author"]:
                score += 2
                matched_fields.add("author")
            if q.lower() in lowered["summary"]:
                score += 1
                matched_fields.add("summary")
            if q.lower() in lowered["genre"]:
                score += 1
                matched_fields.add("genre")
            if q.lower() in lowered["publisher"]:
                score += 1
                matched_fields.add("publisher")
            if q.lower() in lowered["subject"]:
                score += 1
                matched_fields.add("subject")

        for term in tokens:
            if term in lowered["title"]:
                score += 3
                matched_fields.add("title")
                matched_terms.add(term)
            if term in lowered["author"]:
                score += 2
                matched_fields.add("author")
                matched_terms.add(term)
            if term in lowered["summary"]:
                score += 1
                matched_fields.add("summary")
                matched_terms.add(term)
            if term in lowered["genre"]:
                score += 1
                matched_fields.add("genre")
                matched_terms.add(term)
            if term in lowered["publisher"]:
                score += 1
                matched_fields.add("publisher")
                matched_terms.add(term)
            if term in lowered["subject"]:
                score += 1
                matched_fields.add("subject")
                matched_terms.add(term)

        if not q:
            for field, value in filter_terms.items():
                if value:
                    matched_fields.add(field)
                    matched_terms.add(str(value))

        why = {
            "matched_fields": sorted(matched_fields),
            "matched_terms": sorted(matched_terms or tokens),
        }
        return score, why

    def _build_facets(self, books):
        subject_counts = Counter()
        year_counts = Counter()
        format_counts = Counter()
        branch_counts = Counter()
        status_counts = Counter()

        for book in books:
            if book.year:
                year_counts[str(book.year)] += 1
            if book.format:
                format_counts[book.format] += 1
            for subject in book.subjects.all():
                subject_counts[subject.name] += 1
            for copy in book.copies.all():
                if copy.branch and copy.branch.name:
                    branch_counts[copy.branch.name] += 1
                status_counts[copy.status] += 1

        return {
            "subject": dict(subject_counts),
            "year": dict(year_counts),
            "format": dict(format_counts),
            "branch": dict(branch_counts),
            "availability_status": dict(status_counts),
        }

    def _suggestions(self, books, q):
        if books or not q:
            return []
        titles = list(Book.objects.values_list("title", flat=True))
        subjects = list(
            Book.objects.values_list("subjects__name", flat=True).distinct()
        )
        options = [title for title in titles if title] + [sub for sub in subjects if sub]
        return difflib.get_close_matches(q, options, n=5, cutoff=0.6)

    def _trending_scores(self):
        since = timezone.now() - timedelta(days=30)
        logs = AuditLog.objects.filter(
            target_model="BookCopy", timestamp__gte=since
        )
        counts = Counter()
        for log in logs:
            after = log.after or {}
            if after.get("status") == BookCopy.Status.LOANED:
                try:
                    copy_id = int(log.target_pk)
                except (TypeError, ValueError):
                    continue
                counts[copy_id] += 1

        trending = Counter()
        if counts:
            copies = BookCopy.objects.filter(id__in=counts.keys()).select_related("book")
            for copy in copies:
                trending[copy.book_id] += counts[copy.id]
        return trending


def get_search_backend():
    return SQLiteSearchBackend()
