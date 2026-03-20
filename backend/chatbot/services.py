import re
from decimal import Decimal
from typing import Any, Dict, Iterable, List, Tuple

from django.db.models import Q, Sum
from django.utils import timezone

from catalog.models import Book, BookCopy
from circulation.models import Loan
from circulation.services import renew_loan
from fines.models import Fine


FOLLOWUP_FIELDS = ("studentNumber", "loanId", "bookId", "bookTitle", "fineId", "amount")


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


def merge_context_entities(
    entities: Dict[str, Any],
    context: Dict[str, Any],
    allowed_keys: Iterable[str] = FOLLOWUP_FIELDS,
) -> Dict[str, Any]:
    merged = dict(entities)
    for key in allowed_keys:
        if merged.get(key) is None and context.get(key) is not None:
            merged[key] = context[key]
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
    return updated


def resolve_intent_with_rules(
    *,
    text: str,
    predicted_intent: str,
    fallback_used: bool,
    entities: Dict[str, Any],
) -> str:
    if predicted_intent and predicted_intent != "fallback" and not fallback_used:
        return predicted_intent

    normalized = str(text or "").strip().lower()
    if not normalized:
        return "fallback"

    if re.search(r"\b(hello|hi|hey|good morning|good afternoon|good evening)\b", normalized):
        if len(normalized.split()) <= 8:
            return "greeting"

    if re.search(r"\b(renew|extend)\b", normalized):
        if entities.get("loanId") is not None or "loan" in normalized:
            return "renewal_request"

    if re.search(
        r"\b(account status|my loans?|my fines?|what do i owe|due dates?|loan status|fines status)\b",
        normalized,
    ):
        return "account_status"

    if re.search(r"\b(recommend|suggest|recommendations?)\b", normalized):
        return "recommendation_request"

    has_search_keyword = bool(
        re.search(r"\b(find|search|lookup|look up|catalog|book)\b", normalized)
    )
    has_availability_keyword = bool(
        re.search(r"\b(available|availability|in stock|on shelf|do you have|have)\b", normalized)
    )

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
    if intent == "greeting":
        return {"name": "greeting", "missing": []}

    if intent == "search_catalog":
        missing = [] if entities.get("bookTitle") else ["bookTitle"]
        return {"name": "search_catalog", "missing": missing}

    if intent == "recommendation_request":
        return {"name": "recommendation_request", "missing": []}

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


def _catalog_search(book_title: str) -> List[Dict[str, Any]]:
    query = (book_title or "").strip()
    if not query:
        return []

    base_qs = (
        Book.objects.filter(
            Q(title__icontains=query) | Q(author__icontains=query) | Q(isbn__icontains=query)
        )
        .distinct()
        .prefetch_related("copies")[:8]
    )
    books = list(base_qs)
    if not books:
        terms = [
            token
            for token in re.findall(r"[a-z0-9]+", query.lower())
            if len(token) >= 3 and token not in {"book", "books", "textbook", "textbooks", "edition", "latest", "by"}
        ]
        token_filter = Q()
        for term in terms:
            token_filter |= (
                Q(title__icontains=term) | Q(author__icontains=term) | Q(isbn__icontains=term)
            )
        if token_filter:
            books = list(
                Book.objects.filter(token_filter)
                .distinct()
                .prefetch_related("copies")[:8]
            )

    results: List[Dict[str, Any]] = []
    for book in books:
        total_copies = book.copies.count()
        on_shelf = book.copies.filter(status=BookCopy.Status.ON_SHELF).count()
        results.append(
            {
                "id": book.id,
                "title": book.title,
                "author": book.author,
                "isbn": book.isbn,
                "available_copies": on_shelf,
                "total_copies": total_copies,
            }
        )
    return results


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


def execute_action(user, action: Dict[str, Any], entities: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
    name = action["name"]

    if name == "greeting":
        return True, {"greeting": "hello"}, ""

    if name == "help_faq":
        return True, {"help_topics": ["availability", "renewal", "account_status"]}, ""

    if action.get("missing"):
        return False, {"missing": action["missing"]}, "missing_fields"

    if name in {"check_availability", "latest_edition_lookup", "search_catalog"}:
        results = _catalog_search(str(entities.get("bookTitle") or ""))
        return True, {"results": results}, ""

    if name == "recommendation_request":
        suggestions_qs = (
            Book.objects.all()
            .prefetch_related("copies")
            .order_by("-updated_at", "-created_at")[:6]
        )
        suggestions = []
        for book in suggestions_qs:
            suggestions.append(
                {
                    "id": book.id,
                    "title": book.title,
                    "author": book.author,
                    "available_copies": book.copies.filter(status=BookCopy.Status.ON_SHELF).count(),
                }
            )
        return True, {"results": suggestions}, ""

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
        return (
            action_error or "I understood your request, but the action failed.",
            True,
            "Please verify the details and try again.",
        )

    name = action["name"]
    if name in {"check_availability", "latest_edition_lookup"}:
        count = len(action_data.get("results", []))
        return (
            f"Found {count} matching title(s).",
            False,
            "",
        )
    if name == "search_catalog":
        count = len(action_data.get("results", []))
        return (
            f"I found {count} catalog match(es) for your search.",
            False,
            "",
        )
    if name == "recommendation_request":
        count = len(action_data.get("results", []))
        return (
            f"I have {count} recommendation(s) ready for you.",
            False,
            "",
        )
    if name == "greeting":
        return (
            "Hi. I can help with search, availability, renewals, account status, and recommendations.",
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
            "I can help with title availability, loan renewal, and account status checks.",
            False,
            "",
        )

    return (
        "Request processed.",
        False,
        "",
    )
