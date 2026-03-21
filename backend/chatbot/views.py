from django.conf import settings
from django.core.cache import cache
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiExample, extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ml.src.entities import extract_entities
from ml.src.predict import predict_intent

from .llm import generate_llm_reply, llm_enabled
from .models import ChatMessage, ChatSession
from .serializers import ChatMessageSerializer, ChatRequestSerializer, PredictIntentRequestSerializer
from .services import (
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

        entities = merge_context_entities(
            extracted_entities,
            current_context,
            user_text=text,
        )
        if not entities.get("bookTitle"):
            inferred_title = infer_book_title_from_text(text)
            if inferred_title:
                entities["bookTitle"] = inferred_title
        effective_intent = resolve_intent_with_rules(
            text=text,
            predicted_intent=prediction["intent"],
            fallback_used=prediction["fallback_used"],
            entities=entities,
            context=current_context,
        )
        heuristic_override = effective_intent != prediction["intent"]
        prediction["intent"] = effective_intent
        if heuristic_override:
            prediction["fallback_used"] = False
            prediction["confidence"] = max(float(prediction["confidence"]), 0.55)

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
        if llm_enabled():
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

        ChatMessage.objects.create(
            session=session,
            role=ChatMessage.Role.USER,
            text=text,
            intent=prediction["intent"],
            confidence=prediction["confidence"],
            fallback_used=prediction["fallback_used"],
            payload={"entities": extracted_entities},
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
            },
        )

        updated_context = context_from_entities(current_context, entities)
        updated_context["lastIntent"] = prediction["intent"]
        updated_context["lastActionName"] = action.get("name")
        if action_data.get("matched_title"):
            updated_context["lastBookTitle"] = action_data["matched_title"]
        if action_data.get("matched_book_id") is not None:
            updated_context["lastBookId"] = action_data["matched_book_id"]
        if prediction["intent"] == "recommendation_request":
            query_used = str(action_data.get("query_used") or text).strip()
            if query_used:
                updated_context["lastRecommendationQuery"] = query_used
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
