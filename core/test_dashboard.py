from datetime import timedelta

from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from .models import Case, Client, Unit, User


class DashboardTestBase(TestCase):
    def setUp(self):
        self.unit_a = Unit.objects.create(name='A')
        self.unit_b = Unit.objects.create(name='B')
        self.sup = self.user('sup', 'supervisor', self.unit_a)
        self.a1 = self.user('a1', 'caseworker', self.unit_a)
        self.a2 = self.user('a2', 'caseworker', self.unit_a)
        self.a3 = self.user('a3', 'caseworker', self.unit_a)  # no cases
        self.b1 = self.user('b1', 'caseworker', self.unit_b)
        self.person = Client.objects.create(name='Jane Doe')

    def user(self, name, role, unit=None):
        # No password: tests use force_login.
        return User.objects.create_user(username=name, role=role, unit=unit)

    def case(self, who, status='open', opened_days_ago=0, closed_days_ago=None):
        now = timezone.now()
        case = Case.objects.create(
            client=self.person,
            assigned_to=who,
            status=status,
            closed_at=now - timedelta(days=closed_days_ago) if closed_days_ago is not None else None,
        )
        # opened_at is auto_now_add, so backdate it directly.
        opened = now - timedelta(days=opened_days_ago, hours=1)
        Case.objects.filter(pk=case.pk).update(opened_at=opened)
        return case

    def get_dashboard(self, user=None):
        self.client.force_login(user or self.sup)
        return self.client.get('/dashboard/')

    def rows_by_name(self, response):
        return {r.username: r for r in response.context['rows']}


class DashboardTableTests(DashboardTestBase):
    def test_lists_only_caseworkers_in_the_supervisors_unit(self):
        self.case(self.a1)
        self.case(self.b1)
        r = self.get_dashboard()
        self.assertEqual(set(self.rows_by_name(r)), {'a1', 'a2', 'a3'})
        self.assertEqual(r.context['totals']['open'], 1)  # b1's case is not counted

    def test_counts_and_oldest_open_age(self):
        self.case(self.a1, opened_days_ago=5)
        self.case(self.a1, opened_days_ago=2)
        self.case(self.a1, status='pending')
        self.case(self.a1, status='closed', closed_days_ago=29)  # inside the window
        self.case(self.a1, status='closed', closed_days_ago=31)  # outside it
        self.case(self.a2, opened_days_ago=1)
        rows = self.rows_by_name(self.get_dashboard())
        a1 = rows['a1']
        self.assertEqual(
            (a1.open_count, a1.pending_count, a1.closed_30, a1.oldest_open_days), (2, 1, 1, 5)
        )
        a3 = rows['a3']  # a caseworker with no cases still appears
        self.assertEqual((a3.open_count, a3.oldest_open_days), (0, None))

    def test_unit_totals(self):
        self.case(self.a1)
        self.case(self.a2)
        self.case(self.a2, status='pending')
        self.case(self.a1, status='closed', closed_days_ago=3)
        self.case(self.b1)  # other unit
        totals = self.get_dashboard().context['totals']
        self.assertEqual(totals, {'open': 2, 'pending': 1, 'closed_30': 1})

    def test_busiest_caseworker_listed_first(self):
        self.case(self.a2)
        self.case(self.a2)
        self.case(self.a1)
        names = [r.username for r in self.get_dashboard().context['rows']]
        self.assertEqual(names[:2], ['a2', 'a1'])

    @override_settings(CASELOAD_OVERLOAD_THRESHOLD=2)
    def test_overload_flag_triggers_only_above_the_threshold(self):
        for _ in range(2):
            self.case(self.a1)  # exactly N open: not flagged
        for _ in range(3):
            self.case(self.a2)  # N + 1 open: flagged
        r = self.get_dashboard()
        rows = self.rows_by_name(r)
        self.assertFalse(rows['a1'].overloaded)
        self.assertTrue(rows['a2'].overloaded)
        self.assertContains(r, 'class="overloaded"', count=1)

    def test_pending_cases_do_not_count_toward_the_overload_flag(self):
        with override_settings(CASELOAD_OVERLOAD_THRESHOLD=1):
            for _ in range(3):
                self.case(self.a1, status='pending')
            self.assertFalse(self.rows_by_name(self.get_dashboard())['a1'].overloaded)

    def test_supervisor_without_a_unit_sees_no_caseworkers(self):
        # Unit-less caseworkers must not leak to a unit-less supervisor.
        lone = self.user('lone', 'caseworker')
        self.case(lone)
        r = self.get_dashboard(self.user('sup_none', 'supervisor'))
        self.assertEqual(list(r.context['rows']), [])
        self.assertEqual(r.context['totals']['open'], 0)

    def test_caseworker_and_admin_get_403(self):
        for who in [self.a1, self.user('admin', 'admin')]:
            self.client.force_login(who)
            self.assertEqual(self.client.get('/dashboard/').status_code, 403)


class DashboardQueryTests(DashboardTestBase):
    def count_queries(self):
        self.client.force_login(self.sup)
        with CaptureQueriesContext(connection) as ctx:
            self.assertEqual(self.client.get('/dashboard/').status_code, 200)
        return len(ctx)

    def test_query_count_does_not_grow_with_caseworkers_or_cases(self):
        self.case(self.a1)
        baseline = self.count_queries()
        for i in range(8):
            who = self.user(f'extra{i}', 'caseworker', self.unit_a)
            self.case(who)
            self.case(who, status='pending')
        self.assertEqual(self.count_queries(), baseline)
        self.assertLessEqual(baseline, 6)


class DrillDownTests(DashboardTestBase):
    def get(self, who, target):
        self.client.force_login(who)
        return self.client.get(f'/dashboard/caseworker/{target.pk}/')

    def test_lists_that_caseworkers_open_cases_oldest_first(self):
        newer = self.case(self.a1, opened_days_ago=1)
        older = self.case(self.a1, opened_days_ago=9)
        self.case(self.a1, status='pending')
        self.case(self.a2)  # someone else's
        r = self.get(self.sup, self.a1)
        self.assertEqual(list(r.context['cases']), [older, newer])

    def test_caseworker_from_another_unit_is_403(self):
        self.assertEqual(self.get(self.sup, self.b1).status_code, 403)

    def test_unit_less_supervisor_is_403_even_for_a_unit_less_caseworker(self):
        lone = self.user('lone', 'caseworker')
        self.assertEqual(self.get(self.user('sup_none', 'supervisor'), lone).status_code, 403)

    def test_non_caseworker_target_is_404(self):
        self.assertEqual(self.get(self.sup, self.sup).status_code, 404)

    def test_caseworkers_cannot_use_the_drill_down(self):
        self.assertEqual(self.get(self.a1, self.a2).status_code, 403)
