from rest_framework import serializers

from .models import ChatMessage


class PredictIntentRequestSerializer(serializers.Serializer):
    text = serializers.CharField(max_length=2000)
    session_id = serializers.UUIDField(required=False)


class ChatRequestSerializer(serializers.Serializer):
    text = serializers.CharField(max_length=2000)
    session_id = serializers.UUIDField(required=False)


class ChatMessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChatMessage
        fields = [
            "id",
            "role",
            "text",
            "intent",
            "confidence",
            "fallback_used",
            "payload",
            "created_at",
        ]

