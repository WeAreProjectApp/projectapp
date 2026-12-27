"""A case points to a datum of an upper level: it is shown whole there and still kept once."""
import json

import pytest
from rest_framework.exceptions import ValidationError

from accounts.models import RequirementCaseVersion, RequirementDatum
from accounts.services import requirement_outline as outline
from accounts.services.delivery_access import DeliveryConflict
from accounts.services.requirement_catalog_link import link, preview
from accounts.tests.requirement_category_helpers import classify, labels, send
from accounts.tests.requirement_test_data_helpers import (
    SECRET, add, case, classified, library, node, reading, roles, write,
)
from accounts.tests.delivery_helpers import build_delivery_context

pytestmark = pytest.mark.django_db
READERS, LIBRARIANS = ({'category': 'roles', 'subcategory': key} for key in ('lector', 'bibliotecario'))
INTERNAL, GENERAL = {'category': 'equipo', 'subcategory': 'soporte'}, {'general': True}
ACCOUNT = {'label': 'Cuenta', 'value': 'Ana Ruiz · `ana@example.test`', 'password': SECRET}
ADDRESS = {'label': 'Dirección', 'value': 'https://biblioteca.example.test'}


@pytest.fixture
def proposal(admin_user):
    value = classified(admin_user, library())
    write(admin_user, value, add(GENERAL, ADDRESS), add(READERS, ACCOUNT), add(INTERNAL, {'label': 'Nota interna'}))
    return value


def datum(proposal, *place):
    result = reading(proposal)
    return (node(result, *place)['test_data'] if place else result['general'])[0]['id']


def point(req_id, *ids):
    return {'req_id': req_id, 'mode': 'point', 'ids': list(ids)}


# El caso enseña el dato entero y de dónde viene, aunque no esté en ese grupo.
def test_case_shows_the_datum_with_its_origin(admin_user, proposal):
    account = datum(proposal, 'roles', 'lector')

    receipt = write(admin_user, proposal, point('REQ-003', account, datum(proposal)))

    used = case(reading(proposal, client_preview=True), 'REQ-003')['uses']
    assert receipt['pointed'] == 2
    assert [(entry['label'], entry['has_password'], entry['from']['subcategory'], entry['from'].get('name')) for entry in used] == [
        ('Dirección', False, None, None), ('Cuenta', True, 'lector', 'Lector')]
    assert outline.reveal({'id': account}, admin_user, proposal=proposal) == {'password': SECRET}
    assert RequirementDatum.objects.filter(label='Cuenta', case_version=None).count() == 1


# Señalar no cambia lo que el cliente aprobaría; un dato propio, sí.
def test_pointing_does_not_move_the_mark(admin_user, proposal):
    def mark():
        return RequirementCaseVersion.objects.get(case__proposal=proposal, case__code='REQ-003').edition

    before = mark()
    write(admin_user, proposal, point('REQ-003', datum(proposal)))
    pointed = mark()
    write(admin_user, proposal, add({'req_id': 'REQ-003'}, {'label': 'Sala'}))

    assert pointed == before
    assert mark() > before


# Un dato señalado no aparece como reemplazado por otro del mismo nombre.
def test_pointed_datum_is_never_overridden(admin_user, proposal):
    write(admin_user, proposal, add({'req_id': 'REQ-002'}, {'label': 'Cuenta', 'value': 'Leo Paz'}))
    before = case(reading(proposal), 'REQ-002')['overridden']

    write(admin_user, proposal, point('REQ-002', datum(proposal, 'roles', 'lector')))

    assert before == [datum(proposal, 'roles', 'lector')]
    assert case(reading(proposal), 'REQ-002')['overridden'] == []


# Un dato de una categoría interna no se señala, y si la categoría pasa a serlo deja de llegar al cliente.
def test_internal_data_never_reach_the_client(admin_user, proposal):
    with pytest.raises(ValidationError):
        write(admin_user, proposal, point('REQ-002', datum(proposal, 'equipo', 'soporte')))
    write(admin_user, proposal, point('REQ-002', datum(proposal, 'roles', 'lector')))

    send(admin_user, {'proposal': proposal}, 'upsert', entries=[{'key': 'roles', 'client_visible': False}])

    assert case(reading(proposal, client_preview=True), 'REQ-002')['uses'] == []
    assert 'ana@example.test' not in json.dumps(reading(proposal, client_preview=True)['requirements'][1])


# Quitar un dato que alguien señala dice antes en qué casos se usa.
def test_removing_a_pointed_datum_needs_confirmation(admin_user, proposal):
    account = datum(proposal, 'roles', 'lector')
    write(admin_user, proposal, point('REQ-002', account), point('REQ-003', account))
    change = {**READERS, 'mode': 'remove', 'ids': [account]}
    with pytest.raises(DeliveryConflict) as caught:
        write(admin_user, proposal, change)
    warned = caught.value.detail

    write(admin_user, proposal, change, confirm=True, preview_hash=warned['preview_hash'])

    assert warned['preview'] == {'removed': [{'id': account, 'label': 'Cuenta', 'used_by': ['REQ-002', 'REQ-003']}]}
    assert case(reading(proposal), 'REQ-002')['uses'] == []


# Si se quitan datos de dos niveles a la vez, la pregunta es una sola y los nombra todos.
def test_removing_from_two_levels_asks_once(admin_user, proposal):
    address, account = datum(proposal), datum(proposal, 'roles', 'lector')
    write(admin_user, proposal, point('REQ-002', address, account))
    changes = [{**GENERAL, 'mode': 'remove', 'ids': [address]}, {**READERS, 'mode': 'remove', 'ids': [account]}]
    with pytest.raises(DeliveryConflict) as caught:
        write(admin_user, proposal, *changes)
    assert [row['label'] for row in caught.value.detail['preview']['removed']] == ['Dirección', 'Cuenta']
    assert [entry['id'] for entry in case(reading(proposal), 'REQ-002')['uses']] == [address, account]

    write(admin_user, proposal, *changes, confirm=True, preview_hash=caught.value.detail['preview_hash'])

    assert case(reading(proposal), 'REQ-002')['uses'] == []


# Al fusionar dos grupos, quien señalaba un dato repetido sigue al que queda.
def test_merge_keeps_what_each_case_uses(admin_user, proposal):
    write(admin_user, proposal, add(LIBRARIANS, ACCOUNT, {'label': 'Sala', 'value': 'Norte'}))
    entries = node(reading(proposal), 'roles', 'bibliotecario')['test_data']
    write(admin_user, proposal, point('REQ-003', *(entry['id'] for entry in entries)))
    target, fields = {'proposal': proposal}, {'category': 'roles', 'from': 'bibliotecario', 'into': 'lector'}
    report = send(admin_user, target, 'merge', **fields)

    send(admin_user, target, 'merge', **fields, confirm=True, preview_hash=report['preview_hash'])

    reader = node(reading(proposal), 'roles', 'lector')['test_data']
    assert [entry['label'] for entry in reader] == ['Cuenta', 'Sala']
    assert [entry['id'] for entry in case(reading(proposal), 'REQ-003')['uses']] == [entry['id'] for entry in reader]


# Al vincular la propuesta el dato cambia de dueño y conserva su fila; si el proyecto ya tenía uno igual, se usa ese.
@pytest.mark.usefixtures('non_deferring_constraints')
def test_link_keeps_what_each_case_uses():
    c = build_delivery_context()
    c.admin.is_staff = True
    c.admin.save(update_fields=['is_staff'])
    value = classified(c.admin, library(status='accepted'))
    write(c.admin, value, add(GENERAL, ADDRESS), add(READERS, ACCOUNT))
    address, account = datum(value), datum(value, 'roles', 'lector')
    write(c.admin, value, point('REQ-002', address, account))
    roles(c.admin, {'project': c.project})
    twin = RequirementDatum.objects.create(catalog=c.project.requirementcatalog, **ADDRESS)

    link(value, c.project, {**preview(value, c.project), 'confirm': True}, c.admin)

    assert list(value.requirement_cases.get(code='REQ-002').pointed_data.order_by('pk').values_list('pk', flat=True)) == sorted(
        [twin.pk, int(account)])


# Reclasificar un caso no le quita lo que señala.
def test_reclassified_case_keeps_what_it_uses(admin_user, proposal):
    account = datum(proposal, 'roles', 'lector')
    write(admin_user, proposal, point('REQ-002', account))

    classify(admin_user, {'proposal': proposal}, 'REQ-002', labels(('roles', 'bibliotecario')))

    assert [entry['id'] for entry in case(reading(proposal), 'REQ-002')['uses']] == [account]
