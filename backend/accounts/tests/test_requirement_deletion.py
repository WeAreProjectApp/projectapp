"""What is classified can be deleted on the database of production, which looks at every step of a deletion."""
import pytest

from accounts.models import (
    Requirement, RequirementAssignment, RequirementCase, RequirementCatalog, RequirementDatum, RequirementSection, RequirementTestData,
)
from accounts.services import requirement_conversion as conversion
from accounts.services.delivery_workflow import mutate_node
from accounts.tests.delivery_helpers import build_delivery_context, version
from accounts.tests.requirement_category_helpers import classify, labels
from accounts.tests.requirement_conversion_helpers import entry, keep, label, old_library
from accounts.tests.requirement_test_data_helpers import add, classified, library, reading, roles, write

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures('non_deferring_constraints')]
READER = {'category': 'roles', 'subcategory': 'lector'}


def left():
    models = (RequirementCase, RequirementSection, RequirementCatalog, RequirementDatum, RequirementAssignment, RequirementTestData)
    return [model.__name__ for model in models if model.objects.exists()]


# Django vaciaba la llave antes de borrar la fila, y la base la rechazaba: la propuesta no se podía borrar.
def test_a_proposal_takes_its_discovery_with_it(admin_user):
    proposal = classified(admin_user, library())
    write(admin_user, proposal, *(add(level, {'label': 'Sala'}) for level in ({'general': True}, {'category': 'roles'}, READER)))
    general = reading(proposal)['general'][0]['id']
    write(admin_user, proposal, {'req_id': 'REQ-002', 'mode': 'point', 'ids': [general]})

    proposal.delete()

    assert left() == []


# Lo que conserva las dos formas mientras se puede volver también se va con su propuesta.
def test_a_converted_proposal_takes_both_forms_with_it(admin_user):
    proposal = old_library()
    roles(admin_user, {'proposal': proposal})
    reader = RequirementCatalog.objects.get(proposal=proposal).categories.get(key='roles').subcategories.get(key='lector')
    keep(entry('Cuenta', 'ana'), subcategory=reader)
    keep(entry('Libro', 'LIB-0102'), proposal=proposal, req_id='REQ-002')
    label(proposal, 'REQ-002', reader)
    conversion.convert()

    proposal.delete()

    assert left() == []


# Una guía escrita a mano que tenía categorías decía «identificador duplicado» y no se borraba.
def test_a_guide_with_categories_can_be_deleted():
    context = build_delivery_context()
    target = {'project': context.project}
    roles(context.admin, target)
    classify(context.admin, target, context.second.pk, labels(('roles', 'lector')))

    mutate_node(context.project.pk, context.admin, 'requirements', {'expected_version': version(context)}, context.second.pk, delete=True)

    assert not Requirement.objects.filter(pk=context.second.pk).exists()
    assert not RequirementAssignment.objects.exists()
