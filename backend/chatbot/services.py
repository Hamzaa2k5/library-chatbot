import re
from difflib import SequenceMatcher
from decimal import Decimal
from typing import Any, Dict, Iterable, List, Optional, Tuple

from django.db.models import Sum
from django.utils import timezone

from catalog.models import Book, BookCopy
from circulation.models import Loan
from circulation.services import renew_loan
from fines.models import Fine
from .retrieval import rank_books_semantic


FOLLOWUP_FIELDS = (
    "studentNumber",
    "loanId",
    "bookId",
    "bookTitle",
    "fineId",
    "amount",
    "lastBookTitle",
    "lastBookId",
)

MATCH_STOPWORDS = {
    "a",
    "an",
    "and",
    "as",
    "available",
    "availability",
    "book",
    "books",
    "by",
    "can",
    "could",
    "do",
    "else",
    "find",
    "for",
    "got",
    "have",
    "heard",
    "hey",
    "i",
    "in-stock",
    "in",
    "is",
    "it",
    "me",
    "my",
    "named",
    "of",
    "on",
    "please",
    "search",
    "shelf",
    "show",
    "something",
    "stock",
    "textbook",
    "textbooks",
    "that",
    "the",
    "this",
    "to",
    "u",
    "up",
    "what",
    "you",
}


def resolve_user_role(user) -> str:
    if not getattr(user, "is_authenticated", False):
        return "ANON"
    if getattr(user, "is_superuser", False):
        return "ADMIN"

    profile = getattr(user, "profile", None)
    if profile and getattr(profile, "role", ""):
        return str(profile.role)

    if getattr(user, "is_staff", False):
        return "LIBRARIAN"
    return "STUDENT"


def _sanitize_book_title_entity(value: Any) -> Optional[str]:
    candidate = str(value or "").strip()
    if not candidate:
        return None
    normalized = candidate.lower()
    if len(candidate) > 100:
        return None
    if re.match(r"^(is|are|do|can|what|which|show|find|search)\b", normalized):
        return None
    noisy_prompt_tokens = bool(
        re.search(
            r"\b(available|availability|in stock|on shelf|recommend|recommendation|"
            r"search|lookup|catalog|book|books|title|latest|new arrivals?)\b",
            normalized,
        )
    )
    meaningful_tokens = _tokenize_for_match(candidate)
    if noisy_prompt_tokens and len(meaningful_tokens) <= 2:
        return None
    return candidate


def merge_context_entities(
    entities: Dict[str, Any],
    context: Dict[str, Any],
    *,
    user_text: str = "",
    allowed_keys: Iterable[str] = FOLLOWUP_FIELDS,
) -> Dict[str, Any]:
    merged = dict(entities)
    allow_book_title_followup = _should_use_context_book_title(user_text)
    for key in allowed_keys:
        if key == "bookTitle" and not allow_book_title_followup:
            continue
        if merged.get(key) is None and context.get(key) is not None:
            merged[key] = context[key]
    if (
        merged.get("bookTitle") is None
        and context.get("lastBookTitle")
        and allow_book_title_followup
    ):
        merged["bookTitle"] = context["lastBookTitle"]
    merged["bookTitle"] = _sanitize_book_title_entity(merged.get("bookTitle"))
    return merged


def context_from_entities(
    current_context: Dict[str, Any],
    entities: Dict[str, Any],
    allowed_keys: Iterable[str] = FOLLOWUP_FIELDS,
) -> Dict[str, Any]:
    updated = dict(current_context or {})
    for key in allowed_keys:
        value = entities.get(key)
        if value is not None:
            updated[key] = value
    if entities.get("bookTitle"):
        updated["lastBookTitle"] = entities["bookTitle"]
    return updated


def _normalize_token(token: str) -> str:
    cleaned = token.lower().strip()
    if cleaned.endswith("s") and len(cleaned) > 4:
        cleaned = cleaned[:-1]
    return cleaned


def _tokenize_for_match(text: str) -> List[str]:
    raw_tokens = re.findall(r"[a-z0-9]+", (text or "").lower())
    tokens = []
    for raw in raw_tokens:
        token = _normalize_token(raw)
        if len(token) < 2:
            continue
        if token in MATCH_STOPWORDS:
            continue
        tokens.append(token)
    return tokens


def _normalize_for_match(text: str) -> str:
    return " ".join(_tokenize_for_match(text))


def _should_use_context_book_title(text: str) -> bool:
    normalized = str(text or "").strip().lower()
    if not normalized:
        return False
    # Explicit title/author mentions should not be replaced with context.
    if re.search(r"[\"']|(?:\bby\b|\bnamed\b|\bcalled\b)", normalized):
        return False
    # Follow-up style pronouns indicate "same book as before".
    if re.search(r"\b(it|that|this|that one|this one|that book|this book)\b", normalized):
        return True
    # If user asks for a fresh search/find query, avoid context carry-over.
    if re.search(r"\b(search|find|lookup|look up|catalog)\b", normalized):
        return False
    return False


def _extract_author_hint(text: str) -> Optional[str]:
    normalized = str(text or "").strip().lower()
    if not normalized:
        return None

    by_match = re.search(r"\bby\s+([a-z][a-z\s.'-]{2,80})", normalized)
    if by_match:
        candidate = by_match.group(1).strip()
        candidate = re.split(r"\b(?:please|thanks|thank you|can|could|would|find|search)\b", candidate)[0].strip()
        return candidate or None

    possessive_match = re.search(r"\b([a-z][a-z]+)\s+([a-z][a-z]+)'?s\b", normalized)
    if possessive_match:
        return f"{possessive_match.group(1)} {possessive_match.group(2)}"

    return None


def _score_book_candidate(query_text: str, author_hint: Optional[str], book: Book) -> Tuple[float, str]:
    query_norm = _normalize_for_match(query_text)
    title_norm = _normalize_for_match(book.title)
    author_norm = _normalize_for_match(book.author)
    genre_norm = _normalize_for_match(getattr(book, "genre", ""))
    summary_norm = _normalize_for_match((getattr(book, "summary", "") or "")[:240])
    combined_norm = " ".join(part for part in [title_norm, author_norm] if part)

    if not query_norm:
        return 0.0, "fuzzy"

    if query_norm == title_norm:
        return 0.99, "exact"
    if query_norm and title_norm and (query_norm in title_norm or title_norm in query_norm):
        base = 0.92 if query_norm in title_norm else 0.9
        return base, "contains"

    query_tokens = set(_tokenize_for_match(query_text))
    candidate_tokens = set(
        _tokenize_for_match(f"{book.title} {book.author} {genre_norm} {summary_norm}")
    )
    overlap = 0.0
    if query_tokens and candidate_tokens:
        overlap = len(query_tokens & candidate_tokens) / max(len(query_tokens), 1)

    seq_title = SequenceMatcher(None, query_norm, title_norm).ratio() if title_norm else 0.0
    seq_combined = SequenceMatcher(None, query_norm, combined_norm).ratio() if combined_norm else 0.0
    score = max(overlap, seq_title, seq_combined * 0.95)
    if author_hint:
        author_hint_norm = _normalize_for_match(author_hint)
        if author_hint_norm and author_hint_norm in author_norm:
            score += 0.12
    if query_tokens and candidate_tokens:
        coverage = len(query_tokens & candidate_tokens) / max(len(query_tokens), 1)
        if coverage >= 0.65:
            score += 0.06
    score = min(score, 0.98)
    return score, "fuzzy"


def _resolve_book_candidates(
    user_text: str,
    explicit_book_title: Optional[str] = None,
    *,
    min_score: float = 0.40,
) -> List[Dict[str, Any]]:
    query_text = str(explicit_book_title or user_text or "").strip()
    if not query_text:
        return []

    author_hint = _extract_author_hint(user_text)
    books = list(Book.objects.all().prefetch_related("copies", "subjects"))
    semantic_ranked = rank_books_semantic(
        query_text=query_text,
        books=books,
        top_k=max(24, len(books)),
        min_score=0.05,
    )
    semantic_by_id: Dict[int, float] = {
        int(item["book"].id): float(item["semantic_score"]) for item in semantic_ranked
    }

    ranked: List[Dict[str, Any]] = []
    for book in books:
        lexical_score, lexical_match_type = _score_book_candidate(query_text, author_hint, book)
        semantic_score = float(semantic_by_id.get(int(book.id), 0.0))

        if lexical_score > 0 and semantic_score > 0:
            score = min(0.99, (0.56 * lexical_score) + (0.44 * semantic_score) + 0.04)
        elif semantic_score > 0:
            score = semantic_score * 0.97
        else:
            score = lexical_score

        if author_hint and semantic_score >= 0.52:
            score = min(0.99, score + 0.03)

        match_type = lexical_match_type
        if semantic_score > lexical_score and semantic_score >= 0.45:
            match_type = "semantic"

        if score < min_score:
            continue
        ranked.append(
            {
                "book": book,
                "score": round(score, 3),
                "match_type": match_type,
                "lexical_score": round(lexical_score, 3),
                "semantic_score": round(semantic_score, 3),
            }
        )

    ranked.sort(key=lambda item: item["score"], reverse=True)
    return ranked[:8]


def infer_book_title_from_text(text: str) -> Optional[str]:
    normalized = str(text or "").strip().lower()
    if not normalized:
        return None

    catalog_signals = bool(
        re.search(r"\b(book|title|find|search|lookup|look up|available|about|named|called|by)\b", normalized)
    )
    if not catalog_signals:
        # Conservative semantic-only inference for descriptive prompts
        # (e.g. "illuminati conspiracy thriller"), while avoiding
        # operational/chat-only utterances.
        if re.search(
            r"\b(thanks|thank you|thx|ty|hello|hi|hey|open|close|hours?|time|renew|loan|fines?|account|status|help)\b",
            normalized,
        ):
            return None
        content_tokens = re.findall(r"[a-z0-9]+", normalized)
        if len(content_tokens) < 2:
            return None
        ranked_semantic = _resolve_book_candidates(
            user_text=text,
            explicit_book_title=None,
            min_score=0.56,
        )
        if not ranked_semantic:
            return None
        top = ranked_semantic[0]
        second_score = ranked_semantic[1]["score"] if len(ranked_semantic) > 1 else 0.0
        if top["score"] >= 0.62 and (top["score"] - second_score) >= 0.06:
            return top["book"].title
        return None

    ranked = _resolve_book_candidates(
        user_text=text,
        explicit_book_title=None,
        min_score=0.52,
    )
    if not ranked:
        return None

    top = ranked[0]
    second_score = ranked[1]["score"] if len(ranked) > 1 else 0.0
    if (top["score"] - second_score) < 0.07:
        return None
    return top["book"].title


def _serialize_book_search_item(match_item: Dict[str, Any]) -> Dict[str, Any]:
    book: Book = match_item["book"]
    return {
        "id": book.id,
        "title": book.title,
        "author": book.author,
        "isbn": book.isbn,
        "available_copies": book.copies.filter(status=BookCopy.Status.ON_SHELF).count(),
        "total_copies": book.copies.count(),
        "match_type": match_item["match_type"],
        "match_confidence": match_item["score"],
        "semantic_score": match_item.get("semantic_score"),
        "lexical_score": match_item.get("lexical_score"),
    }


def _serialize_book_details(match_item: Dict[str, Any]) -> Dict[str, Any]:
    book: Book = match_item["book"]
    summary = (book.summary or "").strip() or "No summary available yet."
    return {
        "id": book.id,
        "title": book.title,
        "author": book.author,
        "isbn": book.isbn,
        "year": book.year,
        "summary": summary[:500],
        "available_copies": book.copies.filter(status=BookCopy.Status.ON_SHELF).count(),
        "total_copies": book.copies.count(),
        "match_type": match_item["match_type"],
        "match_confidence": match_item["score"],
        "semantic_score": match_item.get("semantic_score"),
        "lexical_score": match_item.get("lexical_score"),
    }


def resolve_intent_with_rules(
    *,
    text: str,
    predicted_intent: str,
    fallback_used: bool,
    entities: Dict[str, Any],
    context: Optional[Dict[str, Any]] = None,
) -> str:
    normalized = str(text or "").strip().lower()
    if not normalized:
        return "fallback"
    context = context or {}
    topic_pattern = (
        r"(science|chemistry|physics|biology|math|mathematics|history|literature|ai|machine learning|"
        r"programming|software engineering|computer science|cybersecurity|network|database|security|psychology)"
    )

    # Courtesy and out-of-domain operational asks should override model drift.
    if re.search(r"\b(thanks|thank you|thx|ty|appreciate it)\b", normalized):
        return "courtesy_reply"

    asks_hours = bool(re.search(r"\b(open|close|closing|hours?|timings?|time)\b", normalized))
    asks_library_ops = bool(
        re.search(r"\b(library|today|tomorrow|weekend|sunday|saturday|friday)\b", normalized)
    )
    if asks_hours and asks_library_ops:
        return "help_faq"
    prior_intent = str(context.get("lastIntent") or "").strip()
    has_last_title = bool(context.get("lastBookTitle"))
    vague_followup = bool(
        re.search(
            r"\b(show me|show more|list (them|more)|give me more|more like this|what else|anything else)\b",
            normalized,
        )
    )
    if vague_followup:
        if re.search(rf"\b{topic_pattern}\b", normalized):
            return "recommendation_request"
        if prior_intent == "recommendation_request":
            return prior_intent
        if prior_intent in {"search_catalog", "check_availability_stock"}:
            return "search_catalog"
        if has_last_title:
            return "book_info_request"
        return "recommendation_request"

    if re.search(r"\b(latest|new)\s+(arrivals?|books?)\b", normalized):
        return "recommendation_request"

    if re.search(r"\b(what else|anything else)\b", normalized) and re.search(rf"\b{topic_pattern}\b", normalized):
        return "recommendation_request"

    has_search_keyword = bool(
        re.search(r"\b(find|search|lookup|look up|catalog|book)\b", normalized)
    )
    has_availability_keyword = bool(
        re.search(r"\b(available|availability|in stock|on shelf|do you have|have)\b", normalized)
    )
    if has_availability_keyword and not entities.get("bookTitle") and re.search(rf"\b{topic_pattern}\b", normalized):
        return "recommendation_request"

    if re.search(
        rf"\b{topic_pattern}\b.*\b(book|books|textbook|textbooks)\b",
        normalized,
    ):
        return "recommendation_request"

    if re.search(r"\b(recommend|suggest|recommendations?)\b", normalized):
        return "recommendation_request"

    # Topic-only short prompts should map to recommendations, not fallback.
    short_tokens = [token for token in re.findall(r"[a-z0-9]+", normalized) if token not in {"book", "books"}]
    topic_only = bool(
        len(short_tokens) <= 6
        and not has_search_keyword
        and not has_availability_keyword
        and re.search(rf"\b{topic_pattern}\b", normalized)
    )
    if topic_only:
        return "recommendation_request"

    if re.search(r"\b(hello|hi|hey|good morning|good afternoon|good evening)\b", normalized):
        if len(normalized.split()) <= 8:
            return "greeting"

    about_query = bool(
        re.search(r"\b(what\s+is|what's|whats|tell me|summary|about)\b", normalized)
        and re.search(r"\b(about|summary)\b", normalized)
    )
    if about_query:
        if entities.get("bookTitle") or has_last_title:
            return "book_info_request"
        if re.search(r"\b(it|that|this)\b", normalized) and has_last_title:
            return "book_info_request"

    if re.search(r"\b(renew|extend)\b", normalized):
        if entities.get("loanId") is not None or "loan" in normalized:
            return "renewal_request"

    if re.search(
        r"\b(account status|my loans?|my fines?|what do i owe|due dates?|loan status|fines status)\b",
        normalized,
    ):
        return "account_status"

    # Keep model output unless we had stronger deterministic heuristics above.
    if predicted_intent and predicted_intent != "fallback" and not fallback_used:
        return predicted_intent

    if entities.get("bookTitle"):
        if has_availability_keyword:
            return "check_availability_stock"
        if has_search_keyword:
            return "search_catalog"
        # If we got a book-like entity but the classifier fell back, prefer catalog search.
        return "search_catalog"

    if has_search_keyword and has_availability_keyword:
        return "check_availability_stock"
    if has_search_keyword:
        return "search_catalog"

    return "fallback"


def action_for_intent(intent: str, entities: Dict[str, Any]) -> Dict[str, Any]:
    if intent == "courtesy_reply":
        return {"name": "courtesy_reply", "missing": []}

    if intent == "greeting":
        return {"name": "greeting", "missing": []}

    if intent == "search_catalog":
        missing = [] if entities.get("bookTitle") else ["bookTitle"]
        return {"name": "search_catalog", "missing": missing}

    if intent == "recommendation_request":
        return {"name": "recommendation_request", "missing": []}

    if intent == "book_info_request":
        missing = [] if entities.get("bookTitle") else ["bookTitle"]
        return {"name": "book_info_request", "missing": missing}

    if intent == "check_availability_stock":
        missing = [] if entities.get("bookTitle") else ["bookTitle"]
        return {"name": "check_availability", "missing": missing}

    if intent == "book_update_request":
        missing = [] if entities.get("bookTitle") else ["bookTitle"]
        return {"name": "latest_edition_lookup", "missing": missing}

    if intent == "renewal_request":
        missing = [] if entities.get("loanId") else ["loanId"]
        return {"name": "renew_loan", "missing": missing}

    if intent == "account_status":
        return {"name": "account_status", "missing": []}

    if intent == "help_faq":
        return {"name": "help_faq", "missing": []}

    return {"name": "fallback", "missing": ["clarification"]}


def _is_vague_recommendation_prompt(text: str) -> bool:
    normalized = str(text or "").strip().lower()
    if not normalized:
        return True
    return bool(
        re.search(
            r"\b(show me|show more|list (them|more)|give me more|more|anything else|what else)\b",
            normalized,
        )
    )


def _policy_error_message(code: str) -> str:
    details = {
        "loan_not_found": "Loan not found for your account.",
        "loan_already_returned": "That loan is already returned.",
        "loan_overdue": "This loan is overdue and cannot be renewed.",
        "max_renewals_reached": "Maximum renewals reached for this loan.",
        "overdue_block": "Account has overdue loans; renewal blocked.",
        "borrowing_block": "Borrowing is currently blocked on this account.",
        "hold_queue_block": "Renewal blocked due to active hold queue.",
    }
    return details.get(code, "Request failed due to policy restrictions.")


def _catalog_search(*, book_title: str, user_text: str) -> Dict[str, Any]:
    query = (book_title or user_text or "").strip()
    if not query:
        return {"results": [], "query": query}

    matches = _resolve_book_candidates(user_text=user_text, explicit_book_title=book_title)
    if not matches:
        soft_matches = _resolve_book_candidates(
            user_text=user_text,
            explicit_book_title=book_title,
            min_score=0.24,
        )
        suggestions = []
        for item in soft_matches[:3]:
            if float(item.get("score") or 0.0) < 0.46:
                continue
            suggestions.append(
                {
                    "title": item["book"].title,
                    "author": item["book"].author,
                    "match_confidence": item["score"],
                }
            )
        return {
            "results": [],
            "suggestions": suggestions,
            "query": query,
            "low_confidence": True if not suggestions else False,
        }

    top_score = float(matches[0]["score"])
    explicit_title_present = bool((book_title or "").strip())
    if not explicit_title_present and top_score < 0.55:
        suggestions = []
        for item in matches[:3]:
            if float(item.get("score") or 0.0) < 0.50:
                continue
            suggestions.append(
                {
                    "title": item["book"].title,
                    "author": item["book"].author,
                    "match_confidence": item["score"],
                }
            )
        return {
            "results": [],
            "suggestions": suggestions,
            "query": query,
            "low_confidence": True,
        }

    floor = max(0.45, top_score - 0.18)
    filtered = [item for item in matches if item["score"] >= floor][:5]
    if not filtered:
        # Keep at least one candidate to avoid hard failures on broad topic queries.
        filtered = matches[:3]
    matches = filtered

    top = matches[0]
    return {
        "results": [_serialize_book_search_item(item) for item in matches],
        "matched_title": top["book"].title,
        "matched_book_id": top["book"].id,
        "match_type": top["match_type"],
        "match_confidence": top["score"],
        "query": query,
    }


def _book_info(*, user_text: str, book_title: str) -> Tuple[bool, Dict[str, Any], str]:
    matches = _resolve_book_candidates(user_text=user_text, explicit_book_title=book_title)
    if not matches:
        return False, {"error_code": "book_not_found"}, "I could not find a matching book title."

    if len(matches) > 1 and (matches[0]["score"] - matches[1]["score"]) < 0.08:
        options = [item["book"].title for item in matches[:3]]
        return (
            False,
            {
                "error_code": "ambiguous_match",
                "candidates": options,
                "next_step": "Please choose one of the suggested titles.",
            },
            "I found multiple close matches.",
        )

    top = matches[0]
    details = _serialize_book_details(top)
    return (
        True,
        {
            "book": details,
            "matched_title": details["title"],
            "matched_book_id": details["id"],
            "match_type": details["match_type"],
            "match_confidence": details["match_confidence"],
        },
        "",
    )


def _account_status(user) -> Dict[str, Any]:
    now = timezone.now()
    active_loans = Loan.objects.filter(user=user, returned_at__isnull=True).select_related("copy", "copy__book")
    loans = [
        {
            "loan_id": loan.id,
            "book_title": loan.copy.book.title,
            "due_date": loan.due_date.isoformat(),
            "is_overdue": loan.due_date < now,
            "renewal_count": loan.renewal_count,
        }
        for loan in active_loans
    ]
    unpaid_qs = Fine.objects.filter(user=user, paid=False, waived=False)
    unpaid_total = unpaid_qs.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    return {
        "active_loans_count": len(loans),
        "active_loans": loans,
        "unpaid_fines_count": unpaid_qs.count(),
        "unpaid_fines_total": str(unpaid_total),
    }


def execute_action(
    user,
    action: Dict[str, Any],
    entities: Dict[str, Any],
    *,
    user_text: str = "",
    context: Optional[Dict[str, Any]] = None,
) -> Tuple[bool, Dict[str, Any], str]:
    name = action["name"]

    if name == "greeting":
        return True, {"greeting": "hello"}, ""

    if name == "help_faq":
        return True, {"help_topics": ["availability", "renewal", "account_status"]}, ""

    if name == "courtesy_reply":
        return True, {"courtesy": "acknowledged"}, ""

    if action.get("missing"):
        return False, {"missing": action["missing"]}, "missing_fields"

    if name in {"check_availability", "latest_edition_lookup", "search_catalog"}:
        payload = _catalog_search(
            book_title=str(entities.get("bookTitle") or ""),
            user_text=user_text,
        )
        return True, payload, ""

    if name == "recommendation_request":
        context = context or {}
        query_for_recommendation = str(user_text or "").strip()
        if _is_vague_recommendation_prompt(query_for_recommendation):
            prior_query = str(context.get("lastRecommendationQuery") or "").strip()
            if prior_query:
                query_for_recommendation = prior_query

        suggestions_qs = Book.objects.all().prefetch_related("copies")
        ranked = _resolve_book_candidates(user_text=query_for_recommendation, explicit_book_title=None)
        suggestions = []
        if ranked:
            for item in ranked[:6]:
                book = item["book"]
                suggestions.append(
                    {
                        "id": book.id,
                        "title": book.title,
                        "author": book.author,
                        "available_copies": book.copies.filter(status=BookCopy.Status.ON_SHELF).count(),
                        "match_type": item["match_type"],
                        "match_confidence": item["score"],
                    }
                )
        else:
            suggestions_qs = suggestions_qs.order_by("-updated_at", "-created_at")[:6]
            for book in suggestions_qs:
                suggestions.append(
                    {
                        "id": book.id,
                        "title": book.title,
                        "author": book.author,
                        "available_copies": book.copies.filter(status=BookCopy.Status.ON_SHELF).count(),
                        "match_type": "latest",
                        "match_confidence": None,
                    }
                )
        return True, {"results": suggestions, "query_used": query_for_recommendation}, ""

    if name == "book_info_request":
        return _book_info(
            user_text=user_text,
            book_title=str(entities.get("bookTitle") or ""),
        )

    if name == "renew_loan":
        try:
            loan = renew_loan(loan_id=int(entities["loanId"]), patron=user, actor=user)
        except ValueError as exc:
            code = str(exc)
            return False, {"error_code": code}, _policy_error_message(code)
        return True, {
            "loan_id": loan.id,
            "due_date": loan.due_date.isoformat(),
            "renewal_count": loan.renewal_count,
        }, ""

    if name == "account_status":
        return True, _account_status(user), ""

    return False, {"error_code": "unsupported_intent"}, "I could not map that request to an action."


def _preview_titles(results: List[Dict[str, Any]], *, limit: int = 3) -> List[str]:
    preview: List[str] = []
    for item in results[:limit]:
        title = str(item.get("title") or "").strip()
        author = str(item.get("author") or "").strip()
        if title and author:
            preview.append(f"{title} by {author}")
        elif title:
            preview.append(title)
    return preview


def _preview_availability(results: List[Dict[str, Any]], *, limit: int = 3) -> List[str]:
    preview: List[str] = []
    for item in results[:limit]:
        title = str(item.get("title") or "").strip()
        available = item.get("available_copies")
        if not title:
            continue
        if available is None:
            preview.append(title)
        else:
            preview.append(f"{title} ({available} available)")
    return preview


def reply_for_result(
    *,
    intent: str,
    fallback_used: bool,
    action: Dict[str, Any],
    execution_ok: bool,
    action_data: Dict[str, Any],
    action_error: str,
) -> Tuple[str, bool, str]:
    if fallback_used or intent == "fallback":
        return (
            "I can help with availability, renewals, and account status. Tell me which one you need.",
            True,
            "Do you want availability, renewal, or account status?",
        )

    if action.get("missing"):
        missing = ", ".join(action["missing"])
        return (
            "I need one more detail to proceed.",
            True,
            f"Please provide: {missing}",
        )

    if not execution_ok:
        if action_data.get("error_code") == "ambiguous_match":
            options = action_data.get("candidates", [])
            if options:
                return (
                    "I found multiple close matches.",
                    True,
                    f"Did you mean: {', '.join(options)}?",
                )
        return (
            action_error or "I understood your request, but the action failed.",
            True,
            "Please verify the details and try again.",
        )

    name = action["name"]
    if name in {"check_availability", "latest_edition_lookup"}:
        results = action_data.get("results", [])
        count = len(results)
        if count == 0:
            query = str(action_data.get("query") or "").strip()
            suggestions = [item["title"] for item in action_data.get("suggestions", []) if item.get("title")]
            if suggestions:
                return (
                    "I could not find an exact availability match.",
                    True,
                    f"Did you mean: {', '.join(suggestions)}?",
                )
            if action_data.get("low_confidence"):
                label = f" for '{query}'" if query else ""
                return (
                    f"I could not find a strong title match{label}.",
                    True,
                    "Try an exact book title, or ask for recommendations on that topic.",
                )
        preview = _preview_availability(results)
        preview_text = f" Top matches: {'; '.join(preview)}." if preview else ""
        return (
            f"Found {count} matching title(s).{preview_text}",
            False,
            "",
        )
    if name == "search_catalog":
        results = action_data.get("results", [])
        count = len(results)
        if count == 0 and action_data.get("suggestions"):
            options = [item["title"] for item in action_data["suggestions"] if item.get("title")]
            if options:
                return (
                    "I did not find an exact title match.",
                    True,
                    f"Did you mean: {', '.join(options)}?",
                )
        preview = _preview_titles(results)
        preview_text = f" Top matches: {'; '.join(preview)}." if preview else ""
        return (
            f"I found {count} catalog match(es) for your search.{preview_text}",
            False,
            "",
        )
    if name == "recommendation_request":
        results = action_data.get("results", [])
        count = len(results)
        preview = _preview_titles(results)
        preview_text = f" Try these: {'; '.join(preview)}." if preview else ""
        return (
            f"I have {count} recommendation(s) ready for you.{preview_text}",
            False,
            "",
        )
    if name == "book_info_request":
        book_payload = action_data.get("book") or {}
        summary = str(book_payload.get("summary") or "").strip()
        if len(summary) > 260:
            summary = summary[:257] + "..."
        title = book_payload.get("title") or "the matched title"
        return (
            f"{title}: {summary}",
            False,
            "",
        )
    if name == "greeting":
        return (
            "Hi. I can help with search, availability, renewals, account status, and recommendations.",
            False,
            "",
        )
    if name == "courtesy_reply":
        return (
            "You are welcome. Ask me for availability, renewals, account status, or recommendations.",
            False,
            "",
        )
    if name == "renew_loan":
        due = action_data.get("due_date", "")
        return (
            f"Loan renewed successfully. New due date: {due}",
            False,
            "",
        )
    if name == "account_status":
        loan_count = action_data.get("active_loans_count", 0)
        fines_total = action_data.get("unpaid_fines_total", "0.00")
        return (
            f"You have {loan_count} active loan(s) and unpaid fines totaling {fines_total}.",
            False,
            "",
        )
    if name == "help_faq":
        return (
            "I can help with title availability, loan renewal, and account status checks. For opening hours, please check the library portal notice board.",
            False,
            "",
        )

    return (
        "Request processed.",
        False,
        "",
    )
