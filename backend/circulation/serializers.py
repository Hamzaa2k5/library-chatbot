from rest_framework import serializers

from .models import Loan


class LoanSerializer(serializers.ModelSerializer):
    """Serializer for loan responses."""

    class Meta:
        model = Loan
        fields = ["id", "copy", "borrowed_at", "due_date", "returned_at"]
