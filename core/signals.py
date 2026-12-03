"""Audit logging via post_save/post_delete signals, connected at app ready().

This is deliberately NOT a model mixin: it fires on every write to the audited
models no matter where the save happens, so it cannot be forgotten.
"""

import json

from django.contrib.auth import get_user_model
from django.db.models.signals import post_delete, post_save

# Fields never copied into the audit snapshot.
EXCLUDE_FIELDS = {'password'}


def _snapshot(instance):
    """JSON-safe dict of the instance's concrete field values."""
    data = {}
    for field in instance._meta.concrete_fields:
        if field.name in EXCLUDE_FIELDS:
            continue
        data[field.name] = field.value_from_object(instance)
    return json.loads(json.dumps(data, default=str))


def _write(instance, action):
    from .middleware import get_actor, get_ip
    from .models import AuditLog

    AuditLog.objects.create(
        actor=get_actor(),
        action=action,
        model_name=type(instance).__name__,
        object_id=str(instance.pk),
        changes=_snapshot(instance),
        ip=get_ip(),
    )


def _on_save(sender, instance, created, **kwargs):
    _write(instance, 'create' if created else 'update')


def _on_delete(sender, instance, **kwargs):
    _write(instance, 'delete')


def register():
    """Connect the audit handlers to the audited models. Called from apps.ready()."""
    from .models import Case, CaseNote, Client

    audited = [get_user_model(), Client, Case, CaseNote]
    for model in audited:
        name = model.__name__
        post_save.connect(_on_save, sender=model, dispatch_uid=f'audit_save_{name}')
        post_delete.connect(_on_delete, sender=model, dispatch_uid=f'audit_delete_{name}')
