from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied

from .models import User


def role_required(role):
    """Allow only users whose `role` matches exactly; 403 otherwise."""

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if request.user.role != role:
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


caseworker_required = role_required(User.Role.CASEWORKER)
supervisor_required = role_required(User.Role.SUPERVISOR)
admin_required = role_required(User.Role.ADMIN)
