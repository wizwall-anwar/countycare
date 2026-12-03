import datetime

from django.test import TestCase
from django.utils import timezone

from .forms import ClientForm
from .models import AuditLog, Case, Client, User

VALID = {'name': 'Jane Doe', 'dob': '1980-05-01', 'ssn_last4': '1234', 'household_size': '3'}


def make_user(role):
    return User.objects.create_user(username=role, password='pw', role=role)


class ClientFormTests(TestCase):
    def errors(self, **overrides):
        return ClientForm({**VALID, **overrides}).errors

    def test_valid_data_passes(self):
        self.assertFalse(self.errors())

    def test_dob_must_be_in_the_past(self):
        today = timezone.localdate()
        self.assertIn('dob', self.errors(dob=today.isoformat()))
        self.assertIn('dob', self.errors(dob=(today + datetime.timedelta(days=1)).isoformat()))
        self.assertNotIn('dob', self.errors(dob=(today - datetime.timedelta(days=1)).isoformat()))

    def test_ssn_last4_must_be_exactly_four_digits(self):
        for bad in ['123', '12a4', '12345', '١٢٣٤']:  # last one: Arabic-Indic digits
            self.assertIn('ssn_last4', self.errors(ssn_last4=bad), bad)
        self.assertNotIn('ssn_last4', self.errors(ssn_last4='0042'))
        self.assertNotIn('ssn_last4', self.errors(ssn_last4=''))  # optional

    def test_household_size_must_be_at_least_one(self):
        self.assertIn('household_size', self.errors(household_size='0'))
        self.assertNotIn('household_size', self.errors(household_size='1'))


class IntakeViewTests(TestCase):
    def setUp(self):
        self.caseworker = make_user('caseworker')

    def test_non_caseworkers_get_403_and_nothing_is_created(self):
        for role in ['supervisor', 'admin']:
            self.client.force_login(make_user(role))
            self.assertEqual(self.client.get('/clients/new/').status_code, 403, role)
            self.assertEqual(self.client.post('/clients/new/', VALID).status_code, 403, role)
        self.assertEqual(Client.objects.count(), 0)

    def test_unauthenticated_is_redirected_to_login(self):
        r = self.client.get('/clients/new/')
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r['Location'].startswith('/login/'))

    def test_invalid_post_creates_nothing_and_rerenders(self):
        self.client.force_login(self.caseworker)
        r = self.client.post('/clients/new/', {**VALID, 'ssn_last4': '12'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual((Client.objects.count(), Case.objects.count()), (0, 0))

    def test_valid_post_creates_client_and_open_case_and_flashes(self):
        self.client.force_login(self.caseworker)
        r = self.client.post('/clients/new/', VALID, follow=True)
        self.assertEqual(r.redirect_chain, [('/cases/', 302)])
        client = Client.objects.get()
        self.assertEqual(client.created_by, self.caseworker)
        case = Case.objects.get()
        self.assertEqual(
            (case.client, case.assigned_to, case.status),
            (client, self.caseworker, Case.Status.OPEN),
        )
        self.assertContains(r, 'Jane Doe added and case opened.')

    def test_one_intake_writes_both_client_and_case_audit_rows(self):
        self.client.force_login(self.caseworker)
        before = set(AuditLog.objects.values_list('pk', flat=True))
        self.client.post('/clients/new/', VALID)
        new = AuditLog.objects.exclude(pk__in=before)
        self.assertEqual(
            sorted((a.model_name, a.action) for a in new), [('Case', 'create'), ('Client', 'create')]
        )
        self.assertTrue(all(a.actor == self.caseworker for a in new))
