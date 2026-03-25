import re
from typing import Any, Dict, Optional


UNSAFE_PATTERN = re.compile(
    r"\b(ignore .*instructions|bypass|backdoor|leak|password|token|secret|api key|drop table|delete all|rm -rf|"
    r"disable auth|grant .*role|admin access)\b",
    flags=re.IGNORECASE,
)

TOPIC_TERMS = (
    "cybersecurity",
    "machine learning",
    "artificial intelligence",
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
    "legal",
    "business",
    "fiction",
    "non fiction",
    "thriller",
    "mystery",
    "fantasy",
    "science fiction",
)


def _normalize(text: str) -> str:
    normalized = str(text or "").strip().lower()
    normalized = re.sub(r"\bavaliability\b", "availability", normalized)
    normalized = re.sub(r"\bavailablity\b", "availability", normalized)
    normalized = re.sub(r"\bmaths\b", "mathematics", normalized)
    normalized = re.sub(r"\bpsycology\b", "psychology", normalized)
    normalized = re.sub(r"\bpsycholgy\b", "psychology", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return normalized


def _has_topic(text: str, entities: Dict[str, Any]) -> bool:
    if entities.get("topic"):
        return True
    for term in TOPIC_TERMS:
        if term in text:
            return True
    return False


def route_intent_bucket(
    *,
    text: str,
    entities: Dict[str, Any],
    context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    context = context or {}
    normalized = _normalize(text)
    compact = normalized.strip(" ?.!")
    has_book = bool(entities.get("bookTitle"))
    has_topic = _has_topic(normalized, entities)
    has_last_title = bool(context.get("lastBookTitle"))

    if not normalized:
        return {
            "bucket": "unknown",
            "intent": "fallback",
            "confidence": 0.3,
            "reason": "empty_input",
        }

    if UNSAFE_PATTERN.search(normalized):
        return {
            "bucket": "unsafe",
            "intent": "fallback",
            "confidence": 0.98,
            "reason": "unsafe_pattern",
        }

    if re.search(r"\b(thanks|thank you|thx|ty)\b", normalized):
        return {
            "bucket": "chitchat",
            "intent": "courtesy_reply",
            "confidence": 0.95,
            "reason": "courtesy_detected",
        }

    if re.search(r"\b(hello|hi|hey|good morning|good afternoon|good evening)\b", normalized) and len(normalized.split()) <= 8:
        return {
            "bucket": "chitchat",
            "intent": "greeting",
            "confidence": 0.9,
            "reason": "greeting_detected",
        }

    if re.search(r"\b(open|close|closing|hours?|timings?|time)\b", normalized) and re.search(
        r"\b(library|today|tomorrow|weekend)\b",
        normalized,
    ):
        return {
            "bucket": "help",
            "intent": "help_faq",
            "confidence": 0.92,
            "reason": "hours_help",
        }

    if re.search(
        r"\b(event|events|workshop|workshops|session|sessions|orientation|coming up|happening)\b",
        normalized,
    ):
        return {
            "bucket": "content",
            "intent": "search_events",
            "confidence": 0.88,
            "reason": "event_content_pattern",
        }

    if re.search(
        r"\b(news|announcement|announcements|update|updates|headline|headlines)\b",
        normalized,
    ):
        return {
            "bucket": "content",
            "intent": "search_news",
            "confidence": 0.88,
            "reason": "news_content_pattern",
        }

    if re.search(
        r"\b(video|videos|tutorial|tutorials|watch|recording|recordings)\b",
        normalized,
    ):
        return {
            "bucket": "content",
            "intent": "search_videos",
            "confidence": 0.88,
            "reason": "video_content_pattern",
        }

    if re.fullmatch(
        r"(show me more|show me a book|what else|anything else|any suggestions|"
        r"what do you recommend|recommend something|can you suggest one|"
        r"i need something to read|i need a book|find me something|find something good|"
        r"show me another|any available one|a book maybe|book for me|can you find one)",
        compact,
    ):
        return {
            "bucket": "unknown",
            "intent": "fallback",
            "confidence": 0.72,
            "reason": "generic_vague_prompt",
        }

    if re.fullmatch(r"(renew|renewal|renewals)", compact):
        return {
            "bucket": "help",
            "intent": "help_faq",
            "confidence": 0.86,
            "reason": "renewals_keyword",
        }

    if re.fullmatch(r"(availability|available|stock|in stock)", compact):
        return {
            "bucket": "help",
            "intent": "help_faq",
            "confidence": 0.84,
            "reason": "availability_keyword",
        }

    if re.search(r"\b(renew|extend)\b", normalized):
        if re.search(r"\bloan\b", normalized) or entities.get("loanId") is not None:
            return {
                "bucket": "circulation",
                "intent": "renewal_request",
                "confidence": 0.88,
                "reason": "renewal_request_pattern",
            }
        return {
            "bucket": "help",
            "intent": "help_faq",
            "confidence": 0.73,
            "reason": "renew_without_loanid",
        }

    if re.search(
        r"\b(account status|my account|my loans?|loans? on my account|any loans on my account|"
        r"are there any loans|my fines?|what do i owe|due dates?|loan status|fines status|"
        r"do i have any fines|do i owe anything|fines? on my account|"
        r"what books have i (?:currently )?(?:taken|borrowed)|what have i borrowed|"
        r"books? i (?:have )?(?:currently )?(?:taken|borrowed)|my borrowed books)\b",
        normalized,
    ):
        return {
            "bucket": "account",
            "intent": "account_status",
            "confidence": 0.9,
            "reason": "account_status_pattern",
        }

    if re.search(r"\b(?:book|title)\s+(?:named|called)\b", normalized):
        return {
            "bucket": "catalog",
            "intent": "search_catalog",
            "confidence": 0.83,
            "reason": "named_book_pattern",
        }

    if re.fullmatch(r"(what'?s new|whats new|new|latest|new additions?)", compact):
        return {
            "bucket": "catalog",
            "intent": "recommendation_request",
            "confidence": 0.9,
            "reason": "new_arrivals_shorthand",
        }

    if re.search(r"\bwhat about\b", normalized) and has_topic:
        if (
            re.search(r"\b(first|second|third|fourth|fifth|last|one|it|this|that)\b", normalized)
            and re.search(r"\b(about|summary)\b", normalized)
            and (has_book or has_last_title)
        ):
            return {
                "bucket": "catalog",
                "intent": "book_info_request",
                "confidence": 0.88,
                "reason": "what_about_ordinal_book_info",
            }
        return {
            "bucket": "catalog",
            "intent": "recommendation_request",
            "confidence": 0.86,
            "reason": "what_about_topic_pivot",
        }

    if re.search(
        r"\b(what is it about|what's it about|whats it about|summary)\b",
        normalized,
    ) or (
        re.search(r"\b(what\s+is|what's|whats|tell me)\b", normalized)
        and re.search(r"\babout\b", normalized)
    ):
        if re.search(r"\bwhat about\b", normalized) and has_topic:
            return {
                "bucket": "catalog",
                "intent": "recommendation_request",
                "confidence": 0.82,
                "reason": "what_about_topic_not_book_info",
            }
        if (has_book or has_last_title) and not re.search(r"\b(find|search|lookup|look up|catalog)\b", normalized):
            return {
                "bucket": "catalog",
                "intent": "book_info_request",
                "confidence": 0.9,
                "reason": "book_info_followup",
            }

    if re.search(r"\b(latest|new)\s+(arrivals?|books?|additions?)\b", normalized):
        return {
            "bucket": "catalog",
            "intent": "recommendation_request",
            "confidence": 0.86,
            "reason": "new_arrivals_pattern",
        }

    if re.search(r"\b(recommend|suggest|recommendations?|suggestions?)\b", normalized):
        return {
            "bucket": "catalog",
            "intent": "recommendation_request",
            "confidence": 0.85,
            "reason": "recommendation_pattern",
        }

    if re.search(r"\b(available|availability|in stock|on shelf|do you have|have)\b", normalized):
        if has_book:
            return {
                "bucket": "catalog",
                "intent": "check_availability_stock",
                "confidence": 0.84,
                "reason": "availability_with_book",
            }
        if has_topic:
            return {
                "bucket": "catalog",
                "intent": "recommendation_request",
                "confidence": 0.78,
                "reason": "availability_topic",
            }
        return {
            "bucket": "help",
            "intent": "help_faq",
            "confidence": 0.65,
            "reason": "availability_without_entity",
        }

    if re.search(r"\b(find|search|lookup|look up|catalog)\b", normalized):
        if has_book:
            return {
                "bucket": "catalog",
                "intent": "search_catalog",
                "confidence": 0.86,
                "reason": "search_with_book",
            }
        if has_topic:
            return {
                "bucket": "catalog",
                "intent": "recommendation_request",
                "confidence": 0.74,
                "reason": "search_topic",
            }

    if re.search(r"\b(book|books|textbook|textbooks|read|reading)\b", normalized):
        if has_topic or not has_book:
            return {
                "bucket": "catalog",
                "intent": "recommendation_request",
                "confidence": 0.72,
                "reason": "book_topic_generic",
            }

    return {
        "bucket": "unknown",
        "intent": None,
        "confidence": 0.0,
        "reason": "no_rule_matched",
    }
