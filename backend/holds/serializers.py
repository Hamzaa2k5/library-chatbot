from rest_framework import serializers
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field

from catalog.models import Book
from .models import Hold
from .services import get_queue_position


class BookSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Book
        fields = ["id", "title", "author"]


class HoldCreateSerializer(serializers.Serializer):
    book_id = serializers.IntegerField()

    def validate_book_id(self, value):
        if not Book.objects.filter(id=value).exists():
            raise serializers.ValidationError("book_not_found")
        return value


class HoldSerializer(serializers.ModelSerializer):
    book = BookSummarySerializer(read_only=True)
    queue_position = serializers.SerializerMethodField()

    class Meta:
        model = Hold
        fields = [
            "id",
            "book",
            "status",
            "queue_position",
            "pickup_deadline",
            "created_at",
        ]

    @extend_schema_field(OpenApiTypes.INT)
    def get_queue_position(self, obj):
        return get_queue_position(obj)


class HoldQueueSerializer(serializers.ModelSerializer):
    book = BookSummarySerializer(read_only=True)
    user = serializers.PrimaryKeyRelatedField(read_only=True)
    queue_position = serializers.SerializerMethodField()

    class Meta:
        model = Hold
        fields = [
            "id",
            "book",
            "user",
            "status",
            "queue_position",
            "pickup_deadline",
            "created_at",
            "staff_action_reason",
            "staff_action_at",
            "staff_action_by",
        ]

    @extend_schema_field(OpenApiTypes.INT)
    def get_queue_position(self, obj):
        return get_queue_position(obj)


class HoldStaffActionSerializer(serializers.Serializer):
    reason = serializers.CharField()
