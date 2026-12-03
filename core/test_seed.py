from io import StringIO

from django.conf import settings
from django.core.management import call_command
from django.test import TestCase, override_settings

from .models import AuditLog, Case, CaseNote, Client, User


def seed(*args):
    call_command('seed_demo', *args, stdout=StringIO())


def fingerprint():
    return (
        sorted(Client.objects.values_list('name', 'dob', 'ssn_last4')),
        sorted(Case.objects.values_list('assigned_to__username', 'status', 'case_type')),
        sorted(CaseNote.objects.values_list('body', flat=True)),
    )


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])  # speed only
class SeedDemoTests(TestCase):
    def test_creates_the_documented_shape(self):
        seed()
        self.assertEqual(
            (Client.objects.count(), Case.objects.count(), CaseNote.objects.count()), (30, 50, 200)
        )
        roles = {r: User.objects.filter(role=r).count() for r in ['caseworker', 'supervisor', 'admin']}
        self.assertEqual(roles, {'caseworker': 3, 'supervisor': 1, 'admin': 1})
        self.assertEqual(set(Case.objects.values_list('status', flat=True)), {'open', 'pending', 'closed'})
        self.assertFalse(Case.objects.filter(status='closed', closed_at=None).exists())

    def test_is_deterministic_and_idempotent(self):
        seed()
        first = fingerprint()
        seed()  # rerun clears and reloads: same data, no duplicates
        self.assertEqual(fingerprint(), first)
        self.assertEqual(Client.objects.count(), 30)

    def test_if_empty_leaves_existing_data_alone(self):
        seed()
        person = Client.objects.first()
        person.name = 'Edited'
        person.save()
        seed('--if-empty')
        self.assertTrue(Client.objects.filter(name='Edited').exists())

    def test_one_caseworker_is_over_the_overload_threshold(self):
        seed()
        counts = [
            Case.objects.filter(assigned_to=w, status='open').count()
            for w in User.objects.filter(role='caseworker')
        ]
        self.assertGreater(max(counts), settings.CASELOAD_OVERLOAD_THRESHOLD)

    def test_notes_are_not_dated_before_their_case_and_audit_rows_have_actors(self):
        seed()
        self.assertFalse(
            any(n.created_at < n.case.opened_at for n in CaseNote.objects.select_related('case'))
        )
        creates = AuditLog.objects.filter(model_name__in=['Client', 'Case', 'CaseNote'], action='create')
        self.assertEqual(creates.count(), 280)
        self.assertFalse(creates.filter(actor=None).exists())

    def test_demo_logins_use_per_role_passwords(self):
        seed()
        self.assertFalse(User.objects.get(username='itadmin').check_password('demo1234'))
        self.assertTrue(self.client.login(username='itadmin', password='Tehama-Admin-2608'))
