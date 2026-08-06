from django.db import models
from django.contrib.auth.models import User
from circulation.models import Loan

class Fine(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="fines")
    loan = models.ForeignKey(Loan, on_delete=models.SET_NULL, null=True, blank=True, related_name="fines")
    amount = models.DecimalField(max_digits=8, decimal_places=2)
    reason = models.CharField(max_length=255, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    paid = models.BooleanField(default=False)
    waived = models.BooleanField(default=False)
    waived_at = models.DateTimeField(blank=True, null=True)
    waived_reason = models.CharField(max_length=255, blank=True, null=True)
    
    def __str__(self):
        return f"Fine {self.id} — {self.user.username} — {self.amount}"
