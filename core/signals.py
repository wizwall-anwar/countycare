"""Audit logging via post_save/post_delete signals, connected at app ready().

This is deliberately NOT a model mixin: it fires on every write to the audited
models no matter where the save happens, so it cannot be forgotten.
"""

import json

from django.contrib.auth import get_user_model
from django.contrib.auth.signals import user_logged_in, user_logged_out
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


def write_audit(instance, action, actor=None, changes=None):
    from .middleware import get_actor, get_ip
    from .models import AuditLog

    AuditLog.objects.create(
        actor=actor or get_actor(),
        action=action,
        model_name=instance._meta.object_name,  # type() would name the lazy proxy on logout
        object_id=str(instance.pk),
        changes=_snapshot(instance) if changes is None else changes,
        ip=get_ip(),
    )


def _on_save(sender, instance, created, update_fields=None, **kwargs):
    # Login bumps last_login via save(update_fields=...); the login event is logged separately.
    if update_fields and set(update_fields) == {'last_login'}:
        return
    write_audit(instance, 'create' if created else 'update')


def _on_login(sender, user, **kwargs):
    # The middleware's actor is still anonymous mid-login, so pass the user explicitly.
    write_audit(user, 'login', actor=user, changes={})


def _on_logout(sender, user, **kwargs):
    if user is not None:
        write_audit(user, 'logout', actor=user, changes={})


def _on_delete(sender, instance, **kwargs):
    write_audit(instance, 'delete')


def register():
    """Connect the audit handlers to the audited models. Called from apps.ready()."""
    from .models import Case, CaseNote, Client, Unit

    # Unit is audited because its supervisor decides who sees which cases (ADR 0002).
    audited = [get_user_model(), Unit, Client, Case, CaseNote]
    for model in audited:
        name = model.__name__
        post_save.connect(_on_save, sender=model, dispatch_uid=f'audit_save_{name}')
        post_delete.connect(_on_delete, sender=model, dispatch_uid=f'audit_delete_{name}')

    user_logged_in.connect(_on_login, dispatch_uid='audit_login')
    user_logged_out.connect(_on_logout, dispatch_uid='audit_logout')
