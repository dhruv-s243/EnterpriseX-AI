from rest_framework.permissions import SAFE_METHODS, BasePermission

from .models import Role


def _is_active_authenticated(user) -> bool:
    return bool(user and user.is_authenticated and user.is_active)


class IsEmployeeOrAbove(BasePermission):
    """Allows any authenticated active user (Employee, Manager, or Admin)."""

    message = "Authentication with an active enterprise account is required."

    def has_permission(self, request, view) -> bool:
        return _is_active_authenticated(request.user)


class IsManagerOrAdmin(BasePermission):
    """Allows access only to users with Manager or Admin role."""

    message = "Manager or Admin role is required for this operation."

    def has_permission(self, request, view) -> bool:
        return _is_active_authenticated(request.user) and request.user.has_role(
            Role.MANAGER, Role.ADMIN
        )


class IsAdminRole(BasePermission):
    """Allows access only to Admin users."""

    message = "Admin role is required for this operation."

    def has_permission(self, request, view) -> bool:
        return _is_active_authenticated(request.user) and request.user.has_role(Role.ADMIN)


class ReadOnlyOrAdmin(BasePermission):
    """Read access for all authenticated users; write access restricted to Admin."""

    message = "Only Admin users can modify this resource."

    def has_permission(self, request, view) -> bool:
        if not _is_active_authenticated(request.user):
            return False
        if request.method in SAFE_METHODS:
            return True
        return request.user.has_role(Role.ADMIN)


class ReadOnlyOrManagerAdmin(BasePermission):
    """Read access for all authenticated users; write access for Manager or Admin."""

    message = "Manager or Admin role is required to modify this resource."

    def has_permission(self, request, view) -> bool:
        if not _is_active_authenticated(request.user):
            return False
        if request.method in SAFE_METHODS:
            return True
        return request.user.has_role(Role.MANAGER, Role.ADMIN)


class IsSelfOrAdmin(BasePermission):
    """Object-level permission allowing users to access their own record or Admins any record."""

    message = "You do not have permission to access this user record."

    def has_permission(self, request, view) -> bool:
        return _is_active_authenticated(request.user)

    def has_object_permission(self, request, view, obj) -> bool:
        if request.user.has_role(Role.ADMIN):
            return True
        return getattr(obj, "id", None) == request.user.id


class HasAllowedRoles(BasePermission):
    """
    Generic role checker that inspects `view.allowed_roles` (iterable of Role values).
    Defaults to denying access if `allowed_roles` is not explicitly configured on the view.
    """

    message = "Your role does not permit this action."

    def has_permission(self, request, view) -> bool:
        if not _is_active_authenticated(request.user):
            return False
        allowed_roles = getattr(view, "allowed_roles", ())
        return request.user.has_role(*allowed_roles)
