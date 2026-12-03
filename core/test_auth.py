from django.core.management import call_command
from django.test import TestCase

from .management.commands.seed_users import DEMO_PASSWORDS
from .models import AuditLog, User


def make_user(role, **kw):
    return User.objects.create_user(username=role, password='pw', role=role, **kw)


class LoginRequiredTests(TestCase):
    def test_unauthenticated_redirected_to_login(self):
        for url in ['/', '/cases/', '/dashboard/']:
            r = self.client.get(url)
            self.assertEqual(r.status_code, 302, url)
            self.assertTrue(r['Location'].startswith('/login/'), url)

    def test_admin_uses_the_single_login_page(self):
        r = self.client.get('/admin/', follow=True)
        self.assertEqual(r.redirect_chain[-1][0], '/login/?next=%2Fadmin%2F')

    def test_login_and_healthz_are_public(self):
        self.assertEqual(self.client.get('/login/').status_code, 200)
        self.assertEqual(self.client.get('/healthz').status_code, 200)


class RoleEnforcementTests(TestCase):
    def test_caseworker_gets_403_on_dashboard(self):
        self.client.force_login(make_user('caseworker'))
        self.assertEqual(self.client.get('/dashboard/').status_code, 403)

    def test_supervisor_and_admin_get_403_on_cases(self):
        for role in ['supervisor', 'admin']:
            self.client.force_login(make_user(role))
            self.assertEqual(self.client.get('/cases/').status_code, 403, role)

    def test_each_role_reaches_its_own_page(self):
        self.client.force_login(make_user('caseworker'))
        self.assertEqual(self.client.get('/cases/').status_code, 200)
        self.client.force_login(make_user('supervisor'))
        self.assertEqual(self.client.get('/dashboard/').status_code, 200)

    def test_home_redirects_by_role(self):
        expected = {'caseworker': '/cases/', 'supervisor': '/dashboard/', 'admin': '/admin/'}
        for role, url in expected.items():
            self.client.force_login(make_user(role))
            self.assertRedirects(self.client.get('/'), url, fetch_redirect_response=False)
            self.client.logout()
            User.objects.all().delete()


class AuthAuditTests(TestCase):
    def setUp(self):
        self.user = make_user('caseworker')

    def test_login_writes_one_login_row_and_no_last_login_update_row(self):
        AuditLog.objects.all().delete()
        self.client.post('/login/', {'username': 'caseworker', 'password': 'pw'})
        rows = AuditLog.objects.filter(model_name='User', object_id=str(self.user.pk))
        self.assertEqual([r.action for r in rows], ['login'])
        self.assertEqual(rows[0].actor, self.user)
        self.assertEqual(rows[0].ip, '127.0.0.1')

    def test_logout_writes_logout_row(self):
        self.client.force_login(self.user)
        self.client.post('/logout/')
        self.assertTrue(
            AuditLog.objects.filter(
                action='logout', model_name='User', object_id=str(self.user.pk)
            ).exists()
        )


class SeedUsersTests(TestCase):
    def test_creates_one_user_per_role_and_is_idempotent(self):
        call_command('seed_users', verbosity=0)
        call_command('seed_users', verbosity=0)
        self.assertEqual(
            sorted(User.objects.values_list('role', flat=True)),
            ['admin', 'caseworker', 'supervisor'],
        )
        self.assertTrue(User.objects.get(username='caseworker').check_password(DEMO_PASSWORDS['caseworker']))
