from django.core.exceptions import ValidationError
from django.test import TestCase

from .models import AuditLog, Case, CaseNote, Client, User


class AuditLogSignalTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='cw', password='pw', role=User.Role.CASEWORKER
        )

    def test_audit_row_created_when_client_saved(self):
        before = AuditLog.objects.filter(model_name='Client', action='create').count()
        client = Client.objects.create(name='Jane Doe', created_by=self.user)
        after = AuditLog.objects.filter(
            model_name='Client', action='create', object_id=str(client.pk)
        ).count()
        self.assertEqual(after, before + 1)

    def test_client_update_logged_as_update(self):
        client = Client.objects.create(name='Jane Doe', created_by=self.user)
        client.phone = '555-0100'
        client.save()
        self.assertTrue(
            AuditLog.objects.filter(
                model_name='Client', object_id=str(client.pk), action='update'
            ).exists()
        )

    def test_client_delete_logged_as_delete(self):
        client = Client.objects.create(name='Temp', created_by=self.user)
        pk = client.pk
        client.delete()
        self.assertTrue(
            AuditLog.objects.filter(
                model_name='Client', object_id=str(pk), action='delete'
            ).exists()
        )

    def test_audit_log_is_not_self_audited(self):
        # Writing an AuditLog row must not create another AuditLog row.
        count = AuditLog.objects.count()
        Client.objects.create(name='One', created_by=self.user)
        # Exactly one new row (the Client create), not two.
        self.assertEqual(AuditLog.objects.count(), count + 1)


class CaseNoteImmutabilityTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='cw', password='pw')
        self.client_obj = Client.objects.create(name='Jane Doe', created_by=self.user)
        self.case = Case.objects.create(
            client=self.client_obj, assigned_to=self.user, case_type='general'
        )

    def test_save_raises_when_body_changed_after_creation(self):
        note = CaseNote.objects.create(case=self.case, author=self.user, body='initial')
        note.body = 'edited'
        with self.assertRaises(ValidationError):
            note.save()
        # The stored body is unchanged.
        self.assertEqual(CaseNote.objects.get(pk=note.pk).body, 'initial')

    def test_save_allowed_when_body_unchanged(self):
        note = CaseNote.objects.create(case=self.case, author=self.user, body='initial')
        note.save()  # same body — must not raise
        self.assertEqual(CaseNote.objects.get(pk=note.pk).body, 'initial')
