from django.core.management.base import BaseCommand

from core.models import Unit, User

# Public demo-site credentials (listed in the README). Fictional accounts, per-role passwords.
DEMO_PASSWORDS = {
    User.Role.CASEWORKER: 'Tehama-Case-4821',
    User.Role.SUPERVISOR: 'Tehama-Super-7395',
    User.Role.ADMIN: 'Tehama-Admin-2608',
}


class Command(BaseCommand):
    help = 'Create (or reset) one demo user per role. Idempotent.'

    def handle(self, *args, **options):
        unit, _ = Unit.objects.get_or_create(name='Demo Unit')
        specs = [
            ('caseworker', User.Role.CASEWORKER, unit),
            ('supervisor', User.Role.SUPERVISOR, unit),
            # /admin is gated on role == 'admin' alone, so no staff/superuser flags (least privilege).
            ('itadmin', User.Role.ADMIN, None),
        ]
        for username, role, user_unit in specs:
            user, _ = User.objects.update_or_create(
                username=username,
                defaults={'role': role, 'unit': user_unit, 'is_staff': False, 'is_superuser': False},
            )
            user.set_password(DEMO_PASSWORDS[role])
            user.save()
            self.stdout.write(f'{username} ({role})')

        unit.supervisor = User.objects.get(username='supervisor')
        unit.save()
