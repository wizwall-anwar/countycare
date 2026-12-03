from functools import update_wrapper

from django.contrib.admin import AdminSite
from django.contrib.admin.apps import AdminConfig
from django.core.exceptions import PermissionDenied


class CountyAdminConfig(AdminConfig):
    """Swaps django.contrib.admin's default site for ours (listed in INSTALLED_APPS)."""

    default_site = 'core.adminsite.CountyAdminSite'


class CountyAdminSite(AdminSite):
    """Back office for the IT admin role only. Gated on User.role, not is_staff/is_superuser."""

    site_header = 'CountyCare administration'
    site_title = 'CountyCare admin'

    def has_permission(self, request):
        user = request.user
        return user.is_active and getattr(user, 'role', None) == 'admin'

    def admin_view(self, view, cacheable=False):
        inner = super().admin_view(view, cacheable)

        def wrapper(request, *args, **kwargs):
            # Stock behaviour bounces a logged-in non-admin to the admin login form; a 403 is clearer.
            # (Anonymous users never get here: LoginRequiredMiddleware redirects them first.)
            if request.user.is_authenticated and not self.has_permission(request):
                raise PermissionDenied
            return inner(request, *args, **kwargs)

        return update_wrapper(wrapper, inner)
