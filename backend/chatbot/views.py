import re

from django.conf import settings
from django.core.cache import cache
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiExample, extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from typing import Any, Dict

from ml.src.entities import extract_entities
from ml.src.predict import predict_intent

from .entity_linker import link_entities
from .llm import generate_llm_reply, should_attempt_llm
from .models import ChatMessage, ChatSession
from .router import route_intent_bucket
from .serializers import ChatMessageSerializer, ChatRequestSerializer, PredictIntentRequestSerializer
from .services import (
    _looks_multi_intent_prompt,
    context_from_entities,
    execute_action,
    infer_book_title_from_text,
    merge_context_entities,
    reply_for_result,
    resolve_intent_with_rules,
    resolve_user_role,
)
from .tooling import plan_tool_call


def _predict_payload(text):
    prediction = predict_intent(text)
    entities = extract_entities(text)
    return prediction, entities


def _resolve_intent_with_router(
    *,
    text: str,
    prediction: Dict[str, Any],
    entities: Dict[str, Any],
    context: Dict[str, Any],
) -> Dict[str, Any]:
    model_intent = str(prediction.get("intent") or "fallback")
    model_conf = float(prediction.get("confidence") or 0.0)
    model_fallback = bool(prediction.get("fallback_used"))

    if _looks_multi_intent_prompt(text):
        return {
            "model_intent": model_intent,
            "base_intent": "fallback",
            "final_intent": "fallback",
            "router": {
                "bucket": "help",
                "intent": "fallback",
                "confidence": 1.0,
                "reason": "multi_intent_forced_clarify",
            },
            "source": "rules",
            "reason": "multi_intent_forced_clarify",
        }

    base_intent = resolve_intent_with_rules(
        text=text,
        predicted_intent=model_intent,
        fallback_used=model_fallback,
        entities=entities,
        context=context,
    )
    router = route_intent_bucket(text=text, entities=entities, context=context)
    router_intent = str(router.get("intent") or "").strip()
    router_conf = float(router.get("confidence") or 0.0)

    final_intent = base_intent
    source = "rules"
    reason = "rules_default"
    if router_intent:
        router_reason = str(router.get("reason") or "")
        help_rule_locked = bool(
            base_intent == "help_faq"
            and re.search(r"\bif you (?:can(?:not|['’]t)|cannot) find\b", str(text or "").strip().lower())
        )
        force_override_reasons = {
            "what_about_topic_pivot",
            "availability_topic",
            "new_arrivals_pattern",
            "new_arrivals_shorthand",
            "book_topic_generic",
            "account_status_pattern",
            "renewal_request_pattern",
            "named_book_pattern",
            "event_content_pattern",
            "news_content_pattern",
            "video_content_pattern",
        }
        if help_rule_locked:
            final_intent = base_intent
            source = "rules"
            reason = "help_rule_locked"
        elif base_intent == "fallback":
            final_intent = router_intent
            source = "router"
            reason = "router_on_rules_fallback"
        elif (
            router_reason in force_override_reasons
            and router_conf >= 0.78
            and router_intent != base_intent
        ):
            final_intent = router_intent
            source = "router"
            reason = "router_reason_override"
        elif model_fallback or model_conf < 0.66:
            if router_conf >= 0.62 and router_intent != "fallback":
                final_intent = router_intent
                source = "router"
                reason = "router_on_low_model_confidence"
        elif router_conf >= 0.94 and router_intent != base_intent and router_intent != "fallback":
            final_intent = router_intent
            source = "router"
            reason = "router_high_confidence_override"

    if str(router.get("bucket") or "") == "unsafe":
        final_intent = "fallback"
        source = "router"
        reason = "unsafe_bucket_forced_fallback"

    return {
        "model_intent": model_intent,
        "base_intent": base_intent,
        "final_intent": final_intent,
        "router": router,
        "source": source,
        "reason": reason,
    }


def _calibrate_confidence(
    *,
    model_confidence: float,
    router_confidence: float,
    intent: str,
    action_name: str,
    action_ok: bool,
    action_data: Dict[str, Any],
    fallback_used: bool,
) -> Dict[str, Any]:
    score = float(model_confidence)
    if router_confidence > 0:
        score = (0.65 * score) + (0.35 * router_confidence)

    if fallback_used:
        score = min(score, 0.49)
    if action_name == "clarify_request":
        score = min(score, 0.42)
    if action_data.get("abstain"):
        score = min(score, 0.45)
    if action_ok and intent in {"renewal_request", "account_status"}:
        score = max(score, 0.78)
    if action_ok and intent in {"search_catalog", "check_availability_stock", "recommendation_request"}:
        evidence_count = int(action_data.get("evidence_count") or 0)
        if evidence_count >= 2:
            score = max(score, 0.71)

    score = max(0.0, min(score, 0.995))
    band = "low"
    if score >= 0.78:
        band = "high"
    elif score >= 0.55:
        band = "medium"
    return {
        "score": round(score, 3),
        "band": band,
    }


def _session_context_cache_key(session_id) -> str:
    return f"chatbot:session:{session_id}:context"


def _get_session_context(session):
    key = _session_context_cache_key(session.id)
    cached = cache.get(key)
    if isinstance(cached, dict):
        return cached
    return session.context or {}


def _set_session_context(session, context):
    key = _session_context_cache_key(session.id)
    cache.set(
        key,
        context,
        timeout=getattr(settings, "CHATBOT_CONTEXT_CACHE_TTL_SECONDS", 604800),
    )


class PredictIntentView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "ml_predict"

    @extend_schema(
        request=PredictIntentRequestSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 500: OpenApiTypes.OBJECT},
        examples=[
            OpenApiExample(
                "PredictIntent",
                value={"text": "Is Atomic Habits available?"},
                request_only=True,
            )
        ],
    )
    def post(self, request):
        serializer = PredictIntentRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            prediction, entities = _predict_payload(serializer.validated_data["text"])
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except FileNotFoundError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        response = dict(prediction)
        response["entities"] = entities
        if serializer.validated_data.get("session_id"):
            response["session_id"] = str(serializer.validated_data["session_id"])
        return Response(response, status=status.HTTP_200_OK)


class ChatView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "ml_chat"

    @extend_schema(
        request=ChatRequestSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT, 500: OpenApiTypes.OBJECT},
        examples=[
            OpenApiExample(
                "ChatRequest",
                value={"text": "renew loan id 12"},
                request_only=True,
            )
        ],
    )
    def post(self, request):
        serializer = ChatRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        requested_session_id = serializer.validated_data.get("session_id")
        if requested_session_id:
            session = ChatSession.objects.filter(id=requested_session_id, user=request.user).first()
            if not session:
                return Response(
                    {"detail": "Chat session not found for current user."},
                    status=status.HTTP_404_NOT_FOUND,
                )
        else:
            session = ChatSession.objects.create(user=request.user)

        text = serializer.validated_data["text"]
        current_context = _get_session_context(session)
        try:
            prediction, extracted_entities = _predict_payload(text)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except FileNotFoundError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        prediction = dict(prediction)
        model_intent = str(prediction.get("intent") or "fallback")
        model_confidence = float(prediction.get("confidence") or 0.0)
        model_fallback_used = bool(prediction.get("fallback_used"))

        entities = merge_context_entities(
            extracted_entities,
            current_context,
            user_text=text,
        )
        entities, linker_metadata = link_entities(
            text=text,
            entities=entities,
            context=current_context,
        )
        if not entities.get("bookTitle"):
            inferred_title = infer_book_title_from_text(text)
            if inferred_title:
                entities["bookTitle"] = inferred_title
        entities, linker_metadata = link_entities(
            text=text,
            entities=entities,
            context=current_context,
        )

        routing = _resolve_intent_with_router(
            text=text,
            prediction=prediction,
            entities=entities,
            context=current_context,
        )
        effective_intent = str(routing["final_intent"])
        heuristic_override = effective_intent != model_intent
        prediction["intent"] = effective_intent
        if heuristic_override:
            prediction["fallback_used"] = effective_intent == "fallback"
            prediction["confidence"] = max(float(prediction["confidence"]), float(routing["router"].get("confidence") or 0.0), 0.55)

        tool_call = plan_tool_call(
            intent=prediction["intent"],
            entities=entities,
            text=text,
            context=current_context,
        )
        # Keep canonical entities aligned with validated tool arguments.
        call_args = tool_call.get("arguments") or {}
        if isinstance(call_args.get("book_title"), str) and call_args["book_title"].strip():
            entities["bookTitle"] = call_args["book_title"].strip()
        if isinstance(call_args.get("loan_id"), int):
            entities["loanId"] = call_args["loan_id"]
        action = {
            "name": tool_call["name"],
            "missing": list(tool_call.get("missing") or []),
            "arguments": dict(call_args),
            "policy": tool_call.get("policy"),
            "strict": bool(tool_call.get("strict", True)),
            "validation_errors": list(tool_call.get("validation_errors") or []),
            "policy_notes": list(tool_call.get("policy_notes") or []),
        }
        ok, action_data, action_error = execute_action(
            request.user,
            action,
            entities,
            user_text=text,
            context=current_context,
        )

        reply, needs_followup, followup_question = reply_for_result(
            intent=prediction["intent"],
            fallback_used=prediction["fallback_used"],
            action=action,
            execution_ok=ok,
            action_data=action_data,
            action_error=action_error,
        )

        llm_used = False
        if should_attempt_llm(
            predicted_intent=prediction["intent"],
            action_ok=ok,
        ):
            history_messages = session.messages.order_by("created_at", "id")[:]
            llm_reply = generate_llm_reply(
                user_text=text,
                base_reply=reply,
                predicted_intent=prediction["intent"],
                entities=entities,
                action=action,
                action_ok=ok,
                action_data=action_data,
                action_error=action_error,
                history_messages=history_messages,
            )
            if llm_reply:
                reply = llm_reply
                llm_used = True

        calibrated = _calibrate_confidence(
            model_confidence=model_confidence,
            router_confidence=float(routing["router"].get("confidence") or 0.0),
            intent=prediction["intent"],
            action_name=action.get("name") or "",
            action_ok=ok,
            action_data=action_data,
            fallback_used=bool(prediction.get("fallback_used")),
        )

        ChatMessage.objects.create(
            session=session,
            role=ChatMessage.Role.USER,
            text=text,
            intent=prediction["intent"],
            confidence=prediction["confidence"],
            fallback_used=prediction["fallback_used"],
            payload={
                "entities": extracted_entities,
                "linked_entities": entities,
                "entity_linker": linker_metadata,
                "intent_routing": routing,
            },
        )
        ChatMessage.objects.create(
            session=session,
            role=ChatMessage.Role.ASSISTANT,
            text=reply,
            intent=prediction["intent"],
            confidence=prediction["confidence"],
            fallback_used=prediction["fallback_used"],
            payload={
                "action": action,
                "tool_call": tool_call,
                "action_ok": ok,
                "action_data": action_data,
                "action_error": action_error,
                "confidence_calibrated": calibrated,
            },
        )

        updated_context = context_from_entities(current_context, entities)
        updated_context["lastIntent"] = prediction["intent"]
        updated_context["lastActionName"] = action.get("name")
        previous_result_titles = list(current_context.get("lastResultTitles") or current_context.get("lastRecommendationTitles") or [])
        previous_result_ids = list(current_context.get("lastResultBookIds") or [])

        result_rows = action_data.get("results") or []
        if isinstance(result_rows, list) and result_rows:
            result_titles = [str(item.get("title") or "").strip() for item in result_rows if isinstance(item, dict)]
            result_titles = [title for title in result_titles if title]
            result_book_ids = [item.get("id") for item in result_rows if isinstance(item, dict)]
            result_topics = [str(item.get("topic") or "").strip() for item in result_rows if isinstance(item, dict)]
            if result_titles:
                updated_context["lastResultTitles"] = result_titles[:8]
                updated_context["lastResultBookIds"] = [
                    value if isinstance(value, int) else None for value in result_book_ids[:8]
                ]
                if any(result_topics):
                    updated_context["lastResultTopics"] = result_topics[:8]
                updated_context["lastResultSource"] = action.get("name")
                if len(result_titles) == 1:
                    updated_context["lastSelectedTitle"] = result_titles[0]
                    first_id = result_book_ids[0] if result_book_ids and isinstance(result_book_ids[0], int) else None
                    if first_id is not None:
                        updated_context["lastSelectedBookId"] = first_id
                    updated_context["lastSelectedIndex"] = 0

        if action_data.get("matched_title"):
            matched_title = str(action_data["matched_title"]).strip()
            updated_context["lastBookTitle"] = matched_title
            updated_context["lastSelectedTitle"] = matched_title
        if action_data.get("matched_title"):
            matched_title = str(action_data["matched_title"]).strip()
            if previous_result_titles and matched_title in previous_result_titles:
                selected_index = previous_result_titles.index(matched_title)
                updated_context["lastSelectedIndex"] = selected_index
                if selected_index < len(previous_result_ids) and isinstance(previous_result_ids[selected_index], int):
                    updated_context["lastSelectedBookId"] = previous_result_ids[selected_index]
        if action_data.get("matched_book_id") is not None:
            updated_context["lastBookId"] = action_data["matched_book_id"]
            updated_context["lastSelectedBookId"] = action_data["matched_book_id"]

        if action.get("name") == "book_info_request":
            book_payload = action_data.get("book") or {}
            selected_title = str(book_payload.get("title") or action_data.get("matched_title") or "").strip()
            selected_id = book_payload.get("id") if isinstance(book_payload.get("id"), int) else action_data.get("matched_book_id")
            if selected_title:
                updated_context["lastSelectedTitle"] = selected_title
                if previous_result_titles and selected_title in previous_result_titles:
                    selected_index = previous_result_titles.index(selected_title)
                    updated_context["lastSelectedIndex"] = selected_index
                    if selected_index < len(previous_result_ids) and isinstance(previous_result_ids[selected_index], int):
                        updated_context["lastSelectedBookId"] = previous_result_ids[selected_index]
                else:
                    updated_context["lastResultTitles"] = [selected_title]
                    updated_context["lastResultBookIds"] = [selected_id if isinstance(selected_id, int) else None]
                    updated_context["lastResultSource"] = action.get("name")
                    updated_context["lastSelectedIndex"] = 0
                if isinstance(selected_id, int):
                    updated_context["lastSelectedBookId"] = selected_id

        if action_data.get("error_code") == "ambiguous_match":
            disambiguation_titles = [str(item).strip() for item in (action_data.get("candidates") or []) if str(item).strip()]
            if disambiguation_titles:
                updated_context["lastDisambiguationTitles"] = disambiguation_titles[:8]
                updated_context["lastClarificationType"] = "book_disambiguation"
                id_map = {title: book_id for title, book_id in zip(previous_result_titles, previous_result_ids)}
                updated_context["lastDisambiguationBookIds"] = [
                    id_map.get(title) if isinstance(id_map.get(title), int) else None for title in disambiguation_titles[:8]
                ]
        else:
            updated_context["lastDisambiguationTitles"] = []
            updated_context["lastDisambiguationBookIds"] = []
            updated_context["lastClarificationType"] = ""

        if action.get("name") == "account_status":
            loan_rows = action_data.get("active_loans") or []
            loan_ids = [item.get("loan_id") for item in loan_rows if isinstance(item, dict) and isinstance(item.get("loan_id"), int)]
            updated_context["lastLoanIds"] = loan_ids
            if len(loan_ids) == 1:
                updated_context["lastSelectedLoanId"] = loan_ids[0]
            else:
                updated_context["lastSelectedLoanId"] = None

        if prediction["intent"] == "recommendation_request":
            query_used = str(action_data.get("query_used") or text).strip()
            if query_used:
                updated_context["lastRecommendationQuery"] = query_used
            result_rows = action_data.get("results") or []
            if isinstance(result_rows, list):
                titles = [str(item.get("title") or "").strip() for item in result_rows if isinstance(item, dict)]
                titles = [title for title in titles if title]
                if titles:
                    updated_context["lastRecommendationTitles"] = titles[:8]
                    updated_context["lastBookTitle"] = titles[0]
            topic_used = str(action_data.get("topic_used") or "").strip()
            if topic_used:
                updated_context["lastTopic"] = topic_used
        if entities.get("topic"):
            updated_context["lastTopic"] = entities["topic"]
        updated_context["lastRouterBucket"] = routing["router"].get("bucket")
        session.context = updated_context
        session.last_intent = prediction["intent"]
        session.save(update_fields=["context", "last_intent", "updated_at"])
        _set_session_context(session, updated_context)

        response = {
            "session_id": str(session.id),
            "reply": reply,
            "intent": prediction["intent"],
            "confidence": prediction["confidence"],
            "fallback_used": prediction["fallback_used"],
            "entities": entities,
            "needs_followup": needs_followup,
            "followup_question": followup_question or None,
            "action": action,
            "action_ok": ok,
            "action_data": action_data,
            "tool_call": tool_call,
            "user_role": resolve_user_role(request.user),
            "llm_used": llm_used,
            "heuristic_override": heuristic_override,
            "matched_title": action_data.get("matched_title"),
            "match_type": action_data.get("match_type"),
            "match_confidence": action_data.get("match_confidence"),
            "next_step": (followup_question or "Ask another book-related question."),
            "model_intent": model_intent,
            "model_confidence": round(model_confidence, 3),
            "model_fallback_used": model_fallback_used,
            "intent_resolution": {
                "source": routing["source"],
                "reason": routing["reason"],
                "base_intent": routing["base_intent"],
                "router_intent": routing["router"].get("intent"),
                "router_bucket": routing["router"].get("bucket"),
                "router_confidence": routing["router"].get("confidence"),
            },
            "entity_linker": linker_metadata,
            "confidence_calibrated": calibrated["score"],
            "confidence_band": calibrated["band"],
        }
        return Response(response, status=status.HTTP_200_OK)


class ChatSessionHistoryView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "ml_chat"

    @extend_schema(responses={200: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT})
    def get(self, request, session_id):
        session = ChatSession.objects.filter(id=session_id, user=request.user).first()
        if not session:
            return Response(
                {"detail": "Chat session not found for current user."},
                status=status.HTTP_404_NOT_FOUND,
            )

        messages = ChatMessageSerializer(session.messages.all(), many=True).data
        return Response(
            {
                "session_id": str(session.id),
                "last_intent": session.last_intent,
                "context": _get_session_context(session),
                "messages": messages,
            },
            status=status.HTTP_200_OK,
        )
