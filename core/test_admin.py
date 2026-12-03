from django.contrib import admin
from django.test import TestCase, override_settings

from .models import AuditLog, Case, CaseNote, Client, Unit, User


@override_settings(STORAGES={
    # Rendering admin pages needs static URLs; the manifest only exists after collectstatic.
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
})
class AdminTestBase(TestCase):
    def setUp(self):
        self.unit = Unit.objects.create(name='A')
        self.admin_user = self.user('itadmin', 'admin')
        self.caseworker = self.user('cw', 'caseworker', self.unit)
        self.supervisor = self.user('sup', 'supervisor', self.unit)

    def user(self, name, role, unit=None, **extra):
        # No password: tests use force_login.
        return User.objects.create_user(username=name, role=role, unit=unit, **extra)

    def get(self, who, path):
        self.client.force_login(who)
        return self.client.get(path)


class AdminAccessTests(AdminTestBase):
    PATHS = ['/admin/', '/admin/core/user/', '/admin/core/unit/', '/admin/core/auditlog/']

    def test_non_admin_roles_get_403(self):
        for who in [self.caseworker, self.supervisor]:
            for path in self.PATHS:
                self.assertEqual(self.get(who, path).status_code, 403, (who.role, path))

    def test_staff_or_superuser_flags_do_not_grant_access(self):
        boss = self.user('boss', 'caseworker', is_staff=True, is_superuser=True)
        for path in self.PATHS:
            self.assertEqual(self.get(boss, path).status_code, 403, path)

    def test_admin_role_gets_in_without_staff_or_superuser_flags(self):
        self.assertFalse(self.admin_user.is_staff or self.admin_user.is_superuser)
        for path in self.PATHS:
            self.assertEqual(self.get(self.admin_user, path).status_code, 200, path)

    def test_inactive_admin_is_refused(self):
        self.admin_user.is_active = False
        self.admin_user.save()
        self.assertNotEqual(self.get(self.admin_user, '/admin/').status_code, 200)

    def test_no_client_data_models_in_the_admin(self):
        for model in (Client, Case, CaseNote):
            self.assertFalse(admin.site.is_registered(model), model.__name__)
        for model in (Client, Case, CaseNote):
            path = f'/admin/core/{model._meta.model_name}/'
            self.assertEqual(self.get(self.admin_user, path).status_code, 404, path)


class AuditLogAdminTests(AdminTestBase):
    def test_audit_log_is_read_only_even_for_a_superuser_admin(self):
        root = self.user('root', 'admin', is_staff=True, is_superuser=True)
        entry = AuditLog.objects.create(action='create', model_name='X', object_id='1')
        self.client.force_login(root)
        self.assertEqual(self.client.get('/admin/core/auditlog/add/').status_code, 403)
        self.assertEqual(self.client.post(f'/admin/core/auditlog/{entry.pk}/change/', {'action': 'x'}).status_code, 403)
        self.assertEqual(self.client.post(f'/admin/core/auditlog/{entry.pk}/delete/', {'post': 'yes'}).status_code, 403)
        self.assertTrue(AuditLog.objects.filter(pk=entry.pk, action='create').exists())

    def test_list_and_detail_are_viewable_but_hide_the_changes_snapshot(self):
        self.client.force_login(self.caseworker)
        person = Client.objects.create(name='Zelda Unmistakable', ssn_last4='4321')
        row = AuditLog.objects.get(model_name='Client', object_id=str(person.pk))
        self.assertIn('Zelda Unmistakable', str(row.changes))  # the snapshot does hold PII...
        for path in ['/admin/core/auditlog/', f'/admin/core/auditlog/{row.pk}/change/']:
            r = self.get(self.admin_user, path)
            self.assertEqual(r.status_code, 200)
            self.assertNotContains(r, 'Zelda')  # ...and the admin must not show it
            self.assertNotContains(r, '4321')


class AdminEditingTests(AdminTestBase):
    def test_admin_can_change_a_users_role_and_unit_and_it_is_audited(self):
        self.client.force_login(self.admin_user)
        r = self.client.post(
            f'/admin/core/user/{self.caseworker.pk}/change/',
            {'username': 'cw', 'first_name': '', 'last_name': '', 'email': '', 'role': 'supervisor',
             'unit': '', 'is_active': 'on', 'last_login': '', 'date_joined_0': '2026-01-01', 'date_joined_1': '00:00:00'},
        )
        self.assertEqual(r.status_code, 302, getattr(r, 'context', None) and r.context['adminform'].errors)
        self.caseworker.refresh_from_db()
        self.assertEqual((self.caseworker.role, self.caseworker.unit), ('supervisor', None))
        row = AuditLog.objects.filter(model_name='User', object_id=str(self.caseworker.pk), action='update').first()
        self.assertEqual(row.actor, self.admin_user)

    def test_users_cannot_be_deleted_from_the_admin(self):
        self.client.force_login(self.admin_user)
        url = f'/admin/core/user/{self.caseworker.pk}/delete/'
        self.assertEqual(self.client.post(url, {'post': 'yes'}).status_code, 403)
        self.assertTrue(User.objects.filter(pk=self.caseworker.pk).exists())

    def test_unit_changes_are_audited(self):
        self.client.force_login(self.admin_user)
        self.client.post(f'/admin/core/unit/{self.unit.pk}/change/', {'name': 'Renamed', 'supervisor': self.supervisor.pk})
        self.unit.refresh_from_db()
        self.assertEqual(self.unit.supervisor, self.supervisor)
        row = AuditLog.objects.filter(model_name='Unit', action='update').first()
        self.assertEqual(row.actor, self.admin_user)

    def test_unit_supervisor_choices_are_supervisors_only(self):
        r = self.get(self.admin_user, f'/admin/core/unit/{self.unit.pk}/change/')
        choices = {u.pk for u in r.context['adminform'].form.fields['supervisor'].queryset}
        self.assertEqual(choices, {self.supervisor.pk})
