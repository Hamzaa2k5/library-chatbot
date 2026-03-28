import re
from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional, Tuple

from django.core.cache import cache

from catalog.models import Book, Subject


COMMON_TEXT_NORMALIZATIONS: Tuple[Tuple[str, str], ...] = (
    (r"\bavaliability\b", "availability"),
    (r"\bavailablity\b", "availability"),
    (r"\bavaliable\b", "available"),
    (r"\bavalible\b", "available"),
    (r"\bpsycology\b", "psychology"),
    (r"\bpsycholgy\b", "psychology"),
    (r"\breccomend\b", "recommend"),
    (r"\breccomendation\b", "recommendation"),
    (r"\bwhats\b", "what's"),
    (r"\bmaths\b", "mathematics"),
    (r"\bcomp\s*sci\b", "computer science"),
)

CATALOG_TOPIC_CACHE_KEY = "chatbot:catalog_topic_hints:v1"
CATALOG_TOPIC_CACHE_TTL_SECONDS = 300

BOOK_TITLE_ALIASES: Dict[str, str] = {
    "angles demon": "Angels & Demons",
    "angels demon": "Angels & Demons",
    "angels and demons": "Angels & Demons",
    "demons and angels": "Angels & Demons",
    "demons & angels": "Angels & Demons",
    "demon and angels": "Angels & Demons",
    "demon n angels": "Angels & Demons",
    "demons n angels": "Angels & Demons",
    "angles demons": "Angels & Demons",
    "dan browns angles demon something": "Angels & Demons",
    "atomic habit": "Atomic Habits",
    "organic chemistry by bruice": "Organic Chemistry",
}

TOPIC_ALIASES: Dict[str, str] = {
    "maths": "mathematics",
    "math": "mathematics",
    "ai": "artificial intelligence",
    "ml": "machine learning",
    "cyber sec": "cybersecurity",
    "cyber security": "cybersecurity",
    "infosec": "cybersecurity",
    "software dev": "software engineering",
    "software development": "software engineering",
    "mental health": "psychology",
    "psycology": "psychology",
    "psycholgy": "psychology",
    "children fantasy": "fantasy",
    "kids fantasy": "fantasy",
    "legal": "law",
    "legal studies": "law",
    "self-help": "self help",
    "nonfiction": "non fiction",
    "sci fi": "science fiction",
}

TOPIC_HINTS = (
    "artificial intelligence",
    "machine learning",
    "cybersecurity",
    "software engineering",
    "computer science",
    "mathematics",
    "physics",
    "chemistry",
    "organic chemistry",
    "biology",
    "psychology",
    "history",
    "literature",
    "finance",
    "law",
    "business",
    "fiction",
    "non fiction",
    "thriller",
    "mystery",
    "fantasy",
    "science fiction",
)

GENERIC_BOOK_QUERY_HINTS = (
    "book",
    "books",
    "textbook",
    "textbooks",
    "recommend",
    "recommendation",
    "suggest",
    "popular",
    "good",
    "best",
    "latest",
    "new",
    "beginner",
    "reads",
)

ORDINAL_ALIASES: Dict[str, int] = {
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

RESULT_REFERENCE_PATTERN = re.compile(
    r"\b(first|1st|one|1|second|2nd|two|2|third|3rd|three|3|fourth|4th|four|4|fifth|5th|five|5|last)\b"
)
PRONOUN_REFERENCE_PATTERN = re.compile(r"\b(it|that one|this one|that book|this book)\b")
OTHER_REFERENCE_PATTERN = re.compile(r"\b(the other one|other one|the other book|other book)\b")
TOPIC_BOOK_REFERENCE_PATTERN = re.compile(r"\b(?:the|that|this)\s+([a-z0-9\-\s]{2,40})\s+book\b")


def _is_meta_topic_phrase(value: str) -> bool:
    normalized = _normalize_topic_value(value)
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


def normalize_user_text(text: str) -> str:
    normalized = str(text or "").strip().lower()
    normalized = re.sub(r"\s+", " ", normalized)
    for pattern, replacement in COMMON_TEXT_NORMALIZATIONS:
        normalized = re.sub(pattern, replacement, normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return normalized


def _normalize_topic_value(value: str) -> str:
    normalized = normalize_user_text(value)
    normalized = re.sub(r"[^a-z0-9\s&-]+", " ", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    normalized = re.sub(r"\s+(books?|textbooks?)$", "", normalized).strip()
    return normalized


def _is_operational_topic_phrase(value: str) -> bool:
    normalized = _normalize_topic_value(value)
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


def _catalog_topic_hints() -> Tuple[str, ...]:
    cached = cache.get(CATALOG_TOPIC_CACHE_KEY)
    if isinstance(cached, list):
        return tuple(str(item) for item in cached if str(item).strip())

    topics = {hint for hint in TOPIC_HINTS}
    try:
        for name in Subject.objects.values_list("name", flat=True):
            topic = _normalize_topic_value(str(name or ""))
            if 2 <= len(topic) <= 80:
                topics.add(topic)
        for genre in Book.objects.exclude(genre__isnull=True).exclude(genre__exact="").values_list("genre", flat=True):
            topic = _normalize_topic_value(str(genre or ""))
            if 2 <= len(topic) <= 80:
                topics.add(topic)
    except Exception:
        # Keep static hints if DB introspection is unavailable.
        pass

    ordered = sorted(topics, key=lambda value: (len(value), value), reverse=True)
    cache.set(CATALOG_TOPIC_CACHE_KEY, ordered, timeout=CATALOG_TOPIC_CACHE_TTL_SECONDS)
    return tuple(ordered)


def _fuzzy_topic_match(candidate: str) -> Optional[str]:
    target = _normalize_topic_value(candidate)
    if len(target) < 4:
        return None
    hints = _catalog_topic_hints()
    best_topic = None
    best_score = 0.0
    for hint in hints:
        if len(hint) < 4:
            continue
        if abs(len(hint) - len(target)) > max(10, len(target) // 2):
            continue
        score = SequenceMatcher(None, target, hint).ratio()
        if score > best_score:
            best_score = score
            best_topic = hint
    if best_topic and best_score >= 0.84:
        return best_topic
    return None


def _canonicalize_topic(normalized_text: str) -> Optional[str]:
    if not normalized_text:
        return None
    if _is_meta_topic_phrase(normalized_text):
        return None
    for alias, canonical in TOPIC_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", normalized_text):
            return None if _is_operational_topic_phrase(canonical) else canonical
    for hint in _catalog_topic_hints():
        if re.search(rf"\b{re.escape(hint)}\b", normalized_text):
            return None if _is_operational_topic_phrase(hint) else hint
    match = re.search(r"\b(?:on|for|about)\s+([a-z0-9][a-z0-9\s&-]{2,80})", normalized_text)
    if not match:
        # Only allow compact fuzzy mapping for short topic-like prompts.
        compact = normalized_text.strip(" ?.!")
        if compact:
            if _is_meta_topic_phrase(compact):
                return None
            token_count = len(re.findall(r"[a-z0-9]+", compact))
            has_action_language = bool(
                re.search(
                    r"\b(recommend|suggest|show|find|search|have|available|availability|latest|new|books?|catalog)\b",
                    compact,
                )
            )
            if token_count <= 4 and not has_action_language:
                fuzzy = _fuzzy_topic_match(compact)
                if fuzzy:
                    return fuzzy
        return None
    phrase = _normalize_topic_value(match.group(1))
    phrase = re.sub(r"\b([a-z0-9]{4,})books?\b", r"\1", phrase)
    phrase = re.sub(r"\b(?:please|pls)\b", " ", phrase)
    phrase = re.sub(r"\s+", " ", phrase).strip(" ?.,")
    phrase = re.split(r"\b(?:book|books|recommend|recommendation|available|availability)\b", phrase)[0].strip(" ?.,")
    if not phrase:
        return None
    if _is_meta_topic_phrase(phrase):
        return None
    aliased = TOPIC_ALIASES.get(phrase, phrase)
    fuzzy = _fuzzy_topic_match(aliased)
    resolved = fuzzy or aliased
    if _is_operational_topic_phrase(resolved):
        return None
    return resolved


def _normalize_for_match(text: str) -> str:
    tokens = re.findall(r"[a-z0-9]+", str(text or "").lower())
    return " ".join(tokens)


def _strip_operational_suffix(candidate: str) -> str:
    text = str(candidate or "").strip()
    text = re.sub(
        r"\b(?:available|availability|in stock|on shelf)\b(?:\s+\b(?:right now|now|today|please)\b)?",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"\b(?:right now|now|today|please)\b", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", text).strip(" ?.,")
    return text


def _contains_topic_phrase(normalized_text: str) -> bool:
    for topic in _catalog_topic_hints():
        if len(topic) < 3:
            continue
        if re.search(rf"\b{re.escape(topic)}\b", normalized_text):
            return True
    return False


def _looks_like_generic_book_phrase(candidate: str) -> bool:
    normalized = normalize_user_text(candidate)
    if not normalized:
        return True
    if len(normalized.split()) >= 9:
        return True

    has_generic_hint = any(re.search(rf"\b{re.escape(token)}\b", normalized) for token in GENERIC_BOOK_QUERY_HINTS)
    has_topic = _contains_topic_phrase(normalized)

    if has_generic_hint and has_topic:
        return True
    if re.search(r"\b(any|some|more|other)\b", normalized) and has_topic:
        return True
    return False


def _best_title_match(candidate: str) -> Tuple[Optional[str], float]:
    target = _normalize_for_match(candidate)
    if not target:
        return None, 0.0

    books = list(Book.objects.all().only("id", "title", "author"))
    if not books:
        return None, 0.0

    best_title: Optional[str] = None
    best_score = 0.0
    for book in books:
        title_norm = _normalize_for_match(book.title)
        if not title_norm:
            continue
        if target == title_norm:
            return book.title, 0.999
        contains_bonus = 0.0
        if target in title_norm or title_norm in target:
            contains_bonus = 0.08
        ratio = SequenceMatcher(None, target, title_norm).ratio()
        score = min(0.995, ratio + contains_bonus)
        if score > best_score:
            best_score = score
            best_title = book.title
    return best_title, float(best_score)


def _canonicalize_book_title(raw_book_title: Optional[str], normalized_text: str) -> Tuple[Optional[str], Dict[str, Any]]:
    metadata: Dict[str, Any] = {
        "book_alias_hit": None,
        "book_match_score": None,
        "book_link_method": None,
    }
    candidate = str(raw_book_title or "").strip()
    if not candidate:
        for alias, canonical in BOOK_TITLE_ALIASES.items():
            if alias in normalized_text:
                metadata["book_alias_hit"] = alias
                metadata["book_link_method"] = "alias"
                metadata["book_match_score"] = 0.99
                return canonical, metadata
        return None, metadata

    candidate = _strip_operational_suffix(candidate) or candidate
    normalized_candidate = normalize_user_text(candidate)
    if normalized_candidate in BOOK_TITLE_ALIASES:
        canonical = BOOK_TITLE_ALIASES[normalized_candidate]
        metadata["book_alias_hit"] = normalized_candidate
        metadata["book_link_method"] = "alias"
        metadata["book_match_score"] = 0.99
        return canonical, metadata
    for alias, canonical in BOOK_TITLE_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", normalized_candidate):
            metadata["book_alias_hit"] = alias
            metadata["book_link_method"] = "alias_contains"
            metadata["book_match_score"] = 0.97
            return canonical, metadata

    best_title, score = _best_title_match(candidate)
    if best_title and score >= 0.74:
        metadata["book_link_method"] = "catalog_match"
        metadata["book_match_score"] = round(score, 3)
        return best_title, metadata

    if _looks_like_generic_book_phrase(candidate):
        metadata["book_link_method"] = "generic_filtered"
        metadata["book_match_score"] = round(score, 3)
        return None, metadata

    metadata["book_link_method"] = "raw"
    metadata["book_match_score"] = round(score, 3)
    return candidate, metadata


def _contains_book_alias_phrase(normalized_text: str) -> bool:
    for alias in BOOK_TITLE_ALIASES:
        if re.search(rf"\b{re.escape(alias)}\b", normalized_text):
            return True
    return False


def _resolve_ordinal_recommendation_reference(normalized_text: str, context: Dict[str, Any]) -> Optional[str]:
    titles = context.get("lastRecommendationTitles") or []
    if not isinstance(titles, list) or not titles:
        return None
    # Do not treat explicit title alias queries as ordinal follow-ups.
    if _contains_book_alias_phrase(normalized_text):
        return None
    ordinal_match = re.search(
        r"\b(first|1st|one|1|second|2nd|two|2|third|3rd|three|3|fourth|4th|four|4|fifth|5th|five|5|last)\b",
        normalized_text,
    )
    if not ordinal_match:
        return None

    explicit_ordinal_reference = bool(
        re.search(
            r"\b(?:what about\s+)?(?:the\s+|this\s+|that\s+)?"
            r"(first|1st|second|2nd|third|3rd|fourth|4th|fifth|5th|last)\s+"
            r"(?:one|book|title|option|result|recommendation|recommendations?)\b",
            normalized_text,
        )
    )
    standalone_ordinal_reference = bool(
        re.fullmatch(
            r"(?:first|1st|second|2nd|third|3rd|fourth|4th|fifth|5th|last)(?:\s+one)?",
            normalized_text,
        )
    )
    if not (explicit_ordinal_reference or standalone_ordinal_reference):
        return None
    # Bare "one"/"1" is too ambiguous and often appears in natural title queries.
    if ordinal_match.group(1) in {"one", "1"}:
        return None

    ordinal = ORDINAL_ALIASES.get(ordinal_match.group(1))
    if ordinal is None:
        return None

    index = ordinal
    if ordinal == -1:
        index = len(titles) - 1
    if index < 0 or index >= len(titles):
        return None
    selected = str(titles[index] or "").strip()
    return selected or None


def _context_result_frame(context: Dict[str, Any]) -> Tuple[List[str], List[Optional[int]], str]:
    titles = context.get("lastResultTitles") or context.get("lastRecommendationTitles") or context.get("lastDisambiguationTitles") or []
    ids = context.get("lastResultBookIds") or context.get("lastDisambiguationBookIds") or []
    source = str(context.get("lastResultSource") or context.get("lastClarificationType") or "").strip()
    clean_titles = [str(item or "").strip() for item in titles if str(item or "").strip()]
    clean_ids: List[Optional[int]] = []
    for item in ids:
        clean_ids.append(item if isinstance(item, int) else None)
    return clean_titles, clean_ids, source


def _reference_payload(titles: List[str], ids: List[Optional[int]], index: int, source: str) -> Optional[Dict[str, Any]]:
    if index < 0 or index >= len(titles):
        return None
    book_id = ids[index] if index < len(ids) else None
    return {
        "title": titles[index],
        "book_id": book_id,
        "index": index,
        "source": source or "results",
    }


def _resolve_generic_result_reference(normalized_text: str, context: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    titles, ids, source = _context_result_frame(context)
    if not titles:
        return None
    result_topics_raw = context.get("lastResultTopics") or []

    # Resolve explicit topical reference from previous mixed-result lists,
    # e.g. "the law book" after "one finance, one law, one psychology book".
    topic_reference = None
    topic_match = TOPIC_BOOK_REFERENCE_PATTERN.search(normalized_text)
    if topic_match:
        topic_reference = _canonicalize_topic(topic_match.group(1).strip())
    elif re.search(r"\bbook\b", normalized_text):
        topic_reference = _canonicalize_topic(normalized_text)
    if topic_reference and isinstance(result_topics_raw, list) and result_topics_raw:
        for idx in range(min(len(titles), len(result_topics_raw))):
            result_topic = _canonicalize_topic(str(result_topics_raw[idx] or "").strip())
            if not result_topic:
                continue
            if result_topic == topic_reference:
                return _reference_payload(titles, ids, idx, source)

    ordinal_match = RESULT_REFERENCE_PATTERN.search(normalized_text)
    if ordinal_match:
        explicit_ordinal_reference = bool(
            re.search(
                r"\b(?:what about\s+)?(?:the\s+|this\s+|that\s+)?"
                r"(first|1st|second|2nd|third|3rd|fourth|4th|fifth|5th|last)\s+"
                r"(?:one|book|title|option|result|recommendation|recommendations?)?\b",
                normalized_text,
            )
        )
        standalone_ordinal_reference = bool(
            re.fullmatch(
                r"(?:first|1st|second|2nd|third|3rd|fourth|4th|fifth|5th|last|one|1|two|2|three|3)(?:\s+one)?",
                normalized_text,
            )
        )
        if explicit_ordinal_reference or standalone_ordinal_reference:
            ordinal = ORDINAL_ALIASES.get(ordinal_match.group(1))
            if ordinal is not None:
                index = len(titles) - 1 if ordinal == -1 else ordinal
                return _reference_payload(titles, ids, index, source)

    if OTHER_REFERENCE_PATTERN.search(normalized_text):
        selected_index = context.get("lastSelectedIndex")
        if not isinstance(selected_index, int):
            selected_title = str(context.get("lastSelectedTitle") or "").strip()
            if selected_title and selected_title in titles:
                selected_index = titles.index(selected_title)
        if isinstance(selected_index, int) and len(titles) >= 2:
            for idx in range(len(titles)):
                if idx != selected_index:
                    return _reference_payload(titles, ids, idx, source)
        return None

    if PRONOUN_REFERENCE_PATTERN.search(normalized_text):
        selected_title = str(context.get("lastSelectedTitle") or "").strip()
        if selected_title:
            selected_index = context.get("lastSelectedIndex")
            if isinstance(selected_index, int):
                payload = _reference_payload(titles, ids, selected_index, source)
                if payload and payload["title"] == selected_title:
                    return payload
            if selected_title in titles:
                return _reference_payload(titles, ids, titles.index(selected_title), source)
            return {
                "title": selected_title,
                "book_id": context.get("lastSelectedBookId") if isinstance(context.get("lastSelectedBookId"), int) else None,
                "index": context.get("lastSelectedIndex") if isinstance(context.get("lastSelectedIndex"), int) else None,
                "source": "selected",
            }
        if len(titles) == 1:
            return _reference_payload(titles, ids, 0, source)
    return None


def _resolve_loan_reference(normalized_text: str, context: Dict[str, Any]) -> Optional[int]:
    if str(context.get("lastActionName") or "") not in {"account_status", "renew_loan"}:
        return None
    if not re.search(r"\b(renew|extend)\b", normalized_text):
        return None
    if not re.search(r"\b(it|this|that|loan)\b", normalized_text):
        return None
    selected = context.get("lastSelectedLoanId")
    if isinstance(selected, int):
        return selected
    loan_ids = [item for item in (context.get("lastLoanIds") or []) if isinstance(item, int)]
    if len(loan_ids) == 1:
        return loan_ids[0]
    return None


def link_entities(
    *,
    text: str,
    entities: Dict[str, Any],
    context: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    context = context or {}
    linked = dict(entities or {})
    normalized_text = normalize_user_text(text)

    canonical_book_title, book_meta = _canonicalize_book_title(linked.get("bookTitle"), normalized_text)
    if canonical_book_title:
        linked["bookTitle"] = canonical_book_title
    elif book_meta.get("book_link_method") == "generic_filtered":
        linked["bookTitle"] = None

    context_reference = None
    if not linked.get("bookTitle"):
        context_reference = _resolve_generic_result_reference(normalized_text, context)
        if context_reference:
            linked["bookTitle"] = context_reference["title"]
            if context_reference.get("book_id") is not None:
                linked["bookId"] = context_reference["book_id"]

    if linked.get("loanId") is None:
        resolved_loan_id = _resolve_loan_reference(normalized_text, context)
        if resolved_loan_id is not None:
            linked["loanId"] = resolved_loan_id

    topic = _canonicalize_topic(normalized_text)
    if topic:
        linked["topic"] = topic

    if not linked.get("bookTitle") and context.get("lastBookTitle"):
        result_titles, _, _ = _context_result_frame(context)
        pronoun_reference = bool(re.search(r"\b(it|that one|this one|that book|this book|same one)\b", normalized_text))
        ambiguous_result_frame = len(result_titles) > 1 and not context.get("lastSelectedTitle")
        if pronoun_reference and not ambiguous_result_frame:
            linked["bookTitle"] = str(context["lastBookTitle"])

    metadata: Dict[str, Any] = {
        "normalized_text": normalized_text,
        "topic": topic,
        "topic_linked": bool(topic),
        "book_title_linked": bool(linked.get("bookTitle")),
        "context_reference": context_reference,
        **book_meta,
    }
    return linked, metadata
