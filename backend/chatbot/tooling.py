import re
from typing import Any, Dict, List, Optional


TOOL_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "name": "search_catalog",
        "description": "Search the library catalog by title/topic and return matching books.",
        "parameters": {
            "type": "object",
            "properties": {
                "book_title": {"type": "string"},
                "query": {"type": "string"},
            },
            "required": [],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": "check_availability",
        "description": "Check availability/in-stock counts for a title or topic query.",
        "parameters": {
            "type": "object",
            "properties": {
                "book_title": {"type": "string"},
                "query": {"type": "string"},
            },
            "required": [],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": "recommendation_request",
        "description": "Return recommended books for a topic or free-text query.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
            },
            "required": [],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": "book_info_request",
        "description": "Return a concise summary/details for a book title.",
        "parameters": {
            "type": "object",
            "properties": {
                "book_title": {"type": "string"},
            },
            "required": ["book_title"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": "search_events",
        "description": "Search LMS events and workshops by topic/date and return matching items.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
            },
            "required": [],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": "search_news",
        "description": "Search LMS news and announcements and return matching items.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
            },
            "required": [],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": "search_videos",
        "description": "Search LMS learning videos and tutorials and return matching items.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
            },
            "required": [],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": "renew_loan",
        "description": "Renew a loan by loan id for the authenticated user.",
        "parameters": {
            "type": "object",
            "properties": {
                "loan_id": {"type": "integer"},
            },
            "required": ["loan_id"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": "account_status",
        "description": "Show current account loan/fine status for the authenticated user.",
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": "help_faq",
        "description": "Provide help/topics for supported chatbot operations.",
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": "greeting",
        "description": "Greeting exchange.",
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": "courtesy_reply",
        "description": "Handle thanks/courtesy utterances.",
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": "clarify_request",
        "description": "Ask a clarifying question when required fields are missing or intent is uncertain.",
        "parameters": {
            "type": "object",
            "properties": {
                "missing": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "reason": {"type": "string"},
            },
            "required": [],
            "additionalProperties": False,
        },
        "strict": True,
    },
]


TOOL_BY_NAME = {tool["name"]: tool for tool in TOOL_DEFINITIONS}

INTENT_TO_TOOL = {
    "search_catalog": "search_catalog",
    "check_availability_stock": "check_availability",
    "recommendation_request": "recommendation_request",
    "book_info_request": "book_info_request",
    "search_events": "search_events",
    "search_news": "search_news",
    "search_videos": "search_videos",
    "renewal_request": "renew_loan",
    "account_status": "account_status",
    "help_faq": "help_faq",
    "greeting": "greeting",
    "courtesy_reply": "courtesy_reply",
    "fallback": "clarify_request",
}

ACTION_INTENTS = {
    "search_catalog",
    "check_availability_stock",
    "recommendation_request",
    "book_info_request",
    "search_events",
    "search_news",
    "search_videos",
    "renewal_request",
    "account_status",
}

ACTION_TOOLS = {
    "search_catalog",
    "check_availability",
    "recommendation_request",
    "book_info_request",
    "search_events",
    "search_news",
    "search_videos",
    "renew_loan",
    "account_status",
}


def _is_multi_intent_text(text: str) -> bool:
    normalized = str(text or "").strip().lower()
    if not normalized:
        return False
    # Conditional instructions are not multi-action execution requests.
    if re.match(r"^(if|when)\s+you\b", normalized):
        return False
    actionable = re.compile(
        r"\b(recommend|suggest|find|search|show me|do you have|is .* available|what should i read|"
        r"renew|account status|latest arrivals?|new additions?|events?|news|announcements?|videos?)\b"
    )
    segments = [segment.strip() for segment in re.split(r"[?.!]+", normalized) if segment.strip()]
    actionable_segments = [segment for segment in segments if actionable.search(segment)]
    if len(actionable_segments) >= 2:
        return True
    if len(segments) == 1 and (" and " in normalized or ";" in normalized):
        return len(actionable.findall(normalized)) >= 2
    return False


def _is_value_type_ok(value: Any, schema_type: str) -> bool:
    if schema_type == "string":
        return isinstance(value, str)
    if schema_type == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if schema_type == "array":
        return isinstance(value, list)
    if schema_type == "object":
        return isinstance(value, dict)
    if schema_type == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if schema_type == "boolean":
        return isinstance(value, bool)
    return True


def validate_tool_call(name: str, arguments: Dict[str, Any]) -> List[str]:
    tool = TOOL_BY_NAME.get(name)
    if not tool:
        return [f"Unknown tool: {name}"]
    parameters = tool.get("parameters", {})
    properties = parameters.get("properties", {})
    required = parameters.get("required", [])
    allow_additional = bool(parameters.get("additionalProperties", True))

    errors: List[str] = []
    for req in required:
        value = arguments.get(req)
        if value is None:
            errors.append(f"Missing required field: {req}")
        elif isinstance(value, str) and not value.strip():
            errors.append(f"Missing required field: {req}")

    for key, value in arguments.items():
        if key not in properties:
            if not allow_additional:
                errors.append(f"Unexpected field: {key}")
            continue
        schema = properties.get(key, {})
        field_type = schema.get("type")
        if field_type and not _is_value_type_ok(value, field_type):
            errors.append(f"Invalid type for {key}: expected {field_type}")
            continue
        if field_type == "array":
            item_schema = schema.get("items", {})
            item_type = item_schema.get("type")
            if item_type:
                for item in value:
                    if not _is_value_type_ok(item, item_type):
                        errors.append(f"Invalid array item type for {key}: expected {item_type}")
                        break
    return errors


def _missing_from_errors(errors: List[str]) -> List[str]:
    missing: List[str] = []
    prefix = "Missing required field: "
    for err in errors:
        if err.startswith(prefix):
            missing.append(err[len(prefix):].strip())
    return missing


def _args_for_tool(name: str, *, entities: Dict[str, Any], text: str, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    context = context or {}
    book_title = str(entities.get("bookTitle") or "").strip()
    topic = str(entities.get("topic") or "").strip()
    query_text = str(text or "").strip()
    if name in {"search_catalog", "check_availability"}:
        args: Dict[str, Any] = {}
        if book_title:
            args["book_title"] = book_title
        if query_text:
            args["query"] = query_text
        elif topic:
            args["query"] = f"{topic} books"
        return args
    if name == "recommendation_request":
        if query_text:
            return {"query": query_text}
        if topic:
            return {"query": f"{topic} books"}
        return {}
    if name in {"search_events", "search_news", "search_videos"}:
        if query_text:
            return {"query": query_text}
        return {}
    if name == "book_info_request":
        return {"book_title": book_title} if book_title else {}
    if name == "renew_loan":
        loan_id = entities.get("loanId")
        if not isinstance(loan_id, int):
            if str(context.get("lastActionName") or "") in {"account_status", "renew_loan"}:
                fallback_loan_id = context.get("lastSelectedLoanId")
                if isinstance(fallback_loan_id, int):
                    loan_id = fallback_loan_id
                else:
                    loan_ids = [item for item in (context.get("lastLoanIds") or []) if isinstance(item, int)]
                    if len(loan_ids) == 1:
                        loan_id = loan_ids[0]
        if isinstance(loan_id, int):
            return {"loan_id": loan_id}
        return {}
    return {}


def plan_tool_call(
    *,
    intent: str,
    entities: Dict[str, Any],
    text: str,
    context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    policy = "required_action_tool" if intent in ACTION_INTENTS else "auto"
    name = INTENT_TO_TOOL.get(intent, "clarify_request")
    policy_enforced = False
    policy_notes: List[str] = []

    if policy == "required_action_tool" and name not in ACTION_TOOLS:
        name = "clarify_request"
        policy_enforced = True
        policy_notes.append("Intent required an action tool; fallback tool blocked.")

    arguments = _args_for_tool(name, entities=entities, text=text, context=context)
    if name == "clarify_request" and not arguments and _is_multi_intent_text(text):
        arguments = {
            "missing": ["single_request"],
            "reason": "multiple_requests_detected",
        }
    errors = validate_tool_call(name, arguments)
    missing = _missing_from_errors(errors)
    if errors:
        policy_enforced = True
        policy_notes.append("Tool schema validation failed; switching to clarify_request.")
        clarify_args = {"missing": missing, "reason": "; ".join(errors)}
        return {
            "name": "clarify_request",
            "arguments": clarify_args,
            "strict": True,
            "policy": policy,
            "policy_enforced": policy_enforced,
            "policy_notes": policy_notes,
            "validation_errors": errors,
            "missing": missing,
        }

    return {
        "name": name,
        "arguments": arguments,
        "strict": True,
        "policy": policy,
        "policy_enforced": policy_enforced,
        "policy_notes": policy_notes,
        "validation_errors": [],
        "missing": missing,
    }
