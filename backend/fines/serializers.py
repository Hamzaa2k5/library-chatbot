from rest_framework import serializers
from .models import Fine

class FineSerializer(serializers.ModelSerializer):
    class Meta:
        model = Fine
        fields = ["id", "user", "loan", "amount", "reason", "created_at", "paid", "waived", "waived_at", "waived_reason"]

class FineStatusSerializer(serializers.Serializer):
    unpaid_total = serializers.DecimalField(max_digits=10, decimal_places=2)
    threshold = serializers.DecimalField(max_digits=10, decimal_places=2)
    is_blocked = serializers.BooleanField()
