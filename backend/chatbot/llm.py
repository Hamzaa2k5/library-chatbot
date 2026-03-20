import json
import logging
import os
import urllib.error
import urllib.request
from typing import Any, Dict, Iterable, List, Optional

from django.conf import settings


logger = logging.getLogger(__name__)


def _env_or_setting(name: str, default: str = "") -> str:
    value = os.getenv(name, "")
    if value:
        return value
    return str(getattr(settings, name, default))


def llm_enabled() -> bool:
    enabled = str(getattr(settings, "CHATBOT_LLM_ENABLED", False)).lower() in {"1", "true", "yes", "on"}
    return enabled and bool(_env_or_setting("OPENAI_API_KEY"))


def _compact_action_data(action_data: Dict[str, Any]) -> Dict[str, Any]:
    compact = dict(action_data or {})
    results = compact.get("results")
    if isinstance(results, list) and len(results) > 5:
        compact["results"] = results[:5]
        compact["results_truncated"] = True
    return compact


def _conversation_tail(history_messages: Iterable[Any], max_items: int = 6) -> List[Dict[str, str]]:
    tail: List[Dict[str, str]] = []
    messages = list(history_messages)[-max_items:]
    for message in messages:
        role = getattr(message, "role", "ASSISTANT").lower()
        text = (getattr(message, "text", "") or "").strip()
        if not text:
            continue
        tail.append({"role": role, "text": text[:400]})
    return tail


def _extract_output_text(response_body: Dict[str, Any]) -> str:
    output_text = response_body.get("output_text")
    if isinstance(output_text, str) and output_text.strip():
        return output_text.strip()

    output = response_body.get("output", [])
    if isinstance(output, list):
        for item in output:
            contents = item.get("content", []) if isinstance(item, dict) else []
            for content in contents:
                if not isinstance(content, dict):
                    continue
                text = content.get("text")
                if isinstance(text, str) and text.strip():
                    return text.strip()
    return ""


def generate_llm_reply(
    *,
    user_text: str,
    base_reply: str,
    predicted_intent: str,
    entities: Dict[str, Any],
    action: Dict[str, Any],
    action_ok: bool,
    action_data: Dict[str, Any],
    action_error: str,
    history_messages: Iterable[Any],
) -> Optional[str]:
    if not llm_enabled():
        return None

    model = _env_or_setting("CHATBOT_LLM_MODEL", "gpt-5-mini")
    timeout_seconds = float(_env_or_setting("CHATBOT_LLM_TIMEOUT_SECONDS", "8"))
    max_output_tokens = int(_env_or_setting("CHATBOT_LLM_MAX_OUTPUT_TOKENS", "220"))
    api_key = _env_or_setting("OPENAI_API_KEY")
    base_url = _env_or_setting("OPENAI_BASE_URL", "https://api.openai.com")
    endpoint = f"{base_url.rstrip('/')}/v1/responses"

    system_prompt = (
        "You are a library assistant. Use only the structured backend result provided. "
        "Do not invent policies, fines, due dates, or availability. Keep the answer practical, clear, and concise. "
        "If the action failed or fields are missing, ask one precise follow-up question."
    )

    payload_context = {
        "user_message": user_text,
        "predicted_intent": predicted_intent,
        "entities": entities,
        "action": action,
        "action_ok": action_ok,
        "action_data": _compact_action_data(action_data),
        "action_error": action_error,
        "base_reply": base_reply,
        "conversation_tail": _conversation_tail(history_messages),
    }

    request_payload = {
        "model": model,
        "input": [
            {
                "role": "system",
                "content": [{"type": "input_text", "text": system_prompt}],
            },
            {
                "role": "user",
                "content": [
                    {
                        "type": "input_text",
                        "text": json.dumps(payload_context, ensure_ascii=True),
                    }
                ],
            },
        ],
        "max_output_tokens": max_output_tokens,
    }

    data = json.dumps(request_payload).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=data,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
            body_raw = resp.read().decode("utf-8")
            body = json.loads(body_raw) if body_raw else {}
    except urllib.error.HTTPError as exc:
        logger.warning("LLM HTTP error: status=%s", exc.code)
        return None
    except Exception:
        logger.exception("LLM call failed")
        return None

    generated = _extract_output_text(body)
    if not generated:
        return None
    return generated

