from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import redirect, render

from .decorators import caseworker_required, supervisor_required
from .forms import ClientForm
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


# Placeholders so the role redirects land somewhere; real pages in blocks 5 and 6.
@caseworker_required
def cases(request):
    return render(request, 'core/placeholder.html', {'title': 'My caseload'})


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


@supervisor_required
def dashboard(request):
    return render(request, 'core/placeholder.html', {'title': 'Supervisor dashboard'})
