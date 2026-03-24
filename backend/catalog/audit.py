from datetime import date, datetime

from django.forms.models import model_to_dict

from .models import AuditLog, Book


def _json_ready(value):
    if isinstance(value, dict):
        return {key: _json_ready(val) for key, val in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_ready(item) for item in value]
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def _snapshot(instance):
    data = model_to_dict(instance)
    if isinstance(instance, Book):
        data["subjects"] = list(instance.subjects.values_list("name", flat=True))
    return _json_ready(data)


def log_audit(action, instance, actor=None, before=None, after=None, reason=""):
    target_model = instance.__class__.__name__
    target_pk = str(instance.pk)
    AuditLog.objects.create(
        actor=actor,
        action=action,
        target_model=target_model,
        target_pk=target_pk,
        before=before,
        after=after,
        reason=reason or "",
    )


def audit_create(instance, actor=None, reason=""):
    log_audit(
        action=AuditLog.Action.CREATE,
        instance=instance,
        actor=actor,
        before=None,
        after=_snapshot(instance),
        reason=reason,
    )


def audit_update(instance, actor=None, before=None, reason=""):
    log_audit(
        action=AuditLog.Action.UPDATE,
        instance=instance,
        actor=actor,
        before=before,
        after=_snapshot(instance),
        reason=reason,
    )


def audit_delete(instance, actor=None, before=None, reason=""):
    log_audit(
        action=AuditLog.Action.DELETE,
        instance=instance,
        actor=actor,
        before=before,
        after=None,
        reason=reason,
    )


def audit_link_copy(instance, actor=None, before=None, reason=""):
    log_audit(
        action=AuditLog.Action.LINK_COPY,
        instance=instance,
        actor=actor,
        before=before,
        after=_snapshot(instance),
        reason=reason,
    )


def audit_replace(instance, actor=None, before=None, reason=""):
    log_audit(
        action=AuditLog.Action.REPLACE,
        instance=instance,
        actor=actor,
        before=before,
        after=_snapshot(instance),
        reason=reason,
    )
