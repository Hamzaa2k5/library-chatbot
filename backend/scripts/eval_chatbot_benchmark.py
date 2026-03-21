import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

import django


BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from django.contrib.auth.models import User  # noqa: E402
from rest_framework.test import APIClient  # noqa: E402

from accounts.models import Profile  # noqa: E402
from catalog.models import Book, BookCopy  # noqa: E402
from chatbot.retrieval import retrieval_topk_hits  # noqa: E402


REPORT_DIR = BACKEND_DIR / "chatbot" / "eval"
JSON_REPORT = REPORT_DIR / "benchmark_latest.json"
MD_REPORT = REPORT_DIR / "BENCHMARK_REPORT.md"


def _ensure_eval_data() -> None:
    seed_books = [
        {
            "title": "Organic Chemistry",
            "author": "Paula Yurkanis Bruice",
            "isbn": "9780134042282",
            "genre": "Science",
            "summary": "Covers structure, bonding, mechanisms, and synthesis in organic chemistry.",
        },
        {
            "title": "Angels & Demons",
            "author": "Dan Brown",
            "isbn": "9780743493468",
            "genre": "Thriller",
            "summary": "A thriller where Robert Langdon investigates a conspiracy tied to the Illuminati.",
        },
        {
            "title": "Cybersecurity Essentials",
            "author": "Charles Brooks",
            "isbn": "9781119362395",
            "genre": "Cybersecurity",
            "summary": "Foundational security concepts, threat models, and modern cyber defense practices.",
        },
        {
            "title": "Data Science from Scratch",
            "author": "Joel Grus",
            "isbn": "9781492041139",
            "genre": "Data Science",
            "summary": "Practical data science techniques and machine learning fundamentals.",
        },
    ]

    for payload in seed_books:
        book, _ = Book.objects.get_or_create(
            title=payload["title"],
            author=payload["author"],
            defaults=payload,
        )
        if not book.isbn:
            book.isbn = payload["isbn"]
            book.genre = payload["genre"]
            book.summary = payload["summary"]
            book.save(update_fields=["isbn", "genre", "summary", "updated_at"])
        if not book.copies.exists():
            BookCopy.objects.create(
                book=book,
                barcode=f"EVAL-{book.id}-{int(time.time())}",
                status=BookCopy.Status.ON_SHELF,
            )


def _ensure_eval_user() -> User:
    username = "chat_eval_user"
    email = "chat_eval_user@example.com"
    password = "Apply@2024"
    user, created = User.objects.get_or_create(
        username=username,
        defaults={"email": email},
    )
    if created:
        user.set_password(password)
        user.save(update_fields=["password"])
    Profile.objects.get_or_create(user=user, defaults={"role": Profile.Role.STUDENT})
    return user


def _run_chat_cases(client: APIClient) -> Dict[str, Any]:
    cases: List[Dict[str, Any]] = [
        {
            "id": "availability_explicit",
            "text": "Do you have Organic Chemistry by Bruice?",
            "expected_intent": "check_availability_stock",
            "expected_title": "Organic Chemistry",
            "min_results": 1,
        },
        {
            "id": "semantic_misspelled",
            "text": "hey i heard a book named dan browns angles demon something",
            "expected_intent": "search_catalog",
            "expected_title": "Angels & Demons",
            "min_results": 1,
        },
        {
            "id": "latest_arrivals",
            "text": "what are the latest arrivals",
            "expected_intent": "recommendation_request",
            "min_results": 1,
        },
        {
            "id": "topic_books",
            "text": "Science books",
            "expected_intent": "recommendation_request",
            "min_results": 1,
        },
        {
            "id": "topic_recommendation",
            "text": "Recommend me books on cybersecurity",
            "expected_intent": "recommendation_request",
            "min_results": 1,
            "session_group": "recommendations",
        },
        {
            "id": "topic_followup_show_me",
            "text": "show me",
            "expected_intent": "recommendation_request",
            "min_results": 1,
            "session_group": "recommendations",
        },
        {
            "id": "account_status",
            "text": "What is my account status?",
            "expected_intent": "account_status",
        },
    ]

    results: List[Dict[str, Any]] = []
    session_by_group: Dict[str, str] = {}
    latencies: List[float] = []
    intent_hits = 0
    fallback_count = 0
    pass_count = 0

    for case in cases:
        payload = {"text": case["text"]}
        group = case.get("session_group")
        if group and session_by_group.get(group):
            payload["session_id"] = session_by_group[group]

        start = time.perf_counter()
        response = client.post("/api/v1/ml/chat/", payload, format="json")
        latency_ms = (time.perf_counter() - start) * 1000.0
        latencies.append(latency_ms)

        if response.content:
            try:
                body = response.json()
            except ValueError:
                body = {"detail": response.content.decode("utf-8", errors="ignore")[:500]}
        else:
            body = {}
        if group and body.get("session_id"):
            session_by_group[group] = str(body["session_id"])

        intent_ok = body.get("intent") == case.get("expected_intent")
        if intent_ok:
            intent_hits += 1

        matched_title = str(body.get("matched_title") or "")
        expected_title = str(case.get("expected_title") or "")
        title_ok = True
        if expected_title:
            title_ok = matched_title.lower() == expected_title.lower()

        results_count = len((body.get("action_data") or {}).get("results") or [])
        min_results = int(case.get("min_results") or 0)
        results_ok = results_count >= min_results

        status_ok = response.status_code == 200
        case_pass = status_ok and intent_ok and title_ok and results_ok
        if case_pass:
            pass_count += 1

        if bool(body.get("fallback_used")):
            fallback_count += 1

        results.append(
            {
                "id": case["id"],
                "query": case["text"],
                "status_code": response.status_code,
                "latency_ms": round(latency_ms, 2),
                "intent": body.get("intent"),
                "expected_intent": case.get("expected_intent"),
                "intent_ok": intent_ok,
                "matched_title": matched_title or None,
                "expected_title": expected_title or None,
                "title_ok": title_ok,
                "results_count": results_count,
                "min_results": min_results,
                "results_ok": results_ok,
                "fallback_used": bool(body.get("fallback_used")),
                "case_pass": case_pass,
            }
        )

    total = len(cases)
    intent_accuracy = (intent_hits / total) if total else 0.0
    pass_rate = (pass_count / total) if total else 0.0
    fallback_rate = (fallback_count / total) if total else 0.0
    avg_latency = (sum(latencies) / len(latencies)) if latencies else 0.0

    return {
        "cases": results,
        "summary": {
            "total_cases": total,
            "pass_count": pass_count,
            "pass_rate": round(pass_rate, 4),
            "intent_accuracy": round(intent_accuracy, 4),
            "fallback_rate": round(fallback_rate, 4),
            "avg_latency_ms": round(avg_latency, 2),
        },
    }


def _run_retrieval_benchmark() -> Dict[str, Any]:
    pairs = [
        ("organic chemistry textbook", "Organic Chemistry"),
        ("dan brown angles demon book", "Angels & Demons"),
        ("cybersecurity recommendations", "Cybersecurity Essentials"),
    ]
    top1 = retrieval_topk_hits(pairs, top_k=1)
    top3 = retrieval_topk_hits(pairs, top_k=3)
    return {"pairs": pairs, "top1": top1, "top3": top3}


def _write_reports(report: Dict[str, Any]) -> None:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    JSON_REPORT.write_text(json.dumps(report, indent=2), encoding="utf-8")

    summary = report["chat_summary"]
    retrieval = report["retrieval"]
    rows = []
    for case in report["chat_cases"]:
        rows.append(
            "| {id} | {intent} | {expected} | {fallback} | {status} | {pass_} |".format(
                id=case["id"],
                intent=case.get("intent"),
                expected=case.get("expected_intent"),
                fallback=case.get("fallback_used"),
                status=case.get("status_code"),
                pass_=case.get("case_pass"),
            )
        )

    markdown = "\n".join(
        [
            "# Chatbot Benchmark Report",
            "",
            "## Summary",
            f"- Total cases: {summary['total_cases']}",
            f"- Pass rate: {summary['pass_rate']}",
            f"- Intent accuracy: {summary['intent_accuracy']}",
            f"- Fallback rate: {summary['fallback_rate']}",
            f"- Avg latency (ms): {summary['avg_latency_ms']}",
            "",
            "## Retrieval",
            f"- Top-1 accuracy: {retrieval['top1']['accuracy']}",
            f"- Top-3 accuracy: {retrieval['top3']['accuracy']}",
            "",
            "## Case Results",
            "| Case | Predicted Intent | Expected Intent | Fallback | HTTP | Pass |",
            "|---|---|---|---|---|---|",
            *rows,
            "",
        ]
    )
    MD_REPORT.write_text(markdown, encoding="utf-8")


def main() -> None:
    _ensure_eval_data()
    user = _ensure_eval_user()
    client = APIClient(HTTP_HOST="localhost")
    client.force_authenticate(user=user)

    chat_report = _run_chat_cases(client)
    retrieval_report = _run_retrieval_benchmark()

    report = {
        "generated_at_epoch": int(time.time()),
        "chat_summary": chat_report["summary"],
        "chat_cases": chat_report["cases"],
        "retrieval": retrieval_report,
        "artifacts": {
            "json_report": str(JSON_REPORT.relative_to(BACKEND_DIR)),
            "markdown_report": str(MD_REPORT.relative_to(BACKEND_DIR)),
        },
    }
    _write_reports(report)

    print("[chat-eval] summary:", json.dumps(report["chat_summary"], indent=2))
    print("[chat-eval] retrieval:", json.dumps(
        {
            "top1_accuracy": retrieval_report["top1"]["accuracy"],
            "top3_accuracy": retrieval_report["top3"]["accuracy"],
        },
        indent=2,
    ))
    print(f"[chat-eval] reports written: {JSON_REPORT} and {MD_REPORT}")


if __name__ == "__main__":
    main()
