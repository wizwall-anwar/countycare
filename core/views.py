from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Min, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .decorators import caseworker_required, supervisor_required
from .forms import CaseNoteForm, ClientForm, StatusForm
from .models import Case, User

ROLE_HOME = {
    User.Role.CASEWORKER: 'cases',
    User.Role.SUPERVISOR: 'dashboard',
    User.Role.ADMIN: 'admin:index',
}


def home(request):
    return redirect(ROLE_HOME[request.user.role])


@login_not_required
def healthz(request):
    return HttpResponse('ok')


def _case_for(request, pk):
    """404 if the case doesn't exist, 403 if this user may not see it (ADR 0002)."""
    case = get_object_or_404(Case.objects.select_related('client', 'assigned_to'), pk=pk)
    if not Case.objects.for_user(request.user).filter(pk=pk).exists():
        raise PermissionDenied
    return case


@caseworker_required
def cases(request):
    qs = Case.objects.for_user(request.user).select_related('client').order_by('-opened_at', '-pk')
    status = request.GET.get('status', '')
    if status in Case.Status.values:
        qs = qs.filter(status=status)
    else:
        status = ''  # unknown value: show everything
    return render(
        request,
        'core/cases.html',
        {'cases': qs, 'status': status, 'statuses': Case.Status.choices},
    )


def case_detail(request, pk):
    case = _case_for(request, pk)
    return render(
        request,
        'core/case_detail.html',
        {
            'case': case,
            'notes': case.notes.select_related('author').order_by('created_at', 'pk'),
            'note_form': CaseNoteForm(),
            'status_form': StatusForm(initial={'status': case.status}),
        },
    )


@require_POST
def case_add_note(request, pk):
    case = _case_for(request, pk)
    form = CaseNoteForm(request.POST)
    if form.is_valid():
        note = form.save(commit=False)
        note.case, note.author = case, request.user
        note.save()
    else:
        messages.error(request, 'A note cannot be empty.')
    return redirect('case_detail', pk=pk)


@require_POST
def case_set_status(request, pk):
    case = _case_for(request, pk)
    form = StatusForm(request.POST)
    if form.is_valid():
        case.change_status(form.cleaned_data['status'])
        messages.success(request, f'Status is now {case.get_status_display()}.')
    else:
        messages.error(request, 'Choose a valid status.')
    return redirect('case_detail', pk=pk)


@caseworker_required
def client_new(request):
    form = ClientForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        # Both rows or neither: a client without its case would be invisible to everyone (ADR 0002).
        with transaction.atomic():
            client = form.save(commit=False)
            client.created_by = request.user
            client.save()
            Case.objects.create(client=client, assigned_to=request.user)
        messages.success(request, f'Client {client.name} added and case opened.')
        return redirect('cases')
    return render(request, 'core/client_form.html', {'form': form})


def _unit_caseworkers(user):
    # unit_id=None would match every unit-less caseworker, so a unit-less supervisor gets none.
    if user.unit_id is None:
        return User.objects.none()
    return User.objects.filter(role=User.Role.CASEWORKER, unit_id=user.unit_id)


@supervisor_required
def dashboard(request):
    now = timezone.now()
    recent = now - timedelta(days=30)
    is_open = Q(assigned_cases__status=Case.Status.OPEN)
    # One query for the whole table: counts and oldest-open are computed by the database.
    rows = list(
        _unit_caseworkers(request.user)
        .annotate(
            open_count=Count('assigned_cases', filter=is_open),
            pending_count=Count(
                'assigned_cases', filter=Q(assigned_cases__status=Case.Status.PENDING)
            ),
            closed_30=Count(
                'assigned_cases',
                filter=Q(
                    assigned_cases__status=Case.Status.CLOSED,
                    assigned_cases__closed_at__gte=recent,
                ),
            ),
            oldest_open=Min('assigned_cases__opened_at', filter=is_open),
        )
        .order_by('-open_count', 'username')
    )
    for row in rows:  # per caseworker row, not per case
        row.oldest_open_days = (now - row.oldest_open).days if row.oldest_open else None
        row.overloaded = row.open_count > settings.CASELOAD_OVERLOAD_THRESHOLD
    totals = Case.objects.for_user(request.user).aggregate(
        open=Count('pk', filter=Q(status=Case.Status.OPEN)),
        pending=Count('pk', filter=Q(status=Case.Status.PENDING)),
        closed_30=Count('pk', filter=Q(status=Case.Status.CLOSED, closed_at__gte=recent)),
    )
    return render(
        request,
        'core/dashboard.html',
        {
            'rows': rows,
            'totals': totals,
            'threshold': settings.CASELOAD_OVERLOAD_THRESHOLD,
        },
    )


@supervisor_required
def dashboard_caseworker(request, pk):
    member = get_object_or_404(User, pk=pk, role=User.Role.CASEWORKER)
    if not _unit_caseworkers(request.user).filter(pk=pk).exists():
        raise PermissionDenied
    open_cases = (
        Case.objects.for_user(request.user)
        .filter(assigned_to=member, status=Case.Status.OPEN)
        .select_related('client')
        .order_by('opened_at', 'pk')
    )
    return render(
        request, 'core/dashboard_caseworker.html', {'member': member, 'cases': open_cases}
    )
