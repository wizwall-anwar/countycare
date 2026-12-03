from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone

from .signals import write_audit


class User(AbstractUser):
    """Caseworker, supervisor, or IT admin. Role + unit drive access scoping."""

    class Role(models.TextChoices):
        CASEWORKER = 'caseworker', 'Caseworker'
        SUPERVISOR = 'supervisor', 'Supervisor'
        ADMIN = 'admin', 'IT admin'

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.CASEWORKER)
    unit = models.ForeignKey(
        'Unit', null=True, blank=True, on_delete=models.SET_NULL, related_name='members'
    )


class Unit(models.Model):
    """An organizational unit (team) with one supervisor."""

    name = models.CharField(max_length=120, unique=True)
    supervisor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='supervised_units',
    )

    def __str__(self):
        return self.name


class Client(models.Model):
    """A person receiving services. Client data — every write is audited."""

    name = models.CharField(max_length=200)
    dob = models.DateField('date of birth', null=True, blank=True)
    address = models.CharField(max_length=300, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    ssn_last4 = models.CharField('SSN (last 4)', max_length=4, blank=True)
    primary_language = models.CharField(max_length=60, blank=True)
    household_size = models.PositiveSmallIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='clients_created',
    )

    def __str__(self):
        return self.name


class CaseQuerySet(models.QuerySet):
    def for_user(self, user):
        """The one place that decides which cases a user may see (ADR 0002). Fails closed."""
        if user.role == User.Role.CASEWORKER:
            return self.filter(assigned_to=user)
        # The unit check matters: filtering on unit=None would match every unit-less case.
        if user.role == User.Role.SUPERVISOR and user.unit_id is not None:
            return self.filter(assigned_to__unit_id=user.unit_id)
        return self.none()


class Case(models.Model):
    """A case opened for a client and assigned to a caseworker."""

    class Status(models.TextChoices):
        OPEN = 'open', 'Open'
        PENDING = 'pending', 'Pending'
        CLOSED = 'closed', 'Closed'

    client = models.ForeignKey(Client, on_delete=models.PROTECT, related_name='cases')
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='assigned_cases',
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    opened_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    case_type = models.CharField(max_length=80, blank=True)

    objects = CaseQuerySet.as_manager()

    def change_status(self, new_status):
        """Move the case to new_status; the save and its 'status_change' audit row commit together."""
        old = self.status
        if new_status == old:
            return
        with transaction.atomic():
            self.status = new_status
            self.closed_at = timezone.now() if new_status == self.Status.CLOSED else None
            self.save()
            write_audit(self, 'status_change', changes={'from': old, 'to': new_status})

    def __str__(self):
        return f'Case #{self.pk} ({self.client})'


class CaseNote(models.Model):
    """An append-only note on a case. Immutable once created."""

    case = models.ForeignKey(Case, on_delete=models.CASCADE, related_name='notes')
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='notes',
    )
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def save(self, *args, **kwargs):
        if self.pk is not None:
            old_body = (
                CaseNote.objects.filter(pk=self.pk).values_list('body', flat=True).first()
            )
            if old_body is not None and old_body != self.body:
                raise ValidationError('Case notes are immutable; the body cannot be changed.')
        super().save(*args, **kwargs)

    def __str__(self):
        return f'Note on case #{self.case_id} @ {self.created_at:%Y-%m-%d}'


class AuditLog(models.Model):
    """Append-only record of every write to audited models. Written by signals."""

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='audit_entries',
    )
    action = models.CharField(max_length=20)  # create / update / delete / login / status_change ...
    model_name = models.CharField(max_length=80)
    object_id = models.CharField(max_length=64)
    changes = models.JSONField(default=dict, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ['-timestamp']
        indexes = [models.Index(fields=['model_name', 'object_id'])]

    def __str__(self):
        return f'{self.action} {self.model_name}#{self.object_id} @ {self.timestamp:%Y-%m-%d %H:%M}'
