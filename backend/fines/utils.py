from decimal import Decimal
from django.utils import timezone

def overdue_days(due_date, end_dt=None) -> int:
    end_dt = end_dt or timezone.now()
    if end_dt <= due_date:
        return 0
    return max((end_dt - due_date).days, 0)

def calculate_fine_amount(due_date, end_dt, rate_per_day: Decimal, grace_days: int = 0) -> Decimal:
    days = overdue_days(due_date, end_dt)
    chargeable = max(days - grace_days, 0)
    return (Decimal(chargeable) * rate_per_day).quantize(Decimal("0.01"))
    