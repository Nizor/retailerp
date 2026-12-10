from django.contrib.auth.mixins import UserPassesTestMixin
from django.core.exceptions import PermissionDenied

from .tenancy import TenantAccessMixin


class RoleRequiredMixin(TenantAccessMixin, UserPassesTestMixin):
    allowed_roles = []  # list of role strings: 'admin', 'manager', 'cashier'

    def test_func(self):
        try:
            role = self.request.user.profile.role
        except AttributeError:
            role = "admin" if self.request.user.is_superuser else None
        if role in self.allowed_roles:
            return True
        raise PermissionDenied("You don't have permission to access this page.")


class AdminRequiredMixin(RoleRequiredMixin):
    allowed_roles = ["owner", "admin"]


class ManagerRequiredMixin(RoleRequiredMixin):
    allowed_roles = ["owner", "admin", "manager"]


class CashierRequiredMixin(RoleRequiredMixin):
    allowed_roles = ["owner", "admin", "manager", "cashier"]
