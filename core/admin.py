"""IT-admin back office (ADR 0002): users, units and a read-only audit trail.

Client, Case and CaseNote are deliberately NOT registered: the IT admin sees no client data.
"""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import AuditLog, Unit, User


class AdminRoleOnly:
    """Permissions follow User.role == 'admin', not Django's per-model permission rows."""

    def _allowed(self, request):
        return self.admin_site.has_permission(request)

    def has_module_permission(self, request):
        return self._allowed(request)

    def has_view_permission(self, request, obj=None):
        return self._allowed(request)

    def has_add_permission(self, request):
        return self._allowed(request)

    def has_change_permission(self, request, obj=None):
        return self._allowed(request)

    def has_delete_permission(self, request, obj=None):
        return self._allowed(request)


@admin.register(User)
class UserAdmin(AdminRoleOnly, DjangoUserAdmin):
    list_display = ('username', 'get_full_name', 'role', 'unit', 'is_active', 'last_login')
    list_filter = ('role', 'unit', 'is_active')
    search_fields = ('username', 'first_name', 'last_name', 'email')
    list_select_related = ('unit',)
    # is_staff/is_superuser/groups are omitted on purpose: access is decided by role alone.
    fieldsets = (
        (None, {'fields': ('username', 'password')}),
        ('Personal info', {'fields': ('first_name', 'last_name', 'email')}),
        ('Access', {'fields': ('role', 'unit', 'is_active')}),
        ('Dates', {'fields': ('last_login', 'date_joined')}),
    )
    add_fieldsets = (
        (None, {'classes': ('wide',), 'fields': ('username', 'password1', 'password2', 'role', 'unit')}),
    )

    def has_delete_permission(self, request, obj=None):
        # Deleting a user would orphan their cases (SET_NULL) and hide them from everyone. Deactivate.
        return False


@admin.register(Unit)
class UnitAdmin(AdminRoleOnly, admin.ModelAdmin):
    list_display = ('name', 'supervisor')
    search_fields = ('name', 'supervisor__username')
    list_select_related = ('supervisor',)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'supervisor':
            kwargs['queryset'] = User.objects.filter(role=User.Role.SUPERVISOR)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(AuditLog)
class AuditLogAdmin(AdminRoleOnly, admin.ModelAdmin):
    """Read-only for everyone, superusers included. `changes` is hidden: it holds client PII."""

    list_display = ('timestamp', 'actor', 'action', 'model_name', 'object_id', 'ip')
    list_filter = ('action', 'model_name')
    search_fields = ('actor__username', 'object_id')
    list_select_related = ('actor',)
    exclude = ('changes',)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
