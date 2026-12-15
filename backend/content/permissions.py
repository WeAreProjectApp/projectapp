from rest_framework.permissions import BasePermission


class IsSuperUser(BasePermission):
    """
    Allows access only to authenticated superusers.

    Used by the accounting module (módulo contable): financial data is
    restricted to the company owners, not regular panel staff.
    """

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_superuser
        )


class CanDownloadDocumentPDF(BasePermission):
    """Use the same staff permission for a document PDF in Panel and MCP."""

    @staticmethod
    def allows_actor(actor):
        return bool(actor and actor.is_active and actor.is_staff)

    def has_permission(self, request, view):
        return self.allows_actor(request.user)
