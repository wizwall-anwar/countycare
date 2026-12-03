from django.contrib.auth.decorators import login_not_required
from django.http import HttpResponse
from django.shortcuts import redirect, render

from .decorators import caseworker_required, supervisor_required
from .models import User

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


@supervisor_required
def dashboard(request):
    return render(request, 'core/placeholder.html', {'title': 'Supervisor dashboard'})
