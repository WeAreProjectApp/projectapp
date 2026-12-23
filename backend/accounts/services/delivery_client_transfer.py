"""Keep the previous client's frozen delivery history under its owner."""
from django.db import transaction
from rest_framework.exceptions import ValidationError

from accounts.models import Project
from accounts.services.delivery_access import DeliveryConflict, require_admin
from accounts.services.project_client_transfer import (
    DELIVERY_CODE,
    SAME_PERSON_RESOURCES,
    client_transfer_blockers,
)


def assert_delivery_client_transfer_safe(project, new_client, *, actor=None, same_person=False):
    """Return the locked current project or reject before any transfer writes.

    Both service and Django Admin callers must hold their surrounding write
    transaction. This nested transaction retains its lock until that ends.
    The optional actor lets an authenticated service enforce its admin boundary.
    ``same_person`` is only for merging (or splitting back) two profiles of one
    client: the proposal and the documents move with the project, so an approved
    package or something already shown does not hold it.
    """
    if actor is not None:
        require_admin(actor)
    with transaction.atomic():
        current = Project.objects.select_for_update().select_related('client').get(pk=project.pk)
        if current.client_id != project.client_id:
            raise DeliveryConflict('El cliente del proyecto cambió. Revisa el propietario actual antes de continuar.')
        if current.client_id == new_client.pk:
            return current
        from accounts.models_requirement_packages import PackageOrder, PackageRequest
        if PackageOrder.objects.filter(project=current).exists() or PackageRequest.objects.filter(project=current).exists():
            raise ValidationError({'detail': 'El proyecto conserva compras o solicitudes por tallas del cliente original. No se trasladan automáticamente.',
                                   'code': 'package_client_transfer_blocked'})
        evaluation = client_transfer_blockers(current, new_client, lock=True)
        allowed = SAME_PERSON_RESOURCES if same_person else ()
        held = [row for row in evaluation['blockers']
                if row['code'] == DELIVERY_CODE and row['resource_type'] not in allowed]
        if held:
            error = ValidationError({'detail': held[0]['message'], 'code': DELIVERY_CODE})
            error.detail.update(evaluation)
            raise error
        return current
