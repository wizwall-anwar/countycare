from django.core.exceptions import ValidationError
from django.test import TestCase

from .models import AuditLog, Case, CaseNote, Client, Unit, User


class CaseTestBase(TestCase):
    def setUp(self):
        self.unit_a = Unit.objects.create(name='A')
        self.unit_b = Unit.objects.create(name='B')

        def user(name, role, unit=None):
            # No password: tests use force_login, and hashing 7 passwords per test is slow.
            return User.objects.create_user(username=name, role=role, unit=unit)

        self.cw1 = user('cw1', 'caseworker', self.unit_a)
        self.cw2 = user('cw2', 'caseworker', self.unit_a)
        self.cw_b = user('cw_b', 'caseworker', self.unit_b)
        self.sup_a = user('sup_a', 'supervisor', self.unit_a)
        self.sup_b = user('sup_b', 'supervisor', self.unit_b)
        self.sup_none = user('sup_none', 'supervisor')
        self.admin = user('admin', 'admin')
        self.person = Client.objects.create(name='Jane Doe', ssn_last4='1234')
        # Created oldest to newest: c_open, c_pending, c_closed.
        self.c_open = Case.objects.create(client=self.person, assigned_to=self.cw1)
        self.c_pending = Case.objects.create(
            client=self.person, assigned_to=self.cw1, status=Case.Status.PENDING
        )
        self.c_closed = Case.objects.create(
            client=self.person, assigned_to=self.cw1, status=Case.Status.CLOSED
        )
        self.c_other = Case.objects.create(client=self.person, assigned_to=self.cw2)
        self.c_unassigned = Case.objects.create(client=self.person)


class CaseListTests(CaseTestBase):
    def test_shows_only_my_cases_newest_first(self):
        self.client.force_login(self.cw1)
        r = self.client.get('/cases/')
        self.assertEqual(
            list(r.context['cases']), [self.c_closed, self.c_pending, self.c_open]
        )

    def test_status_filter(self):
        self.client.force_login(self.cw1)
        r = self.client.get('/cases/?status=pending')
        self.assertEqual(list(r.context['cases']), [self.c_pending])

    def test_unknown_status_filter_is_ignored(self):
        self.client.force_login(self.cw1)
        r = self.client.get('/cases/?status=bogus')
        self.assertEqual(len(r.context['cases']), 3)


class CaseVisibilityTests(CaseTestBase):
    def status(self, user, case):
        self.client.force_login(user)
        return self.client.get(f'/cases/{case.pk}/').status_code

    def test_caseworker_sees_own_case_but_not_anothers(self):
        self.assertEqual(self.status(self.cw1, self.c_open), 200)
        self.assertEqual(self.status(self.cw1, self.c_other), 403)

    def test_supervisor_sees_own_unit_only(self):
        self.assertEqual(self.status(self.sup_a, self.c_open), 200)
        self.assertEqual(self.status(self.sup_a, self.c_other), 200)
        self.assertEqual(self.status(self.sup_b, self.c_open), 403)

    def test_supervisor_cannot_see_unassigned_case(self):
        self.assertEqual(self.status(self.sup_a, self.c_unassigned), 403)

    def test_supervisor_without_a_unit_sees_nothing(self):
        # A unit-less supervisor must not match unit-less or unassigned cases.
        stray = Case.objects.create(client=self.person, assigned_to=self.admin)
        self.assertEqual(Case.objects.for_user(self.sup_none).count(), 0)
        self.assertEqual(self.status(self.sup_none, stray), 403)

    def test_admin_sees_nothing(self):
        self.assertEqual(self.status(self.admin, self.c_open), 403)

    def test_missing_case_is_404(self):
        self.client.force_login(self.cw1)
        self.assertEqual(self.client.get('/cases/99999/').status_code, 404)


class CaseNoteViewTests(CaseTestBase):
    def post_note(self, user, case, body):
        self.client.force_login(user)
        return self.client.post(f'/cases/{case.pk}/notes/', {'body': body})

    def test_note_gets_author_and_case_and_redirects_back(self):
        r = self.post_note(self.cw1, self.c_open, 'Called the client.')
        self.assertRedirects(r, f'/cases/{self.c_open.pk}/')
        note = CaseNote.objects.get()
        self.assertEqual((note.case, note.author, note.body), (self.c_open, self.cw1, 'Called the client.'))

    def test_supervisor_can_note_a_case_in_their_unit(self):
        self.post_note(self.sup_a, self.c_open, 'Reviewed.')
        self.assertEqual(CaseNote.objects.get().author, self.sup_a)

    def test_notes_listed_oldest_first(self):
        self.post_note(self.cw1, self.c_open, 'first')
        self.post_note(self.cw1, self.c_open, 'second')
        r = self.client.get(f'/cases/{self.c_open.pk}/')
        self.assertEqual([n.body for n in r.context['notes']], ['first', 'second'])

    def test_empty_note_is_rejected(self):
        r = self.post_note(self.cw1, self.c_open, '   ')
        self.assertEqual(CaseNote.objects.count(), 0)
        self.assertContains(self.client.get(r['Location']), 'A note cannot be empty.')

    def test_cannot_note_a_case_you_cannot_see(self):
        self.assertEqual(self.post_note(self.cw1, self.c_other, 'x').status_code, 403)
        self.assertEqual(CaseNote.objects.count(), 0)

    def test_note_is_immutable_after_save(self):
        self.post_note(self.cw1, self.c_open, 'original')
        note = CaseNote.objects.get()
        note.body = 'rewritten'
        with self.assertRaises(ValidationError):
            note.save()

    def test_note_endpoint_rejects_get(self):
        self.client.force_login(self.cw1)
        self.assertEqual(self.client.get(f'/cases/{self.c_open.pk}/notes/').status_code, 405)


class StatusChangeTests(CaseTestBase):
    def post_status(self, user, case, status):
        self.client.force_login(user)
        return self.client.post(f'/cases/{case.pk}/status/', {'status': status})

    def audit(self):
        return AuditLog.objects.filter(action='status_change')

    def test_change_updates_case_and_writes_status_change_row(self):
        r = self.post_status(self.cw1, self.c_open, 'closed')
        self.assertRedirects(r, f'/cases/{self.c_open.pk}/')
        self.c_open.refresh_from_db()
        self.assertEqual(self.c_open.status, 'closed')
        self.assertIsNotNone(self.c_open.closed_at)
        row = self.audit().get()
        self.assertEqual(
            (row.model_name, row.object_id, row.actor, row.changes),
            ('Case', str(self.c_open.pk), self.cw1, {'from': 'open', 'to': 'closed'}),
        )

    def test_reopening_clears_closed_at(self):
        self.post_status(self.cw1, self.c_closed, 'open')
        self.c_closed.refresh_from_db()
        self.assertIsNone(self.c_closed.closed_at)

    def test_same_status_is_a_no_op(self):
        self.post_status(self.cw1, self.c_open, 'open')
        self.assertEqual(self.audit().count(), 0)

    def test_invalid_status_changes_nothing(self):
        self.post_status(self.cw1, self.c_open, 'archived')
        self.c_open.refresh_from_db()
        self.assertEqual(self.c_open.status, 'open')
        self.assertEqual(self.audit().count(), 0)

    def test_cannot_change_status_of_a_case_you_cannot_see(self):
        self.assertEqual(self.post_status(self.cw1, self.c_other, 'closed').status_code, 403)
        self.c_other.refresh_from_db()
        self.assertEqual(self.c_other.status, 'open')

    def test_action_column_fits_status_change(self):
        # SQLite ignores varchar limits; Postgres would reject an over-long action.
        self.assertGreaterEqual(AuditLog._meta.get_field('action').max_length, len('status_change'))
