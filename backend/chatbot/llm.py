import json
import logging
import os
import re
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit, urlunsplit
from typing import Any, Dict, Iterable, List, Optional

from django.conf import settings


logger = logging.getLogger(__name__)
_LLM_COOLDOWN_UNTIL = 0.0


def _env_or_setting(name: str, default: str = "") -> str:
    value = os.getenv(name, "")
    if value:
        return value
    return str(getattr(settings, name, default))


def llm_enabled() -> bool:
    enabled = str(getattr(settings, "CHATBOT_LLM_ENABLED", False)).lower() in {"1", "true", "yes", "on"}
    if not enabled:
        return False
    base_url = _env_or_setting("OPENAI_BASE_URL", "https://api.openai.com")
    if _is_ollama_base_url(base_url):
        # Local Ollama can run without provider API keys.
        return True
    return bool(_env_or_setting("OPENAI_API_KEY"))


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


def _extract_chat_completion_text(response_body: Dict[str, Any]) -> str:
    choices = response_body.get("choices")
    if not isinstance(choices, list) or not choices:
        return ""
    first = choices[0] if isinstance(choices[0], dict) else {}
    message = first.get("message") if isinstance(first, dict) else {}
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    if isinstance(content, str) and content.strip():
        return content.strip()
    if isinstance(content, list):
        parts: List[str] = []
        for item in content:
            if not isinstance(item, dict):
                continue
            text = item.get("text")
            if isinstance(text, str) and text.strip():
                parts.append(text.strip())
        joined = "\n".join(parts).strip()
        if joined:
            return joined
    return ""


def _is_gemini_openai_compat(base_url: str) -> bool:
    normalized = str(base_url or "").rstrip("/").lower()
    return (
        "generativelanguage.googleapis.com" in normalized
        and "/openai" in normalized
    )


def _is_ollama_base_url(base_url: str) -> bool:
    normalized = str(base_url or "").rstrip("/").lower()
    return ("localhost:11434" in normalized) or ("127.0.0.1:11434" in normalized) or (
        "host.docker.internal:11434" in normalized
    )


def _use_chat_completions_api(base_url: str) -> bool:
    # Explicit override takes precedence.
    mode = str(_env_or_setting("CHATBOT_LLM_API_MODE", "")).strip().lower()
    if mode in {"chat", "chat_completions", "completions"}:
        return True
    if mode == "responses":
        return False
    # Provider defaults.
    if _is_gemini_openai_compat(base_url):
        return True
    if _is_ollama_base_url(base_url):
        return True
    return False


def _normalize_ollama_base_url(base_url: str) -> str:
    raw = str(base_url or "").strip().rstrip("/")
    if not raw:
        return "http://host.docker.internal:11434/v1"
    parts = urlsplit(raw)
    path = parts.path or ""
    if path.endswith("/v1") or path == "/v1":
        return raw
    if not path:
        path = "/v1"
    else:
        path = path.rstrip("/") + "/v1"
    return urlunsplit((parts.scheme, parts.netloc, path, parts.query, parts.fragment))


def _retryable_status(status: int) -> bool:
    return status in {408, 409, 425, 429, 500, 502, 503, 504}


def _retry_after_seconds(exc: urllib.error.HTTPError, default_seconds: float = 0.0) -> float:
    try:
        header = exc.headers.get("Retry-After")
        if header:
            value = float(str(header).strip())
            if value > 0:
                return value
    except Exception:
        pass
    return max(0.0, default_seconds)


def _llm_cooldown_active() -> bool:
    return time.monotonic() < _LLM_COOLDOWN_UNTIL


def _activate_llm_cooldown(seconds: float) -> None:
    global _LLM_COOLDOWN_UNTIL
    if seconds <= 0:
        return
    _LLM_COOLDOWN_UNTIL = max(_LLM_COOLDOWN_UNTIL, time.monotonic() + seconds)


def should_attempt_llm(
    *,
    predicted_intent: str,
    action_ok: bool,
) -> bool:
    if not llm_enabled():
        return False
    if _llm_cooldown_active():
        return False
    if action_ok and predicted_intent in {"check_availability_stock", "account_status"}:
        # Deterministic tool output is already precise and does not need model paraphrasing.
        return False
    return True


def _grounding_facts(action_data: Dict[str, Any], *, limit: int = 5) -> List[str]:
    facts: List[str] = []
    results = action_data.get("results", [])
    if isinstance(results, list):
        for item in results[:limit]:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or "").strip()
            author = str(item.get("author") or "").strip()
            available = item.get("available_copies")
            if title and author and available is not None:
                facts.append(f"{title} by {author} ({available} available)")
            elif title and author:
                facts.append(f"{title} by {author}")
            elif title:
                facts.append(title)

    matched_title = str(action_data.get("matched_title") or "").strip()
    if matched_title and matched_title not in facts:
        facts.insert(0, matched_title)

    if action_data.get("error_code"):
        facts.append(f"error_code={action_data.get('error_code')}")
    return facts[:limit]


def _sanitize_generated_reply(
    generated: str,
    *,
    action_name: str,
    base_reply: str,
    action_ok: bool,
    action_data: Dict[str, Any],
) -> Optional[str]:
    text = str(generated or "").strip()
    if not text:
        return None
    # Keep responses concise and predictable for UI rendering.
    if len(text) > 1200:
        text = text[:1197].rstrip() + "..."

    if action_ok:
        facts = _grounding_facts(action_data, limit=3)
        # If generation does not contain grounded entities, keep deterministic reply.
        if facts and not any(fact.lower() in text.lower() for fact in facts):
            return base_reply

        # Guard against incomplete generations like "Title is".
        if re.search(r"\b(is|are|was|were|about|on|for|with|by|to|of)\s*$", text.lower()):
            return base_reply
        if action_name == "book_info_request" and len(text.split()) < 8:
            return base_reply
    else:
        # For failed actions, preserve deterministic policy-safe fallback wording.
        text = base_reply
    return text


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
    if _llm_cooldown_active():
        return None

    model = _env_or_setting("CHATBOT_LLM_MODEL", "gpt-5-mini")
    timeout_seconds = float(_env_or_setting("CHATBOT_LLM_TIMEOUT_SECONDS", "8"))
    max_output_tokens = int(_env_or_setting("CHATBOT_LLM_MAX_OUTPUT_TOKENS", "220"))
    max_retries = max(0, int(_env_or_setting("CHATBOT_LLM_MAX_RETRIES", "2")))
    retry_base_seconds = max(0.05, float(_env_or_setting("CHATBOT_LLM_RETRY_BASE_SECONDS", "0.35")))
    rate_limit_cooldown_seconds = max(1.0, float(_env_or_setting("CHATBOT_LLM_RATE_LIMIT_COOLDOWN_SECONDS", "45")))
    api_key = _env_or_setting("OPENAI_API_KEY")
    base_url = _env_or_setting("OPENAI_BASE_URL", "https://api.openai.com")
    local_ollama = _is_ollama_base_url(base_url)
    if local_ollama:
        base_url = _normalize_ollama_base_url(base_url)
    use_chat_completions = _use_chat_completions_api(base_url)
    if use_chat_completions:
        endpoint = f"{base_url.rstrip('/')}/chat/completions"
    else:
        endpoint = f"{base_url.rstrip('/')}/v1/responses"

    if local_ollama:
        system_prompt = (
            "You are a library assistant. Use only provided facts. "
            "Do not invent details. Keep response short and concrete."
        )
        payload_context = {
            "user_message": str(user_text or "")[:280],
            "predicted_intent": predicted_intent,
            "action_ok": action_ok,
            "base_reply": base_reply[:500],
            "grounding_facts": _grounding_facts(action_data, limit=4),
            "action_error": action_error[:200] if action_error else "",
        }
    else:
        system_prompt = (
            "You are a technical library assistant. Use only the structured backend result provided. "
            "Do not invent policies, fines, due dates, inventory counts, or account state. "
            "When results exist, mention concrete titles from tool output. "
            "Keep replies concise and operational. If action failed or data is missing, ask one precise follow-up question."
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
            "grounding_facts": _grounding_facts(action_data),
            "conversation_tail": _conversation_tail(history_messages),
        }

    if use_chat_completions:
        request_payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": json.dumps(payload_context, ensure_ascii=True),
                },
            ],
            "max_tokens": max_output_tokens,
            "temperature": 0.2,
        }
    else:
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
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(
        endpoint,
        data=data,
        method="POST",
        headers=headers,
    )

    body: Dict[str, Any] = {}
    for attempt in range(max_retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
                body_raw = resp.read().decode("utf-8")
                body = json.loads(body_raw) if body_raw else {}
            break
        except urllib.error.HTTPError as exc:
            status = int(exc.code or 0)
            if status == 429:
                retry_after = _retry_after_seconds(exc, default_seconds=retry_base_seconds * (attempt + 1))
                _activate_llm_cooldown(max(rate_limit_cooldown_seconds, retry_after))
            if attempt < max_retries and _retryable_status(status):
                retry_after = _retry_after_seconds(exc, default_seconds=(retry_base_seconds * (2**attempt)))
                time.sleep(min(3.0, retry_after))
                continue
            logger.warning("LLM HTTP error: status=%s", status)
            return None
        except Exception:
            if attempt < max_retries:
                time.sleep(min(3.0, retry_base_seconds * (2**attempt)))
                continue
            logger.exception("LLM call failed")
            return None

    if use_chat_completions:
        generated = _extract_chat_completion_text(body)
    else:
        generated = _extract_output_text(body)
    if not generated:
        return None
    return _sanitize_generated_reply(
        generated,
        action_name=str(action.get("name") or ""),
        base_reply=base_reply,
        action_ok=action_ok,
        action_data=action_data,
    )
