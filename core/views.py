from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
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


# Placeholder until block 6.
@supervisor_required
def dashboard(request):
    return render(request, 'core/placeholder.html', {'title': 'Supervisor dashboard'})
