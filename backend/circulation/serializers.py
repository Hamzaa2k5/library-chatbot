from rest_framework import serializers

from .models import BorrowingBlock, Loan



class LoanSerializer(serializers.ModelSerializer):
    """Serializer for loan responses."""
    class Meta:
        model = Loan
        fields = ["id", "copy", "borrowed_at", "due_date", "returned_at", "renewal_count"]

class ReturnLoanSerializer(serializers.ModelSerializer):
    class Meta:
        model = Loan
        fields = ["id", "returned_at", "copy"]

class RenewLoanSerializer(serializers.ModelSerializer):
    class Meta:
        model = Loan
        fields = ["id", "due_date", "renewal_count", "copy"]


class BorrowingBlockSerializer(serializers.ModelSerializer):
    class Meta:
        model = BorrowingBlock
        fields = [
            "id",
            "user",
            "reason",
            "created_at",
            "created_by",
            "cleared_at",
            "cleared_by",
            "clear_reason",
        ]
