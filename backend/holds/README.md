# Holds Expiry Job

Run overdue-hold expiry locally:

```bash
python backend/manage.py expire_holds
```

Recommended production scheduling:

1. Run daily via cron/Celery beat.
2. Monitor command logs for `expired`, `advanced`, and `released` counts.
