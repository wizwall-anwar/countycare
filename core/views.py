import json
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Min, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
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


def _is_ajax(request):
    return request.headers.get('X-Requested-With') == 'XMLHttpRequest'


def _payload(request):
    """Form POST from the fallback forms, or JSON body from the React islands."""
    if request.content_type == 'application/json':
        try:
            return json.loads(request.body or '{}')
        except ValueError:
            return {}
    return request.POST


def _status_choices():
    return [[value, label] for value, label in Case.Status.choices]


@caseworker_required
def cases(request):
    base = Case.objects.for_user(request.user).select_related('client').order_by('-opened_at', '-pk')
    status = request.GET.get('status', '')
    if status in Case.Status.values:
        qs = base.filter(status=status)
    else:
        status = ''  # unknown value: show everything
        qs = base
    # The React island gets the full caseload (it filters client-side); the server-rendered
    # fallback table uses the URL-filtered queryset.
    caseload = {
        'cases': [
            {
                'pk': c.pk,
                'client_name': c.client.name,
                'case_type': c.case_type,
                'status': c.status,
                'status_display': c.get_status_display(),
                'opened_at': timezone.localtime(c.opened_at).strftime('%Y-%m-%d'),
            }
            for c in base
        ],
        'statuses': _status_choices(),
    }
    return render(
        request,
        'core/cases.html',
        {'cases': qs, 'status': status, 'statuses': Case.Status.choices, 'caseload': caseload},
    )


def _note_json(note):
    return {
        'body': note.body,
        'author': note.author.get_username() if note.author else 'Unknown',
        'created_at': timezone.localtime(note.created_at).strftime('%Y-%m-%d %H:%M'),
    }


def case_detail(request, pk):
    case = _case_for(request, pk)
    notes = case.notes.select_related('author').order_by('created_at', 'pk')
    actions = {
        'pk': case.pk,
        'status': case.status,
        'status_display': case.get_status_display(),
        'statuses': _status_choices(),
        'notes': [_note_json(n) for n in notes],
        'note_url': reverse('case_add_note', args=[case.pk]),
        'status_url': reverse('case_set_status', args=[case.pk]),
    }
    return render(
        request,
        'core/case_detail.html',
        {
            'case': case,
            'notes': notes,
            'note_form': CaseNoteForm(),
            'status_form': StatusForm(initial={'status': case.status}),
            'actions': actions,
        },
    )


@require_POST
def case_add_note(request, pk):
    case = _case_for(request, pk)
    form = CaseNoteForm(_payload(request))
    if form.is_valid():
        note = form.save(commit=False)
        note.case, note.author = case, request.user
        note.save()
        if _is_ajax(request):
            return JsonResponse(_note_json(note))
    elif _is_ajax(request):
        return JsonResponse({'error': 'A note cannot be empty.'}, status=400)
    else:
        messages.error(request, 'A note cannot be empty.')
    return redirect('case_detail', pk=pk)


@require_POST
def case_set_status(request, pk):
    case = _case_for(request, pk)
    form = StatusForm(_payload(request))
    if form.is_valid():
        case.change_status(form.cleaned_data['status'])
        if _is_ajax(request):
            case.refresh_from_db()
            return JsonResponse({'status': case.status, 'status_display': case.get_status_display()})
        messages.success(request, f'Status is now {case.get_status_display()}.')
    elif _is_ajax(request):
        return JsonResponse({'error': 'Choose a valid status.'}, status=400)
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
