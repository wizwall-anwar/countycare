import random
from datetime import timedelta

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from faker import Faker

from core.management.commands.seed_users import DEMO_PASSWORDS
from core.middleware import acting_as
from core.models import Case, CaseNote, Client, Unit, User

SEED = 2026
N_CLIENTS, N_CASES, N_NOTES = 30, 50, 200
EXTRA_CASEWORKERS = ['maria.lopez', 'james.carter']  # plus the `caseworker` demo login = 3
CASE_TYPES = ['CalFresh', 'Medi-Cal', 'CalWORKs', 'General Relief', 'IHSS']
LANGUAGES = ['English'] * 7 + ['Spanish'] * 3
# Uneven on purpose: the first caseworker ends up over the dashboard's overload threshold.
WORKLOAD_WEIGHTS = [5, 3, 2]
STATUS_WEIGHTS = [('open', 6), ('pending', 2), ('closed', 2)]
NOTE_OPENERS = [
    'Phone call with client:', 'Home visit:', 'Reviewed documents:', 'Spoke with landlord:',
    'Follow-up call:', 'Client came in:', 'Left voicemail:', 'Verified income:',
]
NOTE_BODIES = [
    'confirmed current address and household size.',
    'requested proof of income; client will bring pay stubs next week.',
    'explained the renewal deadline and next steps.',
    'client reports a change in employment; updating the file.',
    'interpreter used; client understood the program requirements.',
    'documents received and scanned to the file.',
    'client unreachable, will retry tomorrow.',
    'eligibility questions answered; no further action needed this week.',
]


class Command(BaseCommand):
    help = 'Load deterministic fictional demo data (Faker, fixed seed). Clears client data first.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--if-empty', action='store_true', help='Do nothing when clients already exist (safe on every deploy).'
        )

    def handle(self, *args, **options):
        if options['if_empty'] and Client.objects.exists():
            self.stdout.write('Clients already exist; skipping seed_demo.')
            return

        call_command('seed_users', stdout=self.stdout)
        unit = Unit.objects.get(name='Demo Unit')
        workers = [User.objects.get(username='caseworker')]
        for username in EXTRA_CASEWORKERS:
            worker, _ = User.objects.update_or_create(
                username=username, defaults={'role': User.Role.CASEWORKER, 'unit': unit}
            )
            worker.set_password(DEMO_PASSWORDS[User.Role.CASEWORKER])
            worker.save()
            workers.append(worker)

        rng = random.Random(SEED)
        Faker.seed(SEED)
        fake = Faker('en_US')
        now = timezone.now()

        with transaction.atomic():
            # ORM deletes (not bulk SQL) so the clearing itself is audited.
            for model in (CaseNote, Case, Client):
                for obj in model.objects.all():
                    obj.delete()

            clients = []
            for _ in range(N_CLIENTS):
                with acting_as(rng.choice(workers)):
                    clients.append(Client.objects.create(
                        name=fake.name(),
                        dob=fake.date_of_birth(minimum_age=18, maximum_age=90),
                        address=fake.street_address() + ', Red Bluff, CA',
                        phone=f'(530) 555-{rng.randint(100, 199):04d}',  # 555-01xx: reserved for fiction
                        ssn_last4=f'{rng.randint(0, 9999):04d}',
                        primary_language=rng.choice(LANGUAGES),
                        household_size=rng.randint(1, 6),
                    ))

            statuses = [s for s, w in STATUS_WEIGHTS for _ in range(w)]
            cases = []
            for i in range(N_CASES):
                worker = rng.choices(workers, WORKLOAD_WEIGHTS)[0]
                status = rng.choice(statuses)
                # Every client gets a case first; the rest go to random clients.
                client = clients[i] if i < N_CLIENTS else rng.choice(clients)
                opened = now - timedelta(days=rng.randint(1, 120), hours=rng.randint(0, 23))
                closed = opened + timedelta(days=rng.randint(1, 30)) if status == 'closed' else None
                with acting_as(worker):
                    case = Case.objects.create(
                        client=client, assigned_to=worker, status=status,
                        case_type=rng.choice(CASE_TYPES), closed_at=closed,
                    )
                # opened_at is auto_now_add; backdate it directly (seed data only).
                Case.objects.filter(pk=case.pk).update(opened_at=opened)
                case.opened_at = opened
                cases.append(case)

            for _ in range(N_NOTES):
                case = rng.choice(cases)
                end = case.closed_at or now
                created = case.opened_at + (end - case.opened_at) * rng.random()
                with acting_as(case.assigned_to):
                    note = CaseNote.objects.create(
                        case=case, author=case.assigned_to,
                        body=f'{rng.choice(NOTE_OPENERS)} {rng.choice(NOTE_BODIES)}',
                    )
                CaseNote.objects.filter(pk=note.pk).update(created_at=created)

        self.stdout.write(f'Seeded {N_CLIENTS} clients, {N_CASES} cases, {N_NOTES} notes.')
