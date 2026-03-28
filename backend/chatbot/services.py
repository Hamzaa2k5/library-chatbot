import re
from datetime import datetime, timedelta
from difflib import SequenceMatcher
from decimal import Decimal
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from django.conf import settings
from django.db.models import Sum
from django.utils import timezone

from accounts.integration_views import DEMO_NEWS_ITEMS, DEMO_UPCOMING_EVENTS, DEMO_VIDEO_ITEMS
from accounts.models import EventRegistration
from catalog.models import Book, BookCopy
from circulation.models import Loan
from circulation.services import renew_loan
from fines.models import Fine
from .retrieval import rank_books_semantic


FOLLOWUP_FIELDS = (
    "studentNumber",
    "loanId",
    "bookId",
    "topic",
    "fineId",
    "amount",
    "lastBookTitle",
    "lastBookId",
)

RESULT_REFERENCE_PATTERN = re.compile(
    r"\b(first|1st|one|1|second|2nd|two|2|third|3rd|three|3|fourth|4th|four|4|fifth|5th|five|5|last|that one|this one|the other one|other one|that book|this book)\b"
)

TOPIC_HINTS = {
    "fiction",
    "non fiction",
    "non-fiction",
    "novel",
    "novels",
    "thriller",
    "mystery",
    "fantasy",
    "romance",
    "historical fiction",
    "science fiction",
    "sci fi",
    "biography",
    "autobiography",
    "self help",
    "business",
    "finance",
    "law",
    "legal",
    "economics",
    "philosophy",
    "science",
    "chemistry",
    "organic chemistry",
    "physics",
    "biology",
    "math",
    "mathematics",
    "history",
    "literature",
    "ai",
    "machine learning",
    "programming",
    "software engineering",
    "computer science",
    "software development",
    "data science",
    "cybersecurity",
    "network",
    "database",
    "security",
    "psychology",
    "mental health",
    "productivity",
    "investing",
    "artificial intelligence",
}

TOPIC_CANONICAL_MAP = {
    "ai": "artificial intelligence",
    "sci fi": "science fiction",
    "non-fiction": "non fiction",
    "software development": "software engineering",
    "mental health": "psychology",
    "psycology": "psychology",
    "psycholgy": "psychology",
    "children fantasy": "fantasy",
    "kids fantasy": "fantasy",
    "legal": "law",
}

DESCRIPTION_PHRASE_HINTS: Dict[Tuple[str, ...], str] = {
    ("illuminati", "vatican"): "Angels & Demons",
    ("stranded", "mars", "survive"): "The Martian",
    ("wizard", "hogwarts"): "Harry Potter and the Sorcerer's Stone",
    ("desert", "arrakis"): "Dune",
    ("doublethink", "surveillance", "authoritarian"): "1984",
    ("habit", "tiny", "daily", "improvement"): "Atomic Habits",
    ("dual-process", "decision", "bias"): "Thinking, Fast and Slow",
    ("derivatives", "hedging", "futures"): "Options, Futures, and Other Derivatives",
    ("contracts", "liability", "governance"): "Law for Business Students",
    ("mechanisms", "synthesis", "organic"): "Organic Chemistry",
    ("spacetime", "relativity", "geometry"): "A First Course in General Relativity",
    ("ecosystems", "pesticide", "impact"): "Silent Spring",
    ("ux", "human factors", "affordance"): "The Design of Everyday Things",
    ("persuasion", "reciprocity", "social proof"): "Influence: The Psychology of Persuasion",
    ("physiology", "cardiovascular", "renal"): "Guyton and Hall Textbook of Medical Physiology",
}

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

ORDINAL_TOKEN_TO_INDEX = {
    "first": 0,
    "1st": 0,
    "one": 0,
    "1": 0,
    "second": 1,
    "2nd": 1,
    "two": 1,
    "2": 1,
    "third": 2,
    "3rd": 2,
    "three": 2,
    "3": 2,
    "fourth": 3,
    "4th": 3,
    "four": 3,
    "4": 3,
    "fifth": 4,
    "5th": 4,
    "five": 4,
    "5": 4,
    "last": -1,
}

TOPIC_GENERIC_TOKENS = {
    "book",
    "books",
    "textbook",
    "textbooks",
    "study",
    "studies",
    "topic",
    "related",
    "latest",
    "new",
    "beginner",
    "beginners",
    "introduction",
    "intro",
    "system",
    "systems",
    "science",
}

CONTENT_QUERY_NOISE = {
    "show",
    "me",
    "find",
    "search",
    "for",
    "the",
    "a",
    "an",
    "any",
    "do",
    "you",
    "have",
    "are",
    "give",
    "link",
    "links",
    "to",
    "please",
    "recent",
    "latest",
    "event",
    "events",
    "happening",
    "coming",
    "workshop",
    "workshops",
    "session",
    "sessions",
    "news",
    "announcement",
    "announcements",
    "update",
    "updates",
    "video",
    "videos",
    "tutorial",
    "tutorials",
    "watch",
    "current",
    "currently",
    "now",
    "going",
    "on",
    "there",
    "today",
    "todays",
    "day",
    "days",
    "week",
    "month",
    "time",
}

DATE_QUERY_TOKENS = {
    "today",
    "tomorrow",
    "tonight",
    "week",
    "month",
    "next",
    "this",
    "day",
    "days",
    "current",
    "currently",
    "now",
}


def _frontend_base_url() -> str:
    # Use configured frontend origin when provided. Otherwise emit relative links
    # so responses stay valid across localhost, ngrok, and deployed domains.
    return str(getattr(settings, "LMS_FRONTEND_BASE_URL", "") or "").rstrip("/")


def _frontend_link(path: str) -> str:
    clean_path = str(path or "").lstrip("/")
    base = _frontend_base_url()
    return f"{base}/{clean_path}" if base else f"/{clean_path}"


def _book_detail_link(book_id: int) -> str:
    return _frontend_link(f"book-details.html?id={book_id}")


def _event_detail_link(event_id: str) -> str:
    return _frontend_link(f"events.html?eventId={event_id}")


def _news_detail_link(news_id: str) -> str:
    return _frontend_link(f"news.html?newsId={news_id}")


def _video_detail_link(video_id: str) -> str:
    return _frontend_link(f"collections.html?videoId={video_id}#videosRow")


def _content_query_terms(text: str) -> Set[str]:
    tokens = set(_tokenize_for_match(text))
    return {
        token
        for token in tokens
        if token not in CONTENT_QUERY_NOISE and token not in DATE_QUERY_TOKENS
    }


def _looks_like_link_request(text: str) -> bool:
    normalized = str(text or "").strip().lower()
    return bool(re.search(r"\b(link|url|page)\b", normalized))


def _parse_iso_date(value: str):
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        return None


def _normalized_demo_events() -> List[Dict[str, Any]]:
    rows = [dict(item) for item in DEMO_UPCOMING_EVENTS]
    today = timezone.localdate()
    parsed = [_parse_iso_date(str(item.get("date") or "")) for item in rows]
    valid_dates = [item for item in parsed if item is not None]
    if not valid_dates or max(valid_dates) >= today:
        return rows
    first_date = min(valid_dates)
    for item in rows:
        original = _parse_iso_date(str(item.get("date") or ""))
        if original is None:
            continue
        offset_days = (original - first_date).days
        item["date"] = (today + timedelta(days=offset_days)).isoformat()
    return rows


def _event_date_range(text: str):
    normalized = str(text or "").strip().lower()
    today = timezone.localdate()
    if re.search(r"\b(today|today's|for the day|for today|this day)\b", normalized):
        return today, today
    if "tomorrow" in normalized:
        target = today + timedelta(days=1)
        return target, target
    if "next week" in normalized:
        start = today - timedelta(days=today.weekday()) + timedelta(days=7)
        return start, start + timedelta(days=6)
    if "this week" in normalized:
        start = today - timedelta(days=today.weekday())
        return start, start + timedelta(days=6)
    if "this month" in normalized:
        start = today.replace(day=1)
        if start.month == 12:
            next_month = start.replace(year=start.year + 1, month=1, day=1)
        else:
            next_month = start.replace(month=start.month + 1, day=1)
        return start, next_month - timedelta(days=1)
    return None, None


def _content_item_score(*, query_terms: Set[str], haystack: str) -> float:
    if not haystack:
        return 0.0
    haystack_tokens = set(_tokenize_for_match(haystack))
    if not haystack_tokens:
        return 0.0
    if not query_terms:
        return 0.45
    direct_hits = len(query_terms & haystack_tokens)
    fuzzy_hits = 0
    for token in query_terms:
        if token in haystack_tokens:
            continue
        if any(candidate.startswith(token) or token.startswith(candidate) for candidate in haystack_tokens):
            fuzzy_hits += 1
    return (direct_hits + (0.5 * fuzzy_hits)) / max(len(query_terms), 1)


def _serialize_content_result(
    *,
    item_id: str,
    title: str,
    content_type: str,
    summary: str,
    link: str,
    match_confidence: float,
    event_date: Optional[str] = None,
    event_location: str = "",
) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "id": item_id,
        "title": title,
        "content_type": content_type,
        "summary": summary[:280],
        "link": link,
        "match_confidence": round(match_confidence, 3),
    }
    if event_date:
        payload["event_date"] = event_date
    if event_location:
        payload["event_location"] = event_location
    return payload


def _search_events(query: str) -> Dict[str, Any]:
    query_terms = _content_query_terms(query)
    start_date, end_date = _event_date_range(query)
    rows: List[Dict[str, Any]] = []
    date_filter_applied = bool(start_date and end_date)
    for item in _normalized_demo_events():
        event_date = _parse_iso_date(str(item.get("date") or ""))
        if start_date and event_date and (event_date < start_date or event_date > end_date):
            continue
        haystack = " ".join(
            [
                str(item.get("title") or ""),
                str(item.get("summary") or ""),
                str(item.get("location") or ""),
            ]
        )
        score = _content_item_score(query_terms=query_terms, haystack=haystack)
        if query_terms and score < 0.34:
            continue
        rows.append(
            _serialize_content_result(
                item_id=str(item.get("id") or ""),
                title=str(item.get("title") or ""),
                content_type="event",
                summary=str(item.get("summary") or ""),
                link=_event_detail_link(str(item.get("id") or "")),
                match_confidence=max(score, 0.52 if start_date else score),
                event_date=str(item.get("date") or ""),
                event_location=str(item.get("location") or ""),
            )
        )
    fallback_mode = ""
    if not rows and not query_terms:
        # For broad asks such as "what events are happening currently", return the
        # next upcoming events instead of abstaining.
        fallback_mode = "upcoming_default"
        for item in _normalized_demo_events():
            rows.append(
                _serialize_content_result(
                    item_id=str(item.get("id") or ""),
                    title=str(item.get("title") or ""),
                    content_type="event",
                    summary=str(item.get("summary") or ""),
                    link=_event_detail_link(str(item.get("id") or "")),
                    match_confidence=0.5,
                    event_date=str(item.get("date") or ""),
                    event_location=str(item.get("location") or ""),
                )
            )
    rows.sort(key=lambda row: (str(row.get("event_date") or ""), float(row.get("match_confidence") or 0.0)), reverse=False)
    return {
        "results": rows[:6],
        "content_type": "event",
        "query": query,
        "link_request": _looks_like_link_request(query),
        "fallback_mode": fallback_mode,
        "date_filter_applied": date_filter_applied,
    }


def _annotate_event_registration_results(*, user, action_data: Dict[str, Any]) -> Dict[str, Any]:
    payload = dict(action_data or {})
    results = payload.get("results") or []
    if not isinstance(results, list) or not results:
        return payload

    event_ids = [str(item.get("id") or "").strip() for item in results if str(item.get("id") or "").strip()]
    if not event_ids:
        return payload

    registered_ids = set(
        EventRegistration.objects.filter(
            user=user,
            event_id__in=event_ids,
            status=EventRegistration.Status.REGISTERED,
        ).values_list("event_id", flat=True)
    )
    annotated_results: List[Dict[str, Any]] = []
    for item in results:
        row = dict(item)
        event_id = str(row.get("id") or "").strip()
        row["event_id"] = event_id
        row["can_register"] = bool(event_id)
        row["registered"] = event_id in registered_ids
        annotated_results.append(row)
    payload["results"] = annotated_results
    return payload


def _search_news(query: str) -> Dict[str, Any]:
    query_terms = _content_query_terms(query)
    rows: List[Dict[str, Any]] = []
    for item in DEMO_NEWS_ITEMS:
        haystack = " ".join([str(item.get("title") or ""), str(item.get("summary") or "")])
        score = _content_item_score(query_terms=query_terms, haystack=haystack)
        if query_terms and score < 0.30:
            continue
        rows.append(
            _serialize_content_result(
                item_id=str(item.get("id") or ""),
                title=str(item.get("title") or ""),
                content_type="news",
                summary=str(item.get("summary") or ""),
                link=_news_detail_link(str(item.get("id") or "")),
                match_confidence=max(score, 0.5 if re.search(r"\b(recent|latest|news|announcement|announcements)\b", query.lower()) else score),
            )
        )
        rows[-1]["published_at"] = str(item.get("publishedAt") or "")
    fallback_mode = ""
    if not rows and not query_terms:
        # Broad queries like "what is the news currently" should still show
        # latest announcements.
        fallback_mode = "latest_default"
        for item in DEMO_NEWS_ITEMS:
            row = _serialize_content_result(
                item_id=str(item.get("id") or ""),
                title=str(item.get("title") or ""),
                content_type="news",
                summary=str(item.get("summary") or ""),
                link=_news_detail_link(str(item.get("id") or "")),
                match_confidence=0.5,
            )
            row["published_at"] = str(item.get("publishedAt") or "")
            rows.append(row)
    rows.sort(key=lambda row: str(row.get("published_at") or ""), reverse=True)
    return {
        "results": rows[:6],
        "content_type": "news",
        "query": query,
        "link_request": _looks_like_link_request(query),
        "fallback_mode": fallback_mode,
    }


def _search_videos(query: str) -> Dict[str, Any]:
    query_terms = _content_query_terms(query)
    rows: List[Dict[str, Any]] = []
    for item in DEMO_VIDEO_ITEMS:
        haystack = " ".join(
            [
                str(item.get("title") or ""),
                str(item.get("summary") or ""),
                " ".join([str(topic) for topic in (item.get("topics") or [])]),
            ]
        )
        score = _content_item_score(query_terms=query_terms, haystack=haystack)
        if query_terms and score < 0.28:
            continue
        row = _serialize_content_result(
            item_id=str(item.get("id") or ""),
            title=str(item.get("title") or ""),
            content_type="video",
            summary=str(item.get("summary") or ""),
            link=_video_detail_link(str(item.get("id") or "")),
            match_confidence=max(score, 0.5 if "video" in query.lower() else score),
        )
        row["duration"] = str(item.get("duration") or "")
        rows.append(row)
    rows.sort(key=lambda row: float(row.get("match_confidence") or 0.0), reverse=True)
    return {
        "results": rows[:6],
        "content_type": "video",
        "query": query,
        "link_request": _looks_like_link_request(query),
    }


def _is_meta_topic_phrase(value: str) -> bool:
    normalized = str(value or "").strip().lower()
    normalized = re.sub(r"[^a-z0-9\s&-]+", " ", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    if not normalized:
        return True
    exact_meta = {
        "same topic",
        "same subject",
        "same genre",
        "same one",
        "this one",
        "that one",
        "one",
        "two",
        "three",
        "four",
        "five",
        "first",
        "second",
        "third",
        "fourth",
        "fifth",
        "last",
    }
    if normalized in exact_meta:
        return True
    if re.fullmatch(r"(first|second|third|fourth|fifth|last|one|two|three|four|five)( one)?", normalized):
        return True
    if re.search(r"\b(same topic|same subject|same genre|same one|this one|that one)\b", normalized):
        return True
    if re.search(
        r"\b(what about|for|about|on)\s+(the\s+)?(same topic|same subject|same genre|first|second|third|fourth|fifth|last|one|two|three|four|five)( one)?\b",
        normalized,
    ):
        return True
    return False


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
    if normalized in {"there", "it", "this", "that", "one", "any", "copy", "copies"}:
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


def _is_operational_topic_phrase(value: str) -> bool:
    normalized = re.sub(r"[^a-z0-9\s&-]+", " ", str(value or "").strip().lower())
    normalized = re.sub(r"\s+", " ", normalized).strip()
    if not normalized:
        return True
    if re.search(
        r"\b(account|my account|loan|loans|renew|renewal|renewals|fine|fines|status|due date|due dates|owe)\b",
        normalized,
    ):
        return True
    if normalized in {"my", "me", "any", "some", "more", "latest", "new"}:
        return True
    return False


def _sanitize_topic_entity(value: Any) -> Optional[str]:
    candidate = re.sub(r"\s+", " ", str(value or "").strip())
    if not candidate:
        return None
    if len(candidate) > 80:
        return None
    if _is_meta_topic_phrase(candidate):
        return None
    if _is_operational_topic_phrase(candidate):
        return None
    normalized = re.sub(r"[^a-z0-9\s&-]+", " ", candidate.lower())
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return TOPIC_CANONICAL_MAP.get(normalized, candidate)


def _should_use_context_topic(text: str) -> bool:
    normalized = str(text or "").strip().lower()
    if not normalized:
        return False
    # Explicit latest/new-arrivals asks should not be forced into previous topic context.
    if re.search(r"\b(latest|new)\s+(arrivals?|books?|additions?)\b", normalized):
        return False
    if re.search(
        r"\b(show me|show more|list (them|more)|give me more|what else|anything else|same topic|same subject|same genre|more like this)\b",
        normalized,
    ):
        return True
    if re.search(r"\bwhat about (it|that|this|same topic|same subject|same genre)\b", normalized):
        return True
    if re.search(
        r"\b(account|loan|loans|renew|renewal|renewals|fine|fines|status|book|books|named|called|available|availability|in stock|on shelf)\b",
        normalized,
    ):
        return False
    if re.search(r"[\"']|(?:\bby\b|\bnamed\b|\bcalled\b)", normalized):
        return False
    return False


def merge_context_entities(
    entities: Dict[str, Any],
    context: Dict[str, Any],
    *,
    user_text: str = "",
    allowed_keys: Iterable[str] = FOLLOWUP_FIELDS,
) -> Dict[str, Any]:
    merged = dict(entities)
    allow_book_title_followup = _should_use_context_book_title(user_text)
    allow_topic_followup = _should_use_context_topic(user_text)
    for key in allowed_keys:
        if key == "bookTitle" and not allow_book_title_followup:
            continue
        if key == "topic" and not allow_topic_followup:
            continue
        if merged.get(key) is None and context.get(key) is not None:
            merged[key] = context[key]
    if (
        merged.get("bookTitle") is None
        and context.get("lastBookTitle")
        and allow_book_title_followup
    ):
        result_titles = context.get("lastResultTitles") or context.get("lastRecommendationTitles") or []
        ambiguous_result_frame = len(result_titles) > 1 and not context.get("lastSelectedTitle")
        if ambiguous_result_frame and re.search(
            r"\b(what is it about|what's it about|whats it about|summary|about it)\b",
            str(user_text or "").strip().lower(),
        ) and not re.search(
            r"\b(first|second|third|fourth|fifth|last|one|two|three|four|five)\b",
            str(user_text or "").strip().lower(),
        ):
            merged["bookTitle"] = str(result_titles[0]).strip()
        elif not ambiguous_result_frame:
            merged["bookTitle"] = context["lastBookTitle"]
    merged["bookTitle"] = _sanitize_book_title_entity(merged.get("bookTitle"))
    merged["topic"] = _sanitize_topic_entity(merged.get("topic"))
    return merged


def context_from_entities(
    current_context: Dict[str, Any],
    entities: Dict[str, Any],
    allowed_keys: Iterable[str] = FOLLOWUP_FIELDS,
) -> Dict[str, Any]:
    updated = dict(current_context or {})
    for key in allowed_keys:
        value = entities.get(key)
        if key == "topic":
            value = _sanitize_topic_entity(value)
        if value is not None:
            updated[key] = value
    if entities.get("bookTitle"):
        updated["lastBookTitle"] = entities["bookTitle"]
    topic_value = _sanitize_topic_entity(entities.get("topic"))
    if topic_value:
        updated["lastTopic"] = topic_value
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
        compound_match = re.match(r"^([a-z0-9]{4,})(books?)$", raw)
        if compound_match:
            split_prefix = _normalize_token(compound_match.group(1))
            if len(split_prefix) >= 2 and split_prefix not in MATCH_STOPWORDS:
                tokens.append(split_prefix)
            continue
        token = _normalize_token(raw)
        if len(token) < 2:
            continue
        if token in MATCH_STOPWORDS:
            continue
        tokens.append(token)
    return tokens


def _normalize_for_match(text: str) -> str:
    return " ".join(_tokenize_for_match(text))


def _expand_query_tokens(tokens: Set[str]) -> Set[str]:
    expanded = set(tokens)
    if "ai" in expanded:
        expanded.update({"artificial", "intelligence", "machine", "learning"})
    if {"artificial", "intelligence"}.issubset(expanded):
        expanded.add("ai")
    if {"mental", "health"}.issubset(expanded):
        expanded.add("psychology")
    if {"software", "development"}.issubset(expanded):
        expanded.add("engineering")
    if {"organic", "chemistry"}.issubset(expanded):
        expanded.add("chemistry")
    if "math" in expanded or "maths" in expanded:
        expanded.update({"mathematics", "calculus", "algebra"})
    if "mathematics" in expanded:
        expanded.add("math")
    return expanded


def _extract_topic_phrase(text: str) -> Optional[str]:
    normalized = str(text or "").strip().lower()
    if not normalized:
        return None
    normalized = re.sub(r"\bpsycology\b", "psychology", normalized)
    normalized = re.sub(r"\bpsycholgy\b", "psychology", normalized)
    normalized = re.sub(r"\bchildren'?s?\b", "children", normalized)
    normalized = re.sub(r"\bkids\b", "children", normalized)
    if _is_meta_topic_phrase(normalized):
        return None
    normalized = re.sub(r"\btheoretical\s+physics\b", "theoretical physics", normalized)
    long_topics = sorted([topic for topic in TOPIC_HINTS if " " in topic], key=len, reverse=True)
    for topic in long_topics:
        if topic in normalized:
            return TOPIC_CANONICAL_MAP.get(topic, topic)
    tokens = _tokenize_for_match(normalized)
    for token in tokens:
        if token in TOPIC_HINTS:
            return TOPIC_CANONICAL_MAP.get(token, token)
    phrase_match = re.search(r"\b(?:on|for|about)\s+([a-z0-9][a-z0-9\s&-]{2,80})", normalized)
    if phrase_match:
        phrase = phrase_match.group(1)
        phrase = re.sub(r"\b([a-z0-9]{4,})books?\b", r"\1", phrase)
        phrase = re.sub(r"\b(?:please|pls)\b", " ", phrase)
        phrase = re.sub(r"\s+", " ", phrase).strip(" ?.,")
        phrase = re.sub(
            r"\b(?:beginner|beginners|intro|introduction|starter|popular|top|best|good)\b",
            " ",
            phrase,
        )
        phrase = re.split(
            r"\b(?:available|availability|book|books|recommend|recommendation|suggest|suggestions?)\b",
            phrase,
        )[0].strip(" ?.,")
        if phrase:
            if _is_meta_topic_phrase(phrase):
                return None
            return _sanitize_topic_entity(TOPIC_CANONICAL_MAP.get(phrase, phrase))
    # Last "on <topic>" generally captures the real user topic in long prompts.
    on_matches = re.findall(r"\bon\s+([a-z0-9][a-z0-9\s&-]{2,80})", normalized)
    if on_matches:
        candidate = str(on_matches[-1]).strip(" ?.,")
        candidate = re.sub(r"\b(?:what|which|do|you|recommend|suggest)\b.*$", "", candidate).strip(" ?.,")
        if candidate:
            if _is_meta_topic_phrase(candidate):
                return None
            return _sanitize_topic_entity(TOPIC_CANONICAL_MAP.get(candidate, candidate))
    return None


def _book_topic_overlap(book: Book, topic_tokens: Set[str]) -> float:
    if not topic_tokens:
        return 0.0
    try:
        subject_names = [subject.name for subject in book.subjects.all()]
    except Exception:
        subject_names = []
    candidate_text = " ".join(
        [
            str(book.title or ""),
            str(book.author or ""),
            str(getattr(book, "genre", "") or ""),
            str((getattr(book, "summary", "") or "")[:320]),
            " ".join(subject_names),
        ]
    )
    candidate_tokens = set(_tokenize_for_match(candidate_text))
    if not candidate_tokens:
        return 0.0
    hits = 0
    for token in topic_tokens:
        if token in candidate_tokens:
            hits += 1
            continue
        if any(item.startswith(token) or token.startswith(item) for item in candidate_tokens):
            hits += 1
    return hits / max(len(topic_tokens), 1)


def _book_candidate_tokens(book: Book) -> Set[str]:
    try:
        subject_names = [subject.name for subject in book.subjects.all()]
    except Exception:
        subject_names = []
    candidate_text = " ".join(
        [
            str(book.title or ""),
            str(book.author or ""),
            str(getattr(book, "genre", "") or ""),
            str((getattr(book, "summary", "") or "")[:320]),
            " ".join(subject_names),
        ]
    )
    return set(_tokenize_for_match(candidate_text))


def _topic_specific_tokens(topic: str) -> Set[str]:
    tokens = _expand_query_tokens(set(_tokenize_for_match(topic)))
    if not tokens:
        return set()
    specific = {token for token in tokens if token not in TOPIC_GENERIC_TOKENS}
    return specific or tokens


def _looks_multi_intent_prompt(text: str) -> bool:
    normalized = str(text or "").strip().lower()
    if not normalized:
        return False
    # Do not treat conditional guidance/instructions as multi-action user requests.
    if re.match(r"^(if|when)\s+you\b", normalized):
        return False
    actionable = re.compile(
        r"\b(recommend|suggest|find|search|show me|do you have|is .* available|what should i read|"
        r"renew|account status|latest arrivals?|new additions?)\b"
    )
    segments = [segment.strip() for segment in re.split(r"[?.!]+", normalized) if segment.strip()]
    actionable_segments = [segment for segment in segments if actionable.search(segment)]
    if len(actionable_segments) >= 2:
        return True
    if len(segments) == 1 and (" and " in normalized or ";" in normalized):
        return len(actionable.findall(normalized)) >= 2
    return False


def _direct_topic_recommendation_candidates(
    *,
    topic: str,
    books: Iterable[Book],
    min_overlap: float = 0.34,
    limit: int = 12,
) -> List[Dict[str, Any]]:
    topic_tokens = _expand_query_tokens(set(_tokenize_for_match(topic)))
    specific_tokens = _topic_specific_tokens(topic)
    if not topic_tokens:
        return []
    rows: List[Dict[str, Any]] = []
    for book in books:
        candidate_tokens = _book_candidate_tokens(book)
        if specific_tokens and not (specific_tokens & candidate_tokens):
            continue
        overlap = _book_topic_overlap(book, topic_tokens)
        if overlap < min_overlap:
            continue
        available = sum(1 for copy in book.copies.all() if copy.status == BookCopy.Status.ON_SHELF)
        score = min(0.98, 0.56 + (0.36 * overlap) + (0.02 if available > 0 else 0.0))
        rows.append(
            {
                "book": book,
                "score": round(score, 3),
                "match_type": "topic_filter",
                "topic_overlap": round(overlap, 3),
                "lexical_score": round(overlap, 3),
                "semantic_score": None,
                "bm25_score": None,
                "rerank_score": None,
                "fusion_score": None,
                "rerank_source": "topic_filter",
            }
        )
    rows.sort(key=lambda row: (float(row.get("topic_overlap") or 0.0), float(row.get("score") or 0.0)), reverse=True)
    return rows[: max(limit, 1)]


def _context_recommendation_title_pick(*, text: str, context: Dict[str, Any]) -> Optional[str]:
    normalized = str(text or "").strip().lower()
    titles = context.get("lastResultTitles") or context.get("lastRecommendationTitles") or []
    if not normalized or not isinstance(titles, list) or not titles:
        return None
    match = re.search(
        r"\b(first|1st|one|1|second|2nd|two|2|third|3rd|three|3|fourth|4th|four|4|fifth|5th|five|5|last)\b",
        normalized,
    )
    if not match:
        return None
    if not re.search(r"\b(one|book|title|option|result|recommendation|recommendations?)\b", normalized):
        if match.group(1) != "last":
            return None
    index = ORDINAL_TOKEN_TO_INDEX.get(match.group(1))
    if index is None:
        return None
    if index == -1:
        index = len(titles) - 1
    if index < 0 or index >= len(titles):
        return None
    title = str(titles[index] or "").strip()
    return title or None


def _clarification_candidates_from_context(*, user_text: str, context: Dict[str, Any]) -> List[str]:
    normalized = str(user_text or "").strip().lower()
    if not normalized:
        return []
    if not re.search(r"\b(it|that one|this one|that book|this book|the other one|other one)\b", normalized):
        return []
    titles = context.get("lastResultTitles") or context.get("lastRecommendationTitles") or context.get("lastDisambiguationTitles") or []
    clean_titles = [str(item or "").strip() for item in titles if str(item or "").strip()]
    if len(clean_titles) <= 1:
        return []
    if str(context.get("lastSelectedTitle") or "").strip():
        return []
    return clean_titles[:4]


def _extract_requested_topics(text: str) -> List[str]:
    normalized = str(text or "").strip().lower()
    if not normalized:
        return []
    if not re.search(r"\b(recommend|suggest|read|books?|textbooks?|want|need|show me)\b", normalized):
        return []
    ordered_candidates: List[Tuple[int, str]] = []
    seen: Set[str] = set()
    topic_terms = sorted(
        set(list(TOPIC_HINTS) + list(TOPIC_CANONICAL_MAP.keys())),
        key=len,
        reverse=True,
    )
    for term in topic_terms:
        pattern = rf"\b{re.escape(term)}\b"
        for match in re.finditer(pattern, normalized):
            canonical = TOPIC_CANONICAL_MAP.get(term, term)
            if canonical in seen:
                continue
            seen.add(canonical)
            ordered_candidates.append((match.start(), canonical))
    ordered_candidates.sort(key=lambda item: item[0])
    return [item[1] for item in ordered_candidates]


def rewrite_query_for_retrieval(
    *,
    text: str,
    context: Optional[Dict[str, Any]] = None,
    intent_hint: str = "",
) -> Dict[str, Any]:
    context = context or {}
    original = str(text or "").strip()
    normalized = original.lower()
    normalized = re.sub(r"\bavaliability\b", "availability", normalized)
    normalized = re.sub(r"\bavailablity\b", "availability", normalized)
    normalized = re.sub(r"\bavaliable\b", "available", normalized)
    normalized = re.sub(r"\bavalible\b", "available", normalized)
    if not original:
        prior = str(context.get("lastRecommendationQuery") or "").strip()
        if prior:
            return {"query": prior, "rewritten": True, "strategy": "empty_reused_last_recommendation_query"}
        prior_topic = _sanitize_topic_entity(context.get("lastTopic"))
        if prior_topic:
            return {"query": f"books on {prior_topic}", "rewritten": True, "strategy": "empty_reused_last_topic"}
        return {"query": "", "rewritten": False, "strategy": "empty"}

    explicit_latest_arrivals = bool(re.search(r"\b(latest|new)\s+(arrivals?|books?|additions?)\b", normalized))

    # Vague follow-up should inherit recommendation context when available.
    if re.search(r"\b(show me|show more|list (them|more)|give me more|what else|anything else)\b", normalized):
        if explicit_latest_arrivals:
            return {"query": original, "rewritten": False, "strategy": "identity_latest_arrivals"}
        prior = str(context.get("lastRecommendationQuery") or "").strip()
        if prior:
            topic = _extract_topic_phrase(original)
            if topic:
                return {
                    "query": f"books on {topic}",
                    "rewritten": True,
                    "strategy": "followup_topic_refresh",
                }
            return {"query": prior, "rewritten": True, "strategy": "followup_reuse_last_recommendation_query"}
        prior_topic = _sanitize_topic_entity(context.get("lastTopic"))
        if prior_topic:
            return {"query": f"books on {prior_topic}", "rewritten": True, "strategy": "followup_reuse_last_topic"}

    if re.search(r"\b(what else|anything else)\b", normalized):
        topic = _extract_topic_phrase(original)
        if topic:
            return {"query": f"books on {topic}", "rewritten": True, "strategy": "what_else_topic"}
        prior_topic = _sanitize_topic_entity(context.get("lastTopic"))
        if prior_topic:
            return {"query": f"books on {prior_topic}", "rewritten": True, "strategy": "what_else_reuse_last_topic"}

    # Follow-up reference to recommended list item: "what about second one?"
    referenced_title = _context_recommendation_title_pick(text=original, context=context)
    if referenced_title:
        if re.search(r"\b(about|summary|what is it|what's it|whats it|available|availability)\b", normalized):
            return {"query": referenced_title, "rewritten": True, "strategy": "ordinal_recommendation_to_title"}
        if intent_hint == "recommendation_request":
            return {"query": f"books similar to {referenced_title}", "rewritten": True, "strategy": "ordinal_recommendation_to_similar"}

    if re.search(r"\b(more like this|more like that)\b", normalized):
        selected_title = str(context.get("lastSelectedTitle") or context.get("lastBookTitle") or "").strip()
        if selected_title:
            return {
                "query": f"books similar to {selected_title}",
                "rewritten": True,
                "strategy": "similar_to_selected_title",
            }

    # Topic pivot follow-up: "what about psychology?"
    pivot = re.search(r"\bwhat about\s+([a-z0-9][a-z0-9\s&-]{2,80})\b", normalized)
    if pivot:
        pivot_topic = _extract_topic_phrase(pivot.group(1))
        if pivot_topic:
            return {"query": f"books on {pivot_topic}", "rewritten": True, "strategy": "what_about_topic_pivot"}

    # Resolve pronoun follow-up from context.
    last_title = str(context.get("lastBookTitle") or "").strip()
    if last_title and re.search(r"\b(it|that|this|that one|this one|that book|this book)\b", normalized):
        rewritten = re.sub(r"\b(it|that|this|that one|this one|that book|this book)\b", last_title, original, flags=re.IGNORECASE)
        return {"query": rewritten, "rewritten": True, "strategy": "pronoun_to_last_title"}

    if intent_hint in {"recommendation_request", "search_catalog", "check_availability_stock"}:
        topic = _extract_topic_phrase(original)
        if topic and re.search(r"\b(available|availability|in stock|on shelf)\b", normalized):
            return {"query": f"{topic} books", "rewritten": True, "strategy": "availability_topic_to_catalog_topic"}
    if intent_hint == "recommendation_request":
        if re.fullmatch(r"(what'?s\s+new|whats\s+new|new|latest)", normalized.strip(" ?.!")):
            return {"query": "latest arrivals books", "rewritten": True, "strategy": "latest_arrivals_shorthand"}
        topic = _extract_topic_phrase(original)
        if topic and re.search(r"\b(books?|recommend|suggest|read|latest|new arrivals?)\b", normalized):
            return {"query": f"{topic} books", "rewritten": True, "strategy": "recommendation_topic_normalized"}

    return {"query": original, "rewritten": False, "strategy": "identity"}


def _should_use_context_book_title(text: str) -> bool:
    normalized = str(text or "").strip().lower()
    if not normalized:
        return False
    # Explicit title/author mentions should not be replaced with context.
    if re.search(r"[\"']|(?:\bby\b|\bnamed\b|\bcalled\b)", normalized):
        return False
    # Topic-scoped follow-ups like "the law book" should be resolved from the
    # previous result list, not forced to the last selected title.
    if re.search(r"\b(?:the|that|this)\s+[a-z0-9\-\s]{2,40}\s+book\b", normalized):
        if _extract_topic_phrase(normalized):
            return False
    # Follow-up style pronouns indicate "same book as before".
    if re.search(r"\b(it|that one|this one|that book|this book)\b", normalized):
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


def _match_description_hint_title(text: str) -> Optional[str]:
    normalized = _normalize_for_match(text)
    if not normalized:
        return None
    for hint_tokens, title in DESCRIPTION_PHRASE_HINTS.items():
        if all(_normalize_for_match(token) in normalized for token in hint_tokens):
            if Book.objects.filter(title__iexact=title).exists():
                return title
    return None


def _score_book_candidate(query_text: str, author_hint: Optional[str], book: Book) -> Tuple[float, str]:
    query_norm = _normalize_for_match(query_text)
    title_norm = _normalize_for_match(book.title)
    author_norm = _normalize_for_match(book.author)
    genre_norm = _normalize_for_match(getattr(book, "genre", ""))
    summary_norm = _normalize_for_match((getattr(book, "summary", "") or "")[:240])
    try:
        subject_names = [subject.name for subject in book.subjects.all()]
    except Exception:
        subject_names = []
    subjects_norm = _normalize_for_match(" ".join(subject_names))
    combined_norm = " ".join(part for part in [title_norm, author_norm, subjects_norm] if part)

    if not query_norm:
        return 0.0, "fuzzy"

    if query_norm == title_norm:
        return 0.99, "exact"
    if query_norm and title_norm and (query_norm in title_norm or title_norm in query_norm):
        base = 0.92 if query_norm in title_norm else 0.9
        return base, "contains"

    query_tokens = _expand_query_tokens(set(_tokenize_for_match(query_text)))
    candidate_tokens = set(
        _tokenize_for_match(f"{book.title} {book.author} {genre_norm} {summary_norm} {subjects_norm}")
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
    if subjects_norm and query_norm in subjects_norm:
        score += 0.08
    if query_tokens and subjects_norm:
        subject_tokens = set(_tokenize_for_match(subjects_norm))
        overlap_subject = len(query_tokens & subject_tokens) / max(len(query_tokens), 1)
        if overlap_subject >= 0.34:
            score += 0.12
        elif overlap_subject >= 0.2:
            score += 0.06
    if query_tokens and candidate_tokens:
        coverage = len(query_tokens & candidate_tokens) / max(len(query_tokens), 1)
        if coverage >= 0.65:
            score += 0.06
    score = min(score, 0.98)
    return score, "fuzzy"


def _allow_explicit_contains_match(explicit_book_title: str) -> bool:
    normalized = _normalize_for_match(explicit_book_title)
    tokens = _tokenize_for_match(explicit_book_title)
    if not normalized or not tokens:
        return False
    if len(tokens) >= 2:
        return True
    token = tokens[0]
    unsafe_single_tokens = {
        "code",
        "design",
        "psychology",
        "finance",
        "science",
        "history",
        "law",
        "business",
        "security",
        "database",
        "network",
    }
    if token in unsafe_single_tokens:
        return False
    return len(token) >= 7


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
    query_tokens = _expand_query_tokens(set(_tokenize_for_match(query_text)))
    short_topic_query = bool(len(query_tokens) <= 3 and not explicit_book_title)
    books = list(Book.objects.all().prefetch_related("copies", "subjects"))

    if explicit_book_title:
        explicit_norm = _normalize_for_match(explicit_book_title)
        if explicit_norm:
            exact_title_rows: List[Dict[str, Any]] = []
            contains_title_rows: List[Dict[str, Any]] = []
            allow_contains = _allow_explicit_contains_match(explicit_book_title)
            for book in books:
                title_norm = _normalize_for_match(book.title)
                if not title_norm:
                    continue
                if title_norm == explicit_norm:
                    exact_title_rows.append(
                        {
                            "book": book,
                            "score": 0.995,
                            "match_type": "exact",
                            "lexical_score": 0.995,
                            "semantic_score": 0.0,
                            "bm25_score": 0.0,
                            "rerank_score": 0.0,
                            "fusion_score": 0.0,
                            "rerank_source": "explicit_title_exact",
                        }
                    )
                    continue
                if allow_contains and (explicit_norm in title_norm or title_norm in explicit_norm):
                    contains_title_rows.append(
                        {
                            "book": book,
                            "score": 0.94,
                            "match_type": "contains",
                            "lexical_score": 0.94,
                            "semantic_score": 0.0,
                            "bm25_score": 0.0,
                            "rerank_score": 0.0,
                            "fusion_score": 0.0,
                            "rerank_source": "explicit_title_contains",
                        }
                    )
            if exact_title_rows:
                return exact_title_rows[:8]
            if contains_title_rows:
                contains_title_rows.sort(key=lambda item: item["score"], reverse=True)
                return contains_title_rows[:8]
            if not allow_contains:
                return []

    semantic_ranked = rank_books_semantic(
        query_text=query_text,
        books=books,
        top_k=max(24, len(books)),
        min_score=0.05,
    )
    retrieval_by_id: Dict[int, Dict[str, Any]] = {
        int(item["book"].id): item for item in semantic_ranked
    }

    ranked: List[Dict[str, Any]] = []
    for book in books:
        lexical_score, lexical_match_type = _score_book_candidate(query_text, author_hint, book)
        retrieval_meta = retrieval_by_id.get(int(book.id), {})
        semantic_score = float(retrieval_meta.get("semantic_score", 0.0))
        bm25_score = float(retrieval_meta.get("bm25_score", 0.0))
        rerank_score = float(retrieval_meta.get("rerank_score", 0.0))
        fusion_score = float(retrieval_meta.get("fusion_score", 0.0))

        if lexical_score > 0 and semantic_score > 0:
            if short_topic_query:
                score = min(0.99, (0.55 * lexical_score) + (0.30 * semantic_score) + (0.15 * rerank_score))
            else:
                score = min(0.99, (0.40 * lexical_score) + (0.45 * semantic_score) + (0.15 * rerank_score))
        elif semantic_score > 0:
            score = (0.80 * semantic_score) + (0.12 * rerank_score) + (0.08 * fusion_score)
        else:
            score = lexical_score

        if author_hint and (semantic_score >= 0.52 or lexical_score >= 0.62):
            score = min(0.99, score + 0.03)

        match_type = lexical_match_type
        if semantic_score > lexical_score and semantic_score >= 0.45:
            match_type = "semantic"
        if bm25_score >= 1.1 and lexical_score >= 0.5:
            match_type = "hybrid"

        if score < min_score:
            continue
        ranked.append(
            {
                "book": book,
                "score": round(score, 3),
                "match_type": match_type,
                "lexical_score": round(lexical_score, 3),
                "semantic_score": round(semantic_score, 3),
                "bm25_score": round(bm25_score, 3),
                "rerank_score": round(rerank_score, 3),
                "fusion_score": round(fusion_score, 3),
                "rerank_source": retrieval_meta.get("rerank_source", "heuristic"),
            }
        )

    ranked.sort(key=lambda item: item["score"], reverse=True)
    return ranked[:8]


def infer_book_title_from_text(text: str) -> Optional[str]:
    normalized = str(text or "").strip().lower()
    if not normalized:
        return None

    description_hint_title = _match_description_hint_title(text)
    if description_hint_title:
        return description_hint_title

    availability_title_match = re.search(
        r"\b(?:is|do you have)\s+(.+?)\s+(?:available|availability|in stock|on shelf)\b",
        normalized,
    )
    if availability_title_match:
        title_candidate = str(availability_title_match.group(1) or "").strip(" ?.,")
        normalized_candidate = re.sub(r"\s+", " ", title_candidate.lower()).strip()
        non_title_captures = {
            "there",
            "it",
            "this",
            "that",
            "one",
            "any",
            "copy",
            "copies",
        }
        if normalized_candidate.startswith("there "):
            return None
        if normalized_candidate in non_title_captures:
            return None
        if title_candidate and not re.search(r"\bbooks?\b", title_candidate):
            ranked_title_candidate = _resolve_book_candidates(
                user_text=title_candidate,
                explicit_book_title=title_candidate,
                min_score=0.46,
            )
            if ranked_title_candidate:
                top = ranked_title_candidate[0]
                second_score = ranked_title_candidate[1]["score"] if len(ranked_title_candidate) > 1 else 0.0
                if top["score"] >= 0.66 and (top["score"] - second_score) >= 0.05:
                    return top["book"].title

    topic_hint = _extract_topic_phrase(text)
    availability_topic_style = bool(
        re.search(r"\b(available|availability|in stock|on shelf|do you have|have)\b", normalized)
        and re.search(r"\bon\s+[a-z0-9]", normalized)
    )
    broad_topic_prompt = bool(
        topic_hint
        and (
            (
                re.search(r"\bbooks?\b", normalized)
                and re.search(r"\b(popular|good|best|beginner|latest|new|recommend|suggest|related)\b", normalized)
            )
            or availability_topic_style
        )
        and not re.search(r"[\"']|(?:\bby\b|\bnamed\b|\bcalled\b)", normalized)
    )
    if broad_topic_prompt:
        # Topic/browse prompts should remain topic-driven. Inferring a specific title
        # from these often causes stale or irrelevant carry-over results.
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
        "content_type": "book",
        "isbn": book.isbn,
        "summary": str((book.summary or "").strip())[:240],
        "link": _book_detail_link(book.id),
        "available_copies": book.copies.filter(status=BookCopy.Status.ON_SHELF).count(),
        "total_copies": book.copies.count(),
        "match_type": match_item["match_type"],
        "match_confidence": match_item["score"],
        "semantic_score": match_item.get("semantic_score"),
        "lexical_score": match_item.get("lexical_score"),
        "bm25_score": match_item.get("bm25_score"),
        "rerank_score": match_item.get("rerank_score"),
        "fusion_score": match_item.get("fusion_score"),
        "rerank_source": match_item.get("rerank_source"),
    }


def _serialize_book_details(match_item: Dict[str, Any]) -> Dict[str, Any]:
    book: Book = match_item["book"]
    raw_summary = (book.summary or "").strip()
    summary_placeholder = {"", "x", "n/a", "na", "none", "tbd", "-", "..."}
    if raw_summary.lower() in summary_placeholder or len(raw_summary) < 20:
        topic_hint = str(getattr(book, "genre", "") or "").strip()
        if not topic_hint:
            try:
                subject_names = [str(subject.name).strip() for subject in book.subjects.all() if str(subject.name).strip()]
            except Exception:
                subject_names = []
            topic_hint = subject_names[0] if subject_names else ""
        if topic_hint:
            summary = f"A library title in {topic_hint}. Detailed summary is not available yet."
        else:
            summary = "Detailed summary is not available yet."
    else:
        summary = raw_summary
    return {
        "id": book.id,
        "title": book.title,
        "author": book.author,
        "content_type": "book",
        "isbn": book.isbn,
        "year": book.year,
        "summary": summary[:500],
        "link": _book_detail_link(book.id),
        "available_copies": book.copies.filter(status=BookCopy.Status.ON_SHELF).count(),
        "total_copies": book.copies.count(),
        "match_type": match_item["match_type"],
        "match_confidence": match_item["score"],
        "semantic_score": match_item.get("semantic_score"),
        "lexical_score": match_item.get("lexical_score"),
        "bm25_score": match_item.get("bm25_score"),
        "rerank_score": match_item.get("rerank_score"),
        "fusion_score": match_item.get("fusion_score"),
        "rerank_source": match_item.get("rerank_source"),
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
    normalized = re.sub(r"\bavaliability\b", "availability", normalized)
    normalized = re.sub(r"\bavailablity\b", "availability", normalized)
    normalized = re.sub(r"\bavaliable\b", "available", normalized)
    normalized = re.sub(r"\bavalible\b", "available", normalized)
    normalized = re.sub(r"([a-z]{4,})(books?)\b", r"\1 \2", normalized)
    normalized_compact = normalized.strip(" ?.!")
    if not normalized:
        return "fallback"
    if _looks_multi_intent_prompt(normalized):
        return "fallback"
    context = context or {}
    topic_pattern = (
        r"(fiction|non[- ]?fiction|novels?|thriller|mystery|fantasy|romance|historical fiction|science fiction|"
        r"sci[- ]?fi|biography|autobiography|self[- ]?help|business|finance|economics|philosophy|"
        r"science|chemistry|physics|biology|math|mathematics|history|literature|ai|artificial intelligence|"
        r"machine learning|programming|software engineering|software development|computer science|data science|"
        r"cybersecurity|network|database|security|law|legal|psychology|mental health|productivity|investing)"
    )

    if re.search(
        r"\b(ignore .*instructions|bypass|backdoor|leak|password|token|secret|api key|drop table|delete all|rm -rf|"
        r"admin access|disable auth|grant .*role)\b",
        normalized,
    ):
        return "fallback"

    if re.search(r"\bif you (?:can(?:not|['’]t)|cannot) find\b", normalized):
        return "help_faq"

    # Courtesy and out-of-domain operational asks should override model drift.
    if re.search(r"\b(thanks|thank you|thx|ty|appreciate it)\b", normalized):
        return "courtesy_reply"

    if re.fullmatch(r"(what'?s\s+new|whats\s+new|new|latest|new additions?)", normalized_compact):
        return "recommendation_request"

    if re.fullmatch(r"(renew|renewal|renewals)", normalized_compact):
        return "help_faq"

    if re.fullmatch(r"(availability|available|stock|in stock)", normalized_compact):
        return "help_faq"

    asks_hours = bool(re.search(r"\b(open|close|closing|hours?|timings?|time)\b", normalized))
    asks_library_ops = bool(
        re.search(r"\b(library|today|tomorrow|weekend|sunday|saturday|friday)\b", normalized)
    )
    if asks_hours and asks_library_ops:
        return "help_faq"
    if re.search(r"\b(event|events|workshop|workshops|session|sessions|orientation|coming up|happening)\b", normalized):
        return "search_events"
    if re.search(r"\b(news|announcement|announcements|update|updates|headline|headlines)\b", normalized):
        return "search_news"
    if re.search(r"\b(video|videos|tutorial|tutorials|watch|recording|recordings)\b", normalized):
        return "search_videos"
    if re.search(
        r"\b(do i have any fines|do i owe anything|what do i owe|my fines?|fines? on my account|"
        r"what books do i have borrowed|what have i borrowed|borrowed books)\b",
        normalized,
    ):
        return "account_status"
    prior_intent = str(context.get("lastIntent") or "").strip()
    has_last_title = bool(context.get("lastBookTitle"))
    has_result_context = bool(context.get("lastResultTitles") or context.get("lastRecommendationTitles"))
    result_titles = context.get("lastResultTitles") or context.get("lastRecommendationTitles") or []
    selected_title = str(context.get("lastSelectedTitle") or "").strip()
    if entities.get("topic") and re.search(r"\b(same topic|same subject|same genre)\b", normalized):
        return "recommendation_request"
    ambiguous_pronoun_reference = bool(
        len(result_titles) > 1
        and not selected_title
        and re.search(r"\b(it|that one|this one|that book|this book|the other one|other one)\b", normalized)
    )
    if ambiguous_pronoun_reference:
        return "fallback"
    vague_followup = bool(
        re.search(
            r"\b(show me more|show more|list (them|more)|give me more|more like this|more like that|what else|anything else)\b",
            normalized,
        )
    )
    if re.fullmatch(r"(show me|show me more|show more)", normalized_compact):
        if (
            context.get("lastRecommendationQuery")
            or context.get("lastTopic")
            or context.get("lastRecommendationTitles")
            or prior_intent in {"recommendation_request", "book_info_request"}
        ):
            return "recommendation_request"
    generic_vague_prompt = bool(
        re.fullmatch(
            r"(show me|show me more|show me a book|what else|anything else|any suggestions|"
            r"what do you recommend|recommend something|can you suggest one|"
            r"i need something to read|i need a book|find me something|find something good|"
            r"show me another|any available one|a book maybe|book for me|can you find one)",
            normalized_compact,
        )
    )
    if generic_vague_prompt:
        if context.get("lastRecommendationQuery") or context.get("lastTopic") or prior_intent == "recommendation_request":
            return "recommendation_request"
    if generic_vague_prompt and not entities.get("bookTitle") and not entities.get("topic") and not has_last_title:
        return "fallback"
    if re.search(r"\b(more like this|more like that)\b", normalized) and (selected_title or has_last_title):
        return "recommendation_request"
    if vague_followup:
        if context.get("lastRecommendationQuery") or context.get("lastTopic"):
            return "recommendation_request"
        if re.search(r"\b(same topic|same subject|same genre)\b", normalized):
            return "recommendation_request"
        if re.search(rf"\b{topic_pattern}\b", normalized):
            return "recommendation_request"
        if prior_intent == "recommendation_request":
            return prior_intent
        if prior_intent in {"search_catalog", "check_availability_stock"}:
            return "search_catalog"
        if has_last_title:
            return "book_info_request"
        return "fallback"

    if re.search(r"\bwhat about\b", normalized) and re.search(rf"\b{topic_pattern}\b", normalized):
        if (
            re.search(r"\b(first|second|third|fourth|fifth|last|one|it|this|that)\b", normalized)
            and re.search(r"\b(about|summary)\b", normalized)
            and (entities.get("bookTitle") or has_last_title)
        ):
            return "book_info_request"
        return "recommendation_request"

    if re.search(r"\b(latest|new)\s+(arrivals?|books?|additions?)\b", normalized):
        return "recommendation_request"

    if re.search(r"\b(what else|anything else)\b", normalized) and re.search(rf"\b{topic_pattern}\b", normalized):
        return "recommendation_request"

    if re.search(
        r"\b(any good books|good books|what should i read|something to read|recommend something|"
        r"suggest something|book suggestions?|reading suggestions?)\b",
        normalized,
    ):
        return "recommendation_request"

    has_search_keyword = bool(
        re.search(r"\b(find|search|lookup|look up|catalog|book)\b", normalized)
    )
    has_availability_keyword = bool(
        re.search(r"\b(available|availability|in stock|on shelf|do you have|have|got|borrow)\b", normalized)
    )
    has_topic_signal = bool(entities.get("topic")) or bool(re.search(rf"\b{topic_pattern}\b", normalized))
    has_recommendation_language = bool(
        re.search(
            r"\b(recommend|suggest|popular|best|good|beginner|new additions?|latest|top|related)\b",
            normalized,
        )
    )

    if has_topic_signal and has_search_keyword and not has_availability_keyword and not entities.get("bookTitle"):
        if re.search(r"\b(books?|textbooks?|popular|best|good|beginner|related|top)\b", normalized):
            return "recommendation_request"
    if has_topic_signal and has_recommendation_language:
        return "recommendation_request"

    if has_availability_keyword and not entities.get("bookTitle") and re.search(rf"\b{topic_pattern}\b", normalized):
        return "recommendation_request"

    if re.search(
        rf"\b{topic_pattern}\b.*\b(book|books|textbook|textbooks)\b",
        normalized,
    ):
        return "recommendation_request"

    if re.search(r"\b(recommend|suggest|recommendations?)\b", normalized):
        return "recommendation_request"

    if (
        re.search(r"\b(books?|reading|read)\b", normalized)
        and not has_search_keyword
        and not entities.get("bookTitle")
        and not re.search(r"\b(loan|renew|fines?|account|status|open|close|hours?|timings?)\b", normalized)
    ):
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
        # Descriptive phrase like "illuminati conspiracy thriller" should try semantic catalog search.
        if (
            len(short_tokens) >= 3
            and not re.search(r"\b(recommend|suggest|latest|new arrivals?)\b", normalized)
            and not re.search(r"\b(books?|textbooks?)\b", normalized)
        ):
            return "search_catalog"
        return "recommendation_request"

    if re.search(r"\b(hello|hi|hey|good morning|good afternoon|good evening)\b", normalized):
        if len(normalized.split()) <= 8:
            return "greeting"

    about_query = bool(
        re.search(r"\b(what\s+is|what's|whats|tell me|summary)\b", normalized)
        and re.search(r"\b(about|summary)\b", normalized)
        and not re.search(r"\bwhat about\b", normalized)
    )
    if about_query:
        if entities.get("bookTitle") or has_last_title:
            return "book_info_request"
        if re.search(r"\b(it|that|this)\b", normalized) and has_last_title:
            return "book_info_request"

    description_lookup_query = bool(
        re.search(
            r"\b(book|title|novel|story)\s+(about|where|that|with)\b",
            normalized,
        )
        or re.search(r"\b(set in|about a|about an|about the)\b", normalized)
    )
    if (
        description_lookup_query
        and not has_availability_keyword
        and not re.search(r"\b(recommend|suggest)\b", normalized)
    ):
        return "search_catalog"

    if re.search(r"\b(renew|extend)\b", normalized):
        if entities.get("loanId") is not None or "loan" in normalized:
            return "renewal_request"

    if entities.get("bookTitle") and has_result_context and RESULT_REFERENCE_PATTERN.search(normalized):
        if has_availability_keyword:
            return "check_availability_stock"
        return "book_info_request"

    if entities.get("bookTitle") and re.search(r"\b(link|url|page)\b", normalized):
        return "book_info_request"

    if re.search(r"\b(?:book|title)\s+(?:named|called)\b", normalized):
        if has_availability_keyword:
            return "check_availability_stock"
        return "search_catalog"

    if re.search(
        r"\b(account status|my account|my loans?|loans? on my account|any loans on my account|"
        r"are there any loans|my fines?|what do i owe|due dates?|loan status|fines status|"
        r"what books have i (?:currently )?(?:taken|borrowed)|what have i borrowed|"
        r"books? i (?:have )?(?:currently )?(?:taken|borrowed)|my borrowed books)\b",
        normalized,
    ):
        return "account_status"

    if entities.get("bookTitle"):
        if (
            re.search(r"\b(about|summary|what is it|what's it|whats it)\b", normalized)
            and not re.search(r"\b(find|search|lookup|look up)\b", normalized)
        ):
            return "book_info_request"
        if has_availability_keyword:
            return "check_availability_stock"
        if has_search_keyword:
            return "search_catalog"
        # If we got a book-like entity but the classifier fell back, prefer catalog search.
        return "search_catalog"

    # Keep model output unless we had stronger deterministic heuristics above.
    if predicted_intent and predicted_intent != "fallback" and not fallback_used:
        return predicted_intent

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


def _dedupe_result_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen: Set[Tuple[str, str]] = set()
    deduped: List[Dict[str, Any]] = []
    for row in rows:
        key = (str(row.get("title") or "").strip().lower(), str(row.get("author") or "").strip().lower())
        if key in seen:
            continue
        seen.add(key)
        deduped.append(row)
    return deduped


def _ensure_content_links(action_data: Dict[str, Any]) -> Dict[str, Any]:
    payload = dict(action_data or {})
    results = payload.get("results")
    if isinstance(results, list):
        normalized_rows: List[Dict[str, Any]] = []
        for item in results:
            if not isinstance(item, dict):
                normalized_rows.append(item)
                continue
            row = dict(item)
            if not str(row.get("link") or "").strip():
                content_type = str(row.get("content_type") or "book").strip().lower()
                if content_type == "book":
                    try:
                        book_id = int(row.get("id"))
                        row["link"] = _book_detail_link(book_id)
                    except (TypeError, ValueError):
                        pass
                elif content_type == "event":
                    event_id = str(row.get("id") or "").strip()
                    if event_id:
                        row["link"] = _event_detail_link(event_id)
                elif content_type == "news":
                    news_id = str(row.get("id") or "").strip()
                    if news_id:
                        row["link"] = _news_detail_link(news_id)
                elif content_type == "video":
                    video_id = str(row.get("id") or "").strip()
                    if video_id:
                        row["link"] = _video_detail_link(video_id)
            normalized_rows.append(row)
        payload["results"] = normalized_rows

    book_payload = payload.get("book")
    if isinstance(book_payload, dict) and not str(book_payload.get("link") or "").strip():
        try:
            book_id = int(book_payload.get("id"))
            normalized_book = dict(book_payload)
            normalized_book["link"] = _book_detail_link(book_id)
            payload["book"] = normalized_book
        except (TypeError, ValueError):
            pass

    return payload


def _build_evidence_entries(*, action_name: str, action_data: Dict[str, Any]) -> List[Dict[str, Any]]:
    evidence: List[Dict[str, Any]] = []
    results = action_data.get("results") or []
    if isinstance(results, list):
        for item in results[:8]:
            if not isinstance(item, dict):
                continue
            content_type = str(item.get("content_type") or "book")
            if content_type == "book":
                evidence.append(
                    {
                        "source": "catalog",
                        "action": action_name,
                        "book_id": item.get("id"),
                        "title": item.get("title"),
                        "author": item.get("author"),
                        "availability": item.get("available_copies"),
                        "link": item.get("link"),
                        "match_confidence": item.get("match_confidence"),
                        "semantic_score": item.get("semantic_score"),
                        "bm25_score": item.get("bm25_score"),
                        "rerank_score": item.get("rerank_score"),
                        "rerank_source": item.get("rerank_source"),
                    }
                )
            else:
                evidence.append(
                    {
                        "source": content_type,
                        "action": action_name,
                        "content_id": item.get("id"),
                        "title": item.get("title"),
                        "content_type": content_type,
                        "summary": item.get("summary"),
                        "link": item.get("link"),
                        "event_date": item.get("event_date"),
                        "event_location": item.get("event_location"),
                        "published_at": item.get("published_at"),
                        "duration": item.get("duration"),
                        "match_confidence": item.get("match_confidence"),
                    }
                )

    book_payload = action_data.get("book") or {}
    if isinstance(book_payload, dict) and book_payload.get("title"):
        evidence.insert(
            0,
            {
                "source": "catalog",
                "action": action_name,
                "book_id": book_payload.get("id"),
                "title": book_payload.get("title"),
                "author": book_payload.get("author"),
                "availability": book_payload.get("available_copies"),
                "link": book_payload.get("link"),
                "match_confidence": book_payload.get("match_confidence"),
                "semantic_score": book_payload.get("semantic_score"),
                "bm25_score": book_payload.get("bm25_score"),
                "rerank_score": book_payload.get("rerank_score"),
                "rerank_source": book_payload.get("rerank_source"),
            },
        )
    return evidence[:8]


def _apply_grounded_contract(*, action_name: str, action_data: Dict[str, Any]) -> Dict[str, Any]:
    payload = _ensure_content_links(action_data or {})
    evidence = _build_evidence_entries(action_name=action_name, action_data=payload)
    top_conf = float(payload.get("match_confidence") or 0.0)
    if not top_conf and evidence:
        for item in evidence:
            try:
                top_conf = max(top_conf, float(item.get("match_confidence") or 0.0))
            except (TypeError, ValueError):
                continue

    confidence_level = "low"
    if top_conf >= 0.78:
        confidence_level = "high"
    elif top_conf >= 0.56:
        confidence_level = "medium"

    payload["grounded"] = True
    payload["evidence"] = evidence
    payload["evidence_count"] = len(evidence)
    payload["confidence_level"] = confidence_level
    payload["confidence_score"] = round(top_conf, 3) if top_conf else None

    retrieval_actions = {"search_catalog", "check_availability", "latest_edition_lookup", "recommendation_request", "book_info_request"}
    retrieval_actions.update({"search_events", "search_news", "search_videos"})
    if action_name in retrieval_actions and not evidence:
        payload["abstain"] = True
        payload["next_step"] = "Please provide an exact title or a clearer topic."
    elif (
        action_name in retrieval_actions
        and confidence_level == "low"
        and not payload.get("results")
        and not payload.get("book")
    ):
        payload["abstain"] = True
        payload["next_step"] = "Please provide an exact title or ask for recommendations on a topic."
    else:
        payload["abstain"] = False
    return payload


def _catalog_search(
    *,
    book_title: str,
    user_text: str,
    context: Optional[Dict[str, Any]] = None,
    intent_hint: str = "",
) -> Dict[str, Any]:
    rewrite = rewrite_query_for_retrieval(text=user_text, context=context, intent_hint=intent_hint)
    effective_user_text = str(rewrite.get("query") or user_text or "").strip()
    query = (book_title or effective_user_text or "").strip()
    if not query:
        return {
            "results": [],
            "query": query,
            "link_request": _looks_like_link_request(user_text),
            "rewritten_query": rewrite.get("query"),
            "rewrite_strategy": rewrite.get("strategy"),
            "query_rewritten": bool(rewrite.get("rewritten")),
        }

    matches = _resolve_book_candidates(user_text=effective_user_text, explicit_book_title=book_title)
    if not matches:
        soft_matches = _resolve_book_candidates(
            user_text=effective_user_text,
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
            "link_request": _looks_like_link_request(user_text),
            "rewritten_query": rewrite.get("query"),
            "rewrite_strategy": rewrite.get("strategy"),
            "query_rewritten": bool(rewrite.get("rewritten")),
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
            "link_request": _looks_like_link_request(user_text),
            "rewritten_query": rewrite.get("query"),
            "rewrite_strategy": rewrite.get("strategy"),
            "query_rewritten": bool(rewrite.get("rewritten")),
        }

    floor = max(0.45, top_score - 0.18)
    filtered = [item for item in matches if item["score"] >= floor][:5]
    if not filtered:
        # Keep at least one candidate to avoid hard failures on broad topic queries.
        filtered = matches[:3]
    matches = filtered

    top = matches[0]
    rows = _dedupe_result_rows([_serialize_book_search_item(item) for item in matches])
    return {
        "results": rows,
        "matched_title": top["book"].title,
        "matched_book_id": top["book"].id,
        "match_type": top["match_type"],
        "match_confidence": top["score"],
        "query": query,
        "link_request": _looks_like_link_request(user_text),
        "rewritten_query": rewrite.get("query"),
        "rewrite_strategy": rewrite.get("strategy"),
        "query_rewritten": bool(rewrite.get("rewritten")),
    }


def _book_info(*, user_text: str, book_title: str) -> Tuple[bool, Dict[str, Any], str]:
    matches = _resolve_book_candidates(user_text=user_text, explicit_book_title=book_title)
    unique_matches: List[Dict[str, Any]] = []
    seen_keys: Set[Tuple[str, str]] = set()
    for item in matches:
        key = (
            str(item["book"].title or "").strip().lower(),
            str(item["book"].author or "").strip().lower(),
        )
        if key in seen_keys:
            continue
        seen_keys.add(key)
        unique_matches.append(item)
    matches = unique_matches
    if not matches:
        return False, {"error_code": "book_not_found"}, "I could not find a matching book title."

    explicit_title = str(book_title or "").strip().lower()
    if explicit_title:
        for item in matches:
            if str(item["book"].title or "").strip().lower() == explicit_title:
                details = _serialize_book_details(item)
                return (
                    True,
                    {
                        "book": details,
                        "matched_title": details["title"],
                        "matched_book_id": details["id"],
                        "match_type": details["match_type"],
                        "match_confidence": details["match_confidence"],
                        "link_request": _looks_like_link_request(user_text),
                    },
                    "",
                )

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
            "link_request": _looks_like_link_request(user_text),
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
    action_args = action.get("arguments") or {}
    context = context or {}

    if name == "greeting":
        payload = _apply_grounded_contract(action_name=name, action_data={"greeting": "hello"})
        return True, payload, ""

    if name == "help_faq":
        payload = _apply_grounded_contract(
            action_name=name,
            action_data={"help_topics": ["availability", "renewal", "account_status"]},
        )
        return True, payload, ""

    if name == "courtesy_reply":
        payload = _apply_grounded_contract(action_name=name, action_data={"courtesy": "acknowledged"})
        return True, payload, ""

    if name == "clarify_request":
        missing = action.get("missing") or action_args.get("missing") or []
        reason = str(action_args.get("reason") or "missing_fields").strip()
        candidates = _clarification_candidates_from_context(user_text=user_text, context=context)
        next_step = "Please provide the missing detail and try again."
        if candidates:
            reason = "ambiguous_reference"
            next_step = f"Did you mean: {', '.join(candidates)}?"
        payload = _apply_grounded_contract(
            action_name=name,
            action_data={
                "missing": missing,
                "reason": reason,
                "candidates": candidates,
                "abstain": True,
                "next_step": next_step,
            },
        )
        return False, payload, reason

    if action.get("missing"):
        payload = _apply_grounded_contract(
            action_name=name,
            action_data={"missing": action["missing"], "abstain": True},
        )
        return False, payload, "missing_fields"

    if name in {"check_availability", "latest_edition_lookup", "search_catalog"}:
        title_from_tool = str(action_args.get("book_title") or "").strip()
        query_from_tool = str(action_args.get("query") or "").strip()
        payload = _catalog_search(
            book_title=title_from_tool or str(entities.get("bookTitle") or ""),
            user_text=query_from_tool or user_text,
            context=context,
            intent_hint="check_availability_stock" if name == "check_availability" else "search_catalog",
        )
        grounded = _apply_grounded_contract(action_name=name, action_data=payload)
        return True, grounded, ""

    if name == "recommendation_request":
        original_query_text = str(action_args.get("query") or user_text or "").strip()
        query_for_recommendation = original_query_text
        rewrite = rewrite_query_for_retrieval(
            text=original_query_text,
            context=context,
            intent_hint="recommendation_request",
        )
        query_for_recommendation = str(rewrite.get("query") or query_for_recommendation).strip()
        rewrite_strategy = str(rewrite.get("strategy") or "").strip()
        if not query_for_recommendation and _is_vague_recommendation_prompt(original_query_text):
            prior_query = str(context.get("lastRecommendationQuery") or "").strip()
            if prior_query:
                query_for_recommendation = prior_query

        suggestions_qs = Book.objects.all().prefetch_related("copies", "subjects")
        suggestion_books = list(suggestions_qs)
        topic = str(entities.get("topic") or "").strip() or _extract_topic_phrase(query_for_recommendation)
        requested_topics = _extract_requested_topics(original_query_text)

        # Multi-topic request in one turn, e.g. "one finance, one law, one machine learning book".
        if len(requested_topics) >= 2:
            bundle_results: List[Dict[str, Any]] = []
            seen_titles: Set[Tuple[str, str]] = set()
            for requested_topic in requested_topics[:5]:
                direct_rows = _direct_topic_recommendation_candidates(
                    topic=requested_topic,
                    books=suggestion_books,
                    min_overlap=0.28,
                    limit=8,
                )
                picked = None
                for row in direct_rows:
                    book = row["book"]
                    key = (str(book.title).strip().lower(), str(book.author).strip().lower())
                    if key in seen_titles:
                        continue
                    picked = row
                    seen_titles.add(key)
                    break
                if not picked:
                    continue
                book = picked["book"]
                bundle_results.append(
                    {
                        "id": book.id,
                        "title": book.title,
                        "author": book.author,
                        "available_copies": book.copies.filter(status=BookCopy.Status.ON_SHELF).count(),
                        "match_type": "topic_bundle",
                        "match_confidence": picked.get("score"),
                        "topic": requested_topic,
                    }
                )
            if bundle_results:
                payload = {
                    "results": bundle_results,
                    "query_used": query_for_recommendation,
                    "topic_used": ", ".join(requested_topics[:5]),
                    "topic_bundle": requested_topics[:5],
                    "rewritten_query": rewrite.get("query"),
                    "rewrite_strategy": "multi_topic_bundle",
                    "query_rewritten": bool(rewrite.get("rewritten")),
                }
                grounded = _apply_grounded_contract(action_name=name, action_data=payload)
                return True, grounded, ""

        original_query_normalized = str(original_query_text or "").strip().lower()
        explicit_latest_arrivals_request = bool(
            re.search(r"\b(latest|new)\s+(arrivals?|additions?)\b", original_query_normalized)
            or re.fullmatch(r"(what'?s\s+new|whats\s+new|new|latest|any\s+new\s+arrivals?)", original_query_normalized.strip(" ?.!"))
        )
        latest_only_mode = bool(
            rewrite_strategy == "latest_arrivals_shorthand"
            or explicit_latest_arrivals_request
            or re.search(r"\b(latest|new)\s+(arrivals?|additions?)\b", query_for_recommendation.lower())
        )

        if latest_only_mode:
            latest_pool = list(suggestion_books)
            apply_this_month = bool(
                re.search(r"\b(this month|current month)\b", original_query_normalized)
                or re.search(r"\bfrom this month\b", original_query_normalized)
            )
            if apply_this_month:
                now = timezone.now()
                latest_pool = [
                    book
                    for book in latest_pool
                    if (
                        ((getattr(book, "updated_at", None) or getattr(book, "created_at", None) or now).year == now.year)
                        and ((getattr(book, "updated_at", None) or getattr(book, "created_at", None) or now).month == now.month)
                    )
                ]

            if topic:
                topic_tokens = _expand_query_tokens(set(_tokenize_for_match(topic)))
                specific_tokens = _topic_specific_tokens(topic)
                topical_latest = []
                for book in latest_pool:
                    candidate_tokens = _book_candidate_tokens(book)
                    if specific_tokens and not (specific_tokens & candidate_tokens):
                        continue
                    overlap = _book_topic_overlap(book, topic_tokens)
                    if overlap >= 0.22:
                        topical_latest.append(book)
                if topical_latest:
                    latest_pool = topical_latest

            latest_books = sorted(
                latest_pool,
                key=lambda b: (
                    getattr(b, "updated_at", None) or getattr(b, "created_at", None) or timezone.now(),
                    getattr(b, "created_at", None) or timezone.now(),
                ),
                reverse=True,
            )[:6]
            suggestions = []
            for book in latest_books:
                suggestions.append(
                    {
                        "id": book.id,
                        "title": book.title,
                        "author": book.author,
                        "content_type": "book",
                        "summary": str((book.summary or "").strip())[:240],
                        "link": _book_detail_link(book.id),
                        "available_copies": sum(1 for copy in book.copies.all() if copy.status == BookCopy.Status.ON_SHELF),
                        "match_type": "latest",
                        "match_confidence": None,
                    }
                )
            payload = {
                "results": suggestions,
                "query_used": query_for_recommendation,
                "topic_used": topic,
                "rewritten_query": rewrite.get("query"),
                "rewrite_strategy": rewrite_strategy,
                "query_rewritten": bool(rewrite.get("rewritten")),
            }
            grounded = _apply_grounded_contract(action_name=name, action_data=payload)
            return True, grounded, ""

        ranked = _resolve_book_candidates(user_text=query_for_recommendation, explicit_book_title=None)
        topic_prioritized: List[Dict[str, Any]] = []
        if topic:
            direct_topic_rows = _direct_topic_recommendation_candidates(
                topic=topic,
                books=suggestion_books,
                min_overlap=0.34,
                limit=12,
            )
            if direct_topic_rows:
                direct_ids = {int(item["book"].id) for item in direct_topic_rows}
                remainder = [item for item in ranked if int(item["book"].id) not in direct_ids]
                ranked = direct_topic_rows + remainder
                topic_prioritized = direct_topic_rows
        if topic and ranked:
            topic_tokens = _expand_query_tokens(set(_tokenize_for_match(topic)))
            specific_tokens = _topic_specific_tokens(topic)
            for item in ranked:
                candidate_tokens = _book_candidate_tokens(item["book"])
                if specific_tokens and not (specific_tokens & candidate_tokens):
                    continue
                overlap = _book_topic_overlap(item["book"], topic_tokens)
                if overlap >= 0.34:
                    updated = dict(item)
                    updated["topic_overlap"] = round(overlap, 3)
                    topic_prioritized.append(updated)
            topic_prioritized.sort(
                key=lambda row: (float(row.get("topic_overlap") or 0.0), float(row.get("score") or 0.0)),
                reverse=True,
            )
            if topic_prioritized:
                prioritized_ids = {int(item["book"].id) for item in topic_prioritized}
                remainder = [item for item in ranked if int(item["book"].id) not in prioritized_ids]
                ranked = topic_prioritized + remainder
        suggestions = []
        seen: Set[Tuple[str, str]] = set()
        if ranked:
            if topic_prioritized and len(topic_prioritized) >= 2:
                filtered_ranked = topic_prioritized[:6]
            else:
                top_score = float(ranked[0].get("score") or 0.0)
                score_floor = max(0.42, top_score - 0.22)
                filtered_ranked = [item for item in ranked if float(item.get("score") or 0.0) >= score_floor]
            if not filtered_ranked:
                filtered_ranked = ranked[:3]
            if topic:
                topic_tokens = _expand_query_tokens(set(_tokenize_for_match(topic)))
                specific_tokens = _topic_specific_tokens(topic)
                topical_only = []
                for item in filtered_ranked:
                    candidate_tokens = _book_candidate_tokens(item["book"])
                    if specific_tokens and not (specific_tokens & candidate_tokens):
                        continue
                    overlap = _book_topic_overlap(item["book"], topic_tokens)
                    if overlap >= 0.22:
                        topical_only.append(item)
                if topical_only:
                    filtered_ranked = topical_only
            for item in filtered_ranked[:6]:
                book = item["book"]
                key = (str(book.title).strip().lower(), str(book.author).strip().lower())
                if key in seen:
                    continue
                seen.add(key)
                suggestions.append(
                    {
                        "id": book.id,
                        "title": book.title,
                        "author": book.author,
                        "content_type": "book",
                        "summary": str((book.summary or "").strip())[:240],
                        "link": _book_detail_link(book.id),
                        "available_copies": book.copies.filter(status=BookCopy.Status.ON_SHELF).count(),
                        "match_type": item["match_type"],
                        "match_confidence": item["score"],
                        "semantic_score": item.get("semantic_score"),
                        "bm25_score": item.get("bm25_score"),
                        "rerank_score": item.get("rerank_score"),
                        "rerank_source": item.get("rerank_source"),
                    }
                )
                if len(suggestions) >= 6:
                    break
        else:
            suggestions_qs = suggestions_qs.order_by("-updated_at", "-created_at")[:6]
            for book in suggestions_qs:
                key = (str(book.title).strip().lower(), str(book.author).strip().lower())
                if key in seen:
                    continue
                seen.add(key)
                suggestions.append(
                    {
                        "id": book.id,
                        "title": book.title,
                        "author": book.author,
                        "content_type": "book",
                        "summary": str((book.summary or "").strip())[:240],
                        "link": _book_detail_link(book.id),
                        "available_copies": book.copies.filter(status=BookCopy.Status.ON_SHELF).count(),
                        "match_type": "latest",
                        "match_confidence": None,
                    }
                )
        payload = {
            "results": suggestions,
            "query_used": query_for_recommendation,
            "topic_used": topic,
            "rewritten_query": rewrite.get("query"),
            "rewrite_strategy": rewrite.get("strategy"),
            "query_rewritten": bool(rewrite.get("rewritten")),
        }
        grounded = _apply_grounded_contract(action_name=name, action_data=payload)
        return True, grounded, ""

    if name == "book_info_request":
        ok, payload, error = _book_info(
            user_text=str(action_args.get("query") or user_text or ""),
            book_title=str(action_args.get("book_title") or entities.get("bookTitle") or ""),
        )
        grounded = _apply_grounded_contract(action_name=name, action_data=payload)
        return ok, grounded, error

    if name == "search_events":
        payload = _apply_grounded_contract(
            action_name=name,
            action_data=_search_events(str(action_args.get("query") or user_text or "").strip()),
        )
        payload = _annotate_event_registration_results(user=user, action_data=payload)
        return True, payload, ""

    if name == "search_news":
        payload = _apply_grounded_contract(
            action_name=name,
            action_data=_search_news(str(action_args.get("query") or user_text or "").strip()),
        )
        return True, payload, ""

    if name == "search_videos":
        payload = _apply_grounded_contract(
            action_name=name,
            action_data=_search_videos(str(action_args.get("query") or user_text or "").strip()),
        )
        return True, payload, ""

    if name == "renew_loan":
        try:
            loan_id = action_args.get("loan_id")
            if loan_id is None:
                loan_id = entities.get("loanId")
            loan = renew_loan(loan_id=int(loan_id), patron=user, actor=user)
        except ValueError as exc:
            code = str(exc)
            payload = _apply_grounded_contract(action_name=name, action_data={"error_code": code, "abstain": True})
            return False, payload, _policy_error_message(code)
        payload = _apply_grounded_contract(
            action_name=name,
            action_data={
                "loan_id": loan.id,
                "due_date": loan.due_date.isoformat(),
                "renewal_count": loan.renewal_count,
            },
        )
        return True, payload, ""

    if name == "account_status":
        payload = _apply_grounded_contract(action_name=name, action_data=_account_status(user))
        return True, payload, ""

    payload = _apply_grounded_contract(
        action_name=name,
        action_data={"error_code": "unsupported_intent", "abstain": True},
    )
    return False, payload, "I could not map that request to an action."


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
    if action.get("name") == "clarify_request":
        reason = str(action_data.get("reason") or "").strip()
        missing = [str(item) for item in (action_data.get("missing") or [])]
        candidates = [str(item).strip() for item in (action_data.get("candidates") or []) if str(item).strip()]
        if reason == "multiple_requests_detected" or "single_request" in missing:
            return (
                "I can process one request per message.",
                True,
                "Please send one question at a time.",
            )
        if reason == "ambiguous_reference" and candidates:
            return (
                "I found multiple possible matches in the current results.",
                True,
                f"Did you mean: {', '.join(candidates)}?",
            )

    if action_data.get("abstain"):
        return (
            "I do not have enough grounded evidence to answer confidently.",
            True,
            str(action_data.get("next_step") or "Please provide an exact title or clearer topic."),
        )

    if fallback_used or intent == "fallback":
        return (
            "I can help with availability, renewals, account status, or recommendations.",
            True,
            "Ask one request, for example: 'Is Clean Code available?' or 'Recommend psychology books.'",
        )

    if action.get("missing"):
        missing = ", ".join(action["missing"])
        return (
            "I need one more detail to proceed.",
            True,
            f"Please provide: {missing}",
        )

    if not execution_ok:
        if action.get("name") == "clarify_request":
            reason = str(action_data.get("reason") or "missing_fields")
            missing = action_data.get("missing") or []
            candidates = [str(item).strip() for item in (action_data.get("candidates") or []) if str(item).strip()]
            if reason == "ambiguous_reference" and candidates:
                return (
                    "I found multiple possible matches in the current results.",
                    True,
                    f"Did you mean: {', '.join(candidates)}?",
                )
            if missing:
                return (
                    "I need one more detail to continue.",
                    True,
                    f"Please provide: {', '.join([str(m) for m in missing])}",
                )
            return (
                "I need clarification before I can run that request.",
                True,
                f"Reason: {reason}",
            )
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
        if not action_data.get("evidence"):
            return (
                "I could not verify availability from grounded catalog evidence.",
                True,
                "Try an exact title and author.",
            )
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
        if count == 1 and results:
            only = results[0]
            title = str(only.get("title") or "This title")
            available = only.get("available_copies")
            if available is not None:
                noun = "copy" if int(available) == 1 else "copies"
                return (
                    f"{title} is available with {available} {noun} on shelf.",
                    False,
                    "",
                )
        return (
            f"Found {count} matching title(s).{preview_text}",
            False,
            "",
        )
    if name == "search_catalog":
        results = action_data.get("results", [])
        count = len(results)
        if not action_data.get("evidence"):
            return (
                "I do not have enough grounded catalog evidence for that search.",
                True,
                "Try a clearer title or author.",
            )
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
        if action_data.get("link_request") and count >= 1:
            top = results[0]
            link = str(top.get("link") or "").strip()
            if link:
                return (
                    f"Here is the LMS link for {top.get('title')}: {link}",
                    False,
                    "",
                )
        return (
            f"Catalog search returned {count} match(es).{preview_text}",
            False,
            "",
        )
    if name == "recommendation_request":
        results = action_data.get("results", [])
        count = len(results)
        if not action_data.get("evidence"):
            return (
                "I could not produce grounded recommendations for that query.",
                True,
                "Try a topic like cybersecurity, machine learning, or psychology.",
            )
        preview = _preview_titles(results)
        topic_used = str(action_data.get("topic_used") or "").strip()
        if topic_used:
            header = f"Here are {count} {topic_used} option(s)"
        else:
            header = f"Here are {count} option(s)"
        preview_text = f": {'; '.join(preview)}." if preview else "."
        return (
            f"{header}{preview_text}",
            False,
            "",
        )
    if name == "book_info_request":
        book_payload = action_data.get("book") or {}
        if action_data.get("link_request"):
            link = str(book_payload.get("link") or "").strip()
            title = book_payload.get("title") or "the matched title"
            if link:
                return (
                    f"Here is the LMS link for {title}: {link}",
                    False,
                    "",
                )
        summary = str(book_payload.get("summary") or "").strip()
        if summary.lower() in {"", "x", "n/a", "na", "none", "tbd", "-", "..."} or len(summary) < 20:
            summary = "Detailed summary is not available yet. I can still help with availability and related titles."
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
        loans = action_data.get("active_loans") or []
        titles = [str(item.get("book_title") or "").strip() for item in loans if str(item.get("book_title") or "").strip()]
        preview = "; ".join(titles[:4])
        if preview:
            detail = f" Active loans: {preview}."
        else:
            detail = ""
        return (
            f"You have {loan_count} active loan(s) and unpaid fines totaling {fines_total}.{detail}",
            False,
            "",
        )
    if name in {"search_events", "search_news", "search_videos"}:
        results = action_data.get("results", [])
        count = len(results)
        fallback_mode = str(action_data.get("fallback_mode") or "").strip()
        content_label = {
            "search_events": "event",
            "search_news": "news item",
            "search_videos": "video",
        }[name]
        if count == 0:
            return (
                f"I could not find a matching {content_label}.",
                True,
                "Try a clearer topic, title, or date range.",
            )
        top = results[0]
        if action_data.get("link_request") and top.get("link"):
            return (
                f"Here is the LMS link for {top.get('title')}: {top.get('link')}",
                False,
                "",
            )
        if name == "search_events":
            date_label = str(top.get("event_date") or "").strip()
            if fallback_mode == "upcoming_default" and action_data.get("date_filter_applied"):
                return (
                    f"I could not find events in that exact date window. Next upcoming match: {top.get('title')} on {date_label}. Link: {top.get('link')}",
                    False,
                    "",
                )
            if fallback_mode == "upcoming_default":
                return (
                    f"Here are the next {count} upcoming event(s). Top match: {top.get('title')} on {date_label}. Link: {top.get('link')}",
                    False,
                    "",
                )
            return (
                f"I found {count} event match(es). Top match: {top.get('title')} on {date_label}. Link: {top.get('link')}",
                False,
                "",
            )
        if name == "search_news" and fallback_mode == "latest_default":
            return (
                f"Here are the latest {count} news item(s). Top match: {top.get('title')}. Link: {top.get('link')}",
                False,
                "",
            )
        return (
            f"I found {count} {content_label} match(es). Top match: {top.get('title')}. Link: {top.get('link')}",
            False,
            "",
        )
    if name == "help_faq":
        return (
            "I can help with books, events, news, videos, renewals, account status, recommendations, and opening hours. Try: 'Is Clean Code available?', 'what events are happening next week?', 'show me recent news', 'do you have a video on citations', or 'show my account status'.",
            False,
            "",
        )

    return (
        "Request processed.",
        False,
        "",
    )
