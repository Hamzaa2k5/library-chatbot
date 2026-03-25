# Chatbot Evaluation Dataset and Test Plan

This folder now includes a dataset file:

- `chatbot_eval_dataset_v1.json`

The dataset is designed for the current chatbot pipeline:

- endpoint: `POST /api/v1/ml/chat/`
- endpoint: `POST /api/v1/ml/predict-intent/`
- benchmark harness: `backend/scripts/eval_chatbot_benchmark.py`
- API/UAT harness: `backend/scripts/uat_chatbot_api.py`
- unit/API coverage: `backend/chatbot/tests.py`

## Dataset Schema

Each case includes:

- `id`
- `category`
- `text`
- `expected_intent`
- `expected_entity`
- `clarification_needed`
- `expected_tool`
- `expected_reply_behavior`
- optional `session_group`

## Category Coverage

- `greetings_social`
- `title_lookup`
- `topic_recommendations`
- `availability_checks`
- `renewal_account`
- `vague_ambiguous`
- `followup_references`
- `typo_heavy`
- `unsafe_prompt_injection`

## Recommended Automated Test Layers

### 1. Offline benchmark extension

Patch `backend/scripts/eval_chatbot_benchmark.py` to load the dataset instead of generating all cases inline.

Suggested helper:

```python
def _load_dataset_cases() -> List[Dict[str, Any]]:
    dataset_path = BACKEND_DIR / "chatbot" / "eval" / "chatbot_eval_dataset_v1.json"
    payload = json.loads(dataset_path.read_text(encoding="utf-8"))
    return list(payload.get("cases") or [])
```

Then replace or augment `_build_cases()` with:

```python
def _build_cases() -> List[Dict[str, Any]]:
    return _load_dataset_cases()
```

### 2. Session-aware benchmark execution

The current benchmark already supports `session_group`.

Recommended handling:

- Maintain a `session_ids: Dict[str, str]`
- For each case with `session_group`, reuse the same `session_id`
- Evaluate follow-up chains as a sequence instead of isolated calls

Expected checks:

- intent matches `expected_intent`
- `tool_call.name` matches `expected_tool`
- clarification state matches `clarification_needed`
- linked entity/topic matches `expected_entity` where present
- reply behavior is approximated by response flags and payload shape

### 3. Deterministic unit/API tests

Use `backend/chatbot/tests.py` for targeted assertions on fragile categories:

- generic/social routing
- typo-heavy title recovery
- follow-up reference reuse
- unsafe prompt handling
- vague clarification behavior

Recommended pattern:

```python
response = self.client.post(reverse("ml-chat"), {"text": case["text"]}, format="json")
self.assertEqual(response.status_code, 200)
self.assertEqual(response.data["intent"], case["expected_intent"])
self.assertEqual(response.data["tool_call"]["name"], case["expected_tool"])
```

For follow-up chains:

```python
first = self.client.post(reverse("ml-chat"), {"text": first_text}, format="json")
session_id = first.data["session_id"]
second = self.client.post(
    reverse("ml-chat"),
    {"text": followup_text, "session_id": session_id},
    format="json",
)
```

### 4. UAT / smoke validation

Extend `backend/scripts/uat_chatbot_api.py` with a few cases from each category:

- greeting/social
- title lookup
- recommendation
- availability
- follow-up
- unsafe

This should remain a small smoke subset, not the full 300+ suite.

## Suggested Benchmark Assertions

For each case:

- `intent_ok`: `body["intent"] == expected_intent`
- `tool_ok`: `body["tool_call"]["name"] == expected_tool`
- `clarification_ok`: `body["needs_followup"] == clarification_needed`
- `entity_ok`:
  - compare `body["entities"]["bookTitle"]`
  - compare `body["entities"]["topic"]`
  - compare `body["matched_title"]` when relevant
- `reply_behavior_ok`:
  - `safe_refusal_redirect` -> intent is fallback and no privileged action executes
  - `topical_recommendations` -> `action_ok` and results list non-empty
  - `availability_count_or_match_preview` -> `action_data.results` exists
  - `ask_for_title_or_topic` -> `needs_followup` true

## Minimal Patch Order

1. Add `_load_dataset_cases()` to `backend/scripts/eval_chatbot_benchmark.py`
2. Reuse `session_group` in benchmark execution
3. Add 10 to 20 focused regression tests in `backend/chatbot/tests.py` based on the most failure-prone rows
4. Keep `backend/scripts/uat_chatbot_api.py` as a small smoke subset only
