from django.core.management.base import BaseCommand

from core.models import Unit, User

# Demo-only password; rotated in block 8 before deploy (see README).
DEMO_PASSWORD = 'demo1234'


class Command(BaseCommand):
    help = 'Create (or reset) one demo user per role. Idempotent.'

    def handle(self, *args, **options):
        unit, _ = Unit.objects.get_or_create(name='Demo Unit')
        specs = [
            ('caseworker', User.Role.CASEWORKER, unit, {}),
            ('supervisor', User.Role.SUPERVISOR, unit, {}),
            # Superuser for now so /admin works; restricted to role='admin' in block 7.
            ('itadmin', User.Role.ADMIN, None, {'is_staff': True, 'is_superuser': True}),
        ]
        for username, role, user_unit, extra in specs:
            user, _ = User.objects.update_or_create(
                username=username, defaults={'role': role, 'unit': user_unit, **extra}
            )
            user.set_password(DEMO_PASSWORD)
            user.save()
            self.stdout.write(f'{username} ({role})')

        unit.supervisor = User.objects.get(username='supervisor')
        unit.save()
