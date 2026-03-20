import re
from typing import Dict, Optional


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
    cleaned = cleaned.strip(" \t\r\n.,!?;:\"'()[]{}")

    lowered = cleaned.lower()
    if lowered in {
        "",
        "book",
        "books",
        "textbook",
        "textbooks",
        "catalog",
        "recommendation",
        "recommendations",
    }:
        return None
    return cleaned


def _extract_book_title(text: str) -> Optional[str]:
    patterns = [
        r'"([^"]{2,120})"',
        r"'([^']{2,120})'",
        r"\b(?:book|title|textbook)\s+(?:called\s+)?([a-z0-9][a-z0-9\s:&,\-']{2,120})",
        r"\b(?:find|search(?:\s+catalog)?|look\s*up|lookup)\s+(?:for\s+)?([a-z0-9][a-z0-9\s:&,\-']{2,120})",
        r"\bdo\s+you\s+have\s+([a-z0-9][a-z0-9\s:&,\-']{2,120})",
        r"\b(?:need|want)\s+([a-z0-9][a-z0-9\s:&,\-']{2,120})\s+(?:textbook|book)\s+recommendations?\b",
    ]

    for pattern in patterns:
        candidate = _find(pattern, text)
        cleaned = _clean_book_title(candidate)
        if cleaned:
            return cleaned
    return None


def extract_entities(text: str) -> Dict[str, object]:
    normalized = str(text or "").strip()
    if not normalized:
        return {
            "studentNumber": None,
            "loanId": None,
            "bookId": None,
            "bookTitle": None,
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

    return {
        "studentNumber": student_number,
        "loanId": int(loan_id) if loan_id else None,
        "bookId": int(book_id) if book_id else None,
        "bookTitle": book_title,
        "fineId": int(fine_id) if fine_id else None,
        "amount": float(amount) if amount else None,
    }
