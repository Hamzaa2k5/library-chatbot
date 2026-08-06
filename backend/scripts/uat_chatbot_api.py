import json
import time
import urllib.error
import urllib.request


API_BASE = "http://127.0.0.1:8000"


def _post(path, payload, token=None):
    data = json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(
        f"{API_BASE}{path}",
        data=data,
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            body = resp.read().decode("utf-8")
            return resp.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8") if exc.fp else ""
        try:
            return exc.code, json.loads(body) if body else {}
        except json.JSONDecodeError:
            return exc.code, {"detail": body}


def _get(path, token=None):
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(f"{API_BASE}{path}", headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            body = resp.read().decode("utf-8")
            return resp.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8") if exc.fp else ""
        try:
            return exc.code, json.loads(body) if body else {}
        except json.JSONDecodeError:
            return exc.code, {"detail": body}


def main():
    unique = str(int(time.time()))
    username = f"chat_uat_{unique}"
    email = f"{username}@example.com"
    password = "UatPass123!"

    print("1) Register chatbot UAT user...")
    status, body = _post(
        "/api/auth/register/",
        {"username": username, "email": email, "password": password},
    )
    print("   status:", status)
    if status != 201:
        raise SystemExit(f"Register failed: {status} {body}")

    print("2) Login chatbot UAT user...")
    status, login = _post("/api/auth/login/", {"username": username, "password": password})
    print("   status:", status)
    access = login.get("access")
    if status != 200 or not access:
        raise SystemExit(f"Login failed: {status} {login}")

    print("3) Predict intent endpoint...")
    status, pred = _post("/api/v1/ml/predict-intent/", {"text": "how can you help?"})
    print("   status:", status, "intent:", pred.get("intent"))
    if status != 200 or "intent" not in pred:
        raise SystemExit(f"Predict failed: {status} {pred}")

    print("4) Chat endpoint (first turn)...")
    status, chat_1 = _post("/api/v1/ml/chat/", {"text": "help"}, token=access)
    print("   status:", status, "intent:", chat_1.get("intent"))
    session_id = chat_1.get("session_id")
    if status != 200 or not session_id:
        raise SystemExit(f"Chat first turn failed: {status} {chat_1}")
    if "llm_used" not in chat_1:
        raise SystemExit("Chat response missing llm_used field.")
    tool_1 = chat_1.get("tool_call") or {}
    if not isinstance(tool_1, dict) or not tool_1.get("strict"):
        raise SystemExit("Chat response missing strict tool_call contract.")

    print("5) Chat endpoint (second turn with same session)...")
    status, chat_2 = _post(
        "/api/v1/ml/chat/",
        {"text": "show my loans and fines", "session_id": session_id},
        token=access,
    )
    print("   status:", status, "followup:", chat_2.get("needs_followup"))
    if status != 200:
        raise SystemExit(f"Chat second turn failed: {status} {chat_2}")
    if "tool_call" not in chat_2:
        raise SystemExit("Chat response missing tool_call metadata.")

    print("6) Greeting flow...")
    status, greet = _post(
        "/api/v1/ml/chat/",
        {"text": "hello there", "session_id": session_id},
        token=access,
    )
    print("   status:", status, "intent:", greet.get("intent"))
    if status != 200:
        raise SystemExit(f"Greeting flow failed: {status} {greet}")

    print("7) Recommendation flow...")
    status, rec = _post(
        "/api/v1/ml/chat/",
        {"text": "recommend me some books", "session_id": session_id},
        token=access,
    )
    print("   status:", status, "intent:", rec.get("intent"))
    if status != 200:
        raise SystemExit(f"Recommendation flow failed: {status} {rec}")
    rec_action_data = rec.get("action_data") or {}
    if not rec_action_data.get("grounded"):
        raise SystemExit("Recommendation response is not marked grounded.")
    if len(rec_action_data.get("evidence") or []) == 0:
        raise SystemExit("Recommendation response missing evidence entries.")

    print("7b) Latest arrivals flow...")
    status, latest = _post(
        "/api/v1/ml/chat/",
        {"text": "what are the latest arrivals", "session_id": session_id},
        token=access,
    )
    print("   status:", status, "intent:", latest.get("intent"))
    if status != 200 or latest.get("intent") != "recommendation_request":
        raise SystemExit(f"Latest arrivals flow failed: {status} {latest}")

    print("7c) Vague follow-up flow...")
    status, followup = _post(
        "/api/v1/ml/chat/",
        {"text": "show me", "session_id": session_id},
        token=access,
    )
    print("   status:", status, "intent:", followup.get("intent"))
    if status != 200 or followup.get("intent") == "fallback":
        raise SystemExit(f"Follow-up flow failed: {status} {followup}")

    print("8) Session history endpoint...")
    status, history = _get(f"/api/v1/ml/sessions/{session_id}/history/", token=access)
    print("   status:", status, "message_count:", len(history.get("messages", [])))
    if status != 200:
        raise SystemExit(f"History failed: {status} {history}")
    if len(history.get("messages", [])) < 8:
        raise SystemExit("History returned fewer messages than expected.")

    print("Chatbot UAT OK")


if __name__ == "__main__":
    main()
