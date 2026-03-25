import re
from typing import Dict, Optional

TOPIC_ALIASES = {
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
    "sci fi": "science fiction",
    "nonfiction": "non fiction",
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

GENERIC_BOOK_QUERY_HINTS = {
    "book",
    "books",
    "textbook",
    "textbooks",
    "recommendation",
    "recommendations",
    "suggestion",
    "suggestions",
    "beginner",
    "popular",
    "best",
    "good",
    "something",
    "anything",
}


def _find(pattern: str, text: str) -> Optional[str]:
    match = re.search(pattern, text, flags=re.IGNORECASE)
    return match.group(1).strip() if match else None


def _clean_book_title(candidate: Optional[str]) -> Optional[str]:
    if not candidate:
        return None

    cleaned = candidate.strip(" \t\r\n.,!?;:\"'()[]{}")
    cleaned = re.sub(r"\s+", " ", cleaned)

    cleaned = re.sub(
        r"^(?:please|can you|could you|would you|i need|need|i want|want|find|search(?: catalog)?|look up|lookup|show me|do you have)\s+",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\s+(?:please|thanks|thank you)$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\s+(?:recommendations?|suggestions?)$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\s+(?:available|availability|in stock|on shelf)$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\s+(?:book|books|textbook|textbooks)$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\s+by\s+[a-z][a-z\s.'-]{2,80}$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = cleaned.strip(" \t\r\n.,!?;:\"'()[]{}")

    lowered = cleaned.lower()
    topic_like = any(re.search(rf"\b{re.escape(hint)}\b", lowered) for hint in TOPIC_HINTS)
    generic_like = any(re.search(rf"\b{re.escape(token)}\b", lowered) for token in GENERIC_BOOK_QUERY_HINTS)
    if lowered in {
        "",
        "book",
        "books",
        "textbook",
        "textbooks",
        "catalog",
        "recommendation",
        "recommendations",
        "more",
        "another",
        "one",
        "maybe",
        "for me",
        "me something",
    }:
        return None
    if generic_like and topic_like:
        return None
    if re.match(r"^(?:there|a|an)\s+(?:anything|something)\b", lowered):
        return None
    if re.match(r"^(?:a|an)\s+", lowered) and topic_like:
        return None
    if re.search(r"\b(?:on|for|about)\s+[a-z0-9]", lowered) and topic_like and generic_like:
        return None
    if lowered.startswith(("books ", "book ", "recommendation ", "recommendations ")):
        return None
    return cleaned


def _is_operational_topic_phrase(value: str) -> bool:
    normalized = re.sub(r"\s+", " ", str(value or "").strip().lower())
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


def _extract_book_title(text: str) -> Optional[str]:
    patterns = [
        r'"([^"]{2,120})"',
        r"'([^']{2,120})'",
        r"\bshow me\s+([a-z0-9][a-z0-9\s:&,\-']{2,120})",
        r"\b(?:is there\s+(?:a|any)\s+)?(?:book|title|textbook)\s+(?:called|named)\s+([a-z0-9][a-z0-9\s:&,\-']{2,120})",
        r"\b(?:book|title|textbook)\s+(?:called\s+)?([a-z0-9][a-z0-9\s:&,\-']{2,120})",
        r"\b(?:find|search(?:\s+catalog)?|look\s*up|lookup)\s+(?:for\s+)?([a-z0-9][a-z0-9\s:&,\-']{2,120})",
        r"\b(?:is|was|were)\s+([a-z0-9][a-z0-9\s:&,\-']{2,120})\s+(?:available|in stock|on shelf)\b",
        r"\bcan i borrow\s+([a-z0-9][a-z0-9\s:&,\-']{2,120})",
        r"\bdo\s+you\s+have\s+([a-z0-9][a-z0-9\s:&,\-']{2,120})",
        r"\b(?:need|want)\s+([a-z0-9][a-z0-9\s:&,\-']{2,120})\s+(?:textbook|book)\s+recommendations?\b",
    ]

    for pattern in patterns:
        candidate = _find(pattern, text)
        cleaned = _clean_book_title(candidate)
        if cleaned:
            return cleaned
    return None


def _extract_topic(text: str) -> Optional[str]:
    normalized = str(text or "").strip().lower()
    if not normalized:
        return None
    normalized = re.sub(r"\bavaliability\b", "availability", normalized)
    normalized = re.sub(r"\bavailablity\b", "availability", normalized)
    normalized = re.sub(r"\bpsycology\b", "psychology", normalized)
    normalized = re.sub(r"\bpsycholgy\b", "psychology", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()

    for alias, canonical in TOPIC_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", normalized):
            return canonical

    for hint in TOPIC_HINTS:
        if re.search(rf"\b{re.escape(hint)}\b", normalized):
            return hint

    match = re.search(r"\b(?:on|for|about)\s+([a-z0-9][a-z0-9\s&-]{2,80})", normalized)
    if match:
        phrase = match.group(1)
        phrase = re.sub(r"\b([a-z0-9]{4,})books?\b", r"\1", phrase)
        phrase = re.sub(r"\b(?:please|pls)\b", " ", phrase)
        phrase = re.sub(r"\s+", " ", phrase).strip(" ?.,")
        phrase = re.split(r"\b(?:book|books|recommend|recommendation|available|availability)\b", phrase)[0].strip(" ?.,")
        if phrase:
            topic = TOPIC_ALIASES.get(phrase, phrase)
            if _is_operational_topic_phrase(topic):
                return None
            return topic
    return None


def extract_entities(text: str) -> Dict[str, object]:
    normalized = str(text or "").strip()
    if not normalized:
        return {
            "studentNumber": None,
            "loanId": None,
            "bookId": None,
            "bookTitle": None,
            "topic": None,
            "fineId": None,
            "amount": None,
        }

    student_number = _find(r"\b(?:student\s*(?:id|number)?\s*[:#]?\s*)([a-z]{0,3}\d{5,12})\b", normalized)
    if not student_number:
        student_number = _find(r"\b([a-z]{0,3}\d{5,12})\b", normalized)

    loan_id = _find(r"\bloan\s*(?:id)?\s*[:#]?\s*(\d+)\b", normalized)
    book_id = _find(r"\bbook\s*(?:id)?\s*[:#]?\s*(\d+)\b", normalized)
    fine_id = _find(r"\bfine\s*(?:id)?\s*[:#]?\s*(\d+)\b", normalized)

    amount = _find(r"\b(?:aed|usd|inr|rm|\$)\s*([0-9]+(?:\.[0-9]{1,2})?)\b", normalized)
    if not amount:
        amount = _find(r"\b([0-9]+(?:\.[0-9]{1,2})?)\s*(?:aed|usd|inr|rm)\b", normalized)

    book_title = _extract_book_title(normalized)
    topic = _extract_topic(normalized)

    return {
        "studentNumber": student_number,
        "loanId": int(loan_id) if loan_id else None,
        "bookId": int(book_id) if book_id else None,
        "bookTitle": book_title,
        "topic": topic,
        "fineId": int(fine_id) if fine_id else None,
        "amount": float(amount) if amount else None,
    }
