from rest_framework import serializers

from .models import Loan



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
