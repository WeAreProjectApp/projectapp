"""Writing test data: every level, one entry point, no secret left behind."""
import pytest
from rest_framework.exceptions import ValidationError

from accounts.models import RequirementCategoryRequest, RequirementTestData
from accounts.services import requirement_test_data as test_data
from accounts.services.delivery_access import DeliveryConflict
from accounts.tests.requirement_category_helpers import current, send
from accounts.tests.requirement_test_data_helpers import (
    LIBRARY, SECRET, add, case, classified, library, node, places_with, reading, write,
)
from content.models import ProposalChangeLog, ProposalDocument
from content.services import proposal_requirements_discovery as service

pytestmark = pytest.mark.django_db
GENERAL, ROLES, READER = {'general': True}, {'category': 'roles'}, {'category': 'roles', 'subcategory': 'lector'}
FIRST, LAST = {'req_id': 'REQ-001'}, {'req_id': 'REQ-003'}
ACCOUNT = {'label': 'Cuenta', 'value': '`ana@example.test`', 'password': SECRET}


@pytest.fixture
def proposal(admin_user):
    return classified(admin_user, library())


def labels_of(entries):
    return [(entry['group'], entry['label'], entry['value']) for entry in entries]


# Una sola llamada escribe los cuatro niveles y cada dato queda en el suyo.
def test_one_call_writes_every_level(admin_user, proposal):
    receipt = write(admin_user, proposal,
                    add(GENERAL, {'label': 'Dirección', 'value': 'https://biblioteca.example.test'}),
                    add(ROLES, {'label': 'Ingreso', 'value': 'Con correo'}),
                    add(READER, ACCOUNT), add(LAST, {'label': 'Libro', 'value': 'El jardín de al lado'}))

    result = reading(proposal)
    assert (receipt['added'], receipt['updated'], receipt['removed']) == (4, 0, 0)
    assert labels_of(result['general']) == [(1, 'Dirección', 'https://biblioteca.example.test')]
    assert labels_of(node(result, 'roles')['test_data']) == [(1, 'Ingreso', 'Con correo')]
    assert node(result, 'roles', 'lector')['test_data'][0]['has_password'] is True
    assert labels_of(case(result, 'REQ-003')['test_data']) == [(1, 'Libro', 'El jardín de al lado')]


# Cambiar el valor conserva la contraseña y una vacía la quita.
def test_update_keeps_what_it_does_not_mention(admin_user, proposal):
    write(admin_user, proposal, add(READER, ACCOUNT))
    pk = node(reading(proposal), 'roles', 'lector')['test_data'][0]['id']

    write(admin_user, proposal, {**READER, 'mode': 'update', 'entries': [{'id': pk, 'value': 'Otra cuenta'}]})
    kept = node(reading(proposal), 'roles', 'lector')['test_data'][0]
    write(admin_user, proposal, {**READER, 'mode': 'update', 'entries': [{'id': pk, 'password': ''}]})

    assert (kept['label'], kept['value'], kept['has_password']) == ('Cuenta', 'Otra cuenta', True)
    assert node(reading(proposal), 'roles', 'lector')['test_data'][0]['has_password'] is False


# Una cuenta puede guardar sólo su contraseña.
def test_datum_accepts_password_without_value(admin_user, proposal):
    write(admin_user, proposal, add(READER, {'label': 'Contraseña', 'password': SECRET}))

    assert labels_of(node(reading(proposal), 'roles', 'lector')['test_data']) == [(1, 'Contraseña', '')]


# Al quitar el último dato no queda una fila vacía.
def test_removing_the_last_datum_deletes_the_level(admin_user, proposal):
    write(admin_user, proposal, add(GENERAL, ACCOUNT))
    pk = reading(proposal)['general'][0]['id']

    write(admin_user, proposal, {**GENERAL, 'mode': 'remove', 'ids': [pk]})

    assert not RequirementTestData.objects.exists()


# Reemplazar ordena, renumera los grupos y conserva los identificadores conocidos.
def test_replace_sets_order_with_groups(admin_user, proposal):
    write(admin_user, proposal, add(READER, ACCOUNT))
    pk = node(reading(proposal), 'roles', 'lector')['test_data'][0]['id']

    write(admin_user, proposal, {**READER, 'mode': 'replace', 'entries': [
        {'label': 'Dónde', 'value': '- Catálogo\n- Préstamos', 'group': 7}, {'id': pk, 'group': 3},
        {'label': 'Sala', 'value': 'Infantil', 'group': 7}]})

    entries = node(reading(proposal), 'roles', 'lector')['test_data']
    assert labels_of(entries) == [(1, 'Dónde', '- Catálogo\n- Préstamos'), (1, 'Sala', 'Infantil'),
                                  (2, 'Cuenta', '`ana@example.test`')]
    assert entries[2]['id'] == pk
    assert entries[2]['has_password'] is True


# Los datos guardados mandan sobre los del texto, que siguen a la vista y se pueden recuperar.
def test_saved_data_prevail_over_the_text(admin_user, proposal):
    before = case(reading(proposal), 'REQ-001')
    write(admin_user, proposal, {**FIRST, 'mode': 'update', 'entries': [{'id': 't1', 'value': 'Nora Gil'}]})
    saved = case(reading(proposal), 'REQ-001')
    write(admin_user, proposal, {**FIRST, 'mode': 'reset'})

    assert (before['test_data_source'], saved['test_data_source']) == ('text', 'saved')
    assert [entry['value'] for entry in saved['test_data']][:2] == ['Nora Gil', 'Catálogo › Buscar']
    assert saved['test_data_in_text'] == before['test_data']
    assert case(reading(proposal), 'REQ-001') == before


# Dejar un caso sin datos oculta también el bloque de su texto.
def test_empty_case_hides_its_text_block(admin_user, proposal):
    write(admin_user, proposal, {**FIRST, 'mode': 'replace', 'entries': []})

    row = case(reading(proposal), 'REQ-001')
    assert (row['test_data'], row['test_data_source']) == ([], 'saved')
    assert len(row['test_data_in_text']) == 6


# Un cambio inválido no deja nada a medias.
@pytest.mark.parametrize('change', [
    {'mode': 'add', 'entries': [ACCOUNT]}, {**GENERAL, **ROLES, 'mode': 'add', 'entries': [ACCOUNT]},
    {'general': False, 'mode': 'add', 'entries': [ACCOUNT]}, {'subcategory': 'lector', 'mode': 'add', 'entries': [ACCOUNT]},
    {'req_id': 'REQ-999', 'mode': 'add', 'entries': [ACCOUNT]}, {'req_id': ['REQ-001'], 'mode': 'add', 'entries': [ACCOUNT]},
    {'category': 'roles', 'subcategory': 'rector', 'mode': 'add', 'entries': [ACCOUNT]}, {**ROLES, 'mode': 'reset'},
    {**GENERAL, 'mode': 'clear', 'entries': [ACCOUNT]}, {**GENERAL, 'mode': 'add', 'entries': []},
    {**GENERAL, 'mode': 'remove', 'ids': ['t9']}, {**GENERAL, 'mode': 'remove', 'ids': 5}, 'general',
], ids=str)
def test_invalid_target_changes_nothing(admin_user, proposal, change):
    with pytest.raises(ValidationError):
        write(admin_user, proposal, add(GENERAL, ACCOUNT), change)
    assert not RequirementTestData.objects.exists()


@pytest.mark.parametrize('entry', [
    {}, {'label': ' ', 'value': ' '}, {'label': 'A' * 121}, {'value': 'A' * 2001}, {'label': 'Clave', 'password': 'A' * 301},
    {'label': 5}, {'label': 'Sala', 'group': 0}, {'label': 'Sala', 'group': True}, {'value': 'nulo\x00'},
    {'value': 'roto\ud800'}, {'label': 'Sala', 'unexpected': 1}, {'label': 'Sala', 'id': 'ajeno'}, 'Sala',
], ids=lambda entry: ascii(entry)[:40])
def test_invalid_entry_changes_nothing(admin_user, proposal, entry):
    with pytest.raises(ValidationError):
        write(admin_user, proposal, add(GENERAL, ACCOUNT, entry))
    assert not RequirementTestData.objects.exists()


# El error nombra el campo, nunca lo que se escribió.
def test_error_does_not_repeat_the_value(admin_user, proposal):
    with pytest.raises(ValidationError) as caught:
        write(admin_user, proposal, add(GENERAL, {'label': 'Clave', 'password': SECRET * 30}))
    assert SECRET not in str(caught.value.detail)


# El tope frena lo nuevo, no lo que ya se había reunido al fusionar.
def test_limit_applies_only_to_growth(admin_user, proposal):
    many = [{'label': f'Libro {n}'} for n in range(41)]
    with pytest.raises(ValidationError, match='40'):
        write(admin_user, proposal, add(GENERAL, *many))
    write(admin_user, proposal, add(GENERAL, *many[:40]))
    row = RequirementTestData.objects.get()
    row.entries = [*row.entries, {**row.entries[0], 'id': 'extra'}]
    row.save()

    write(admin_user, proposal, {**GENERAL, 'mode': 'update', 'entries': [{'id': 'extra', 'value': 'Corregido'}]})

    assert len(reading(proposal)['general']) == 41


# La segunda persona recibe un aviso y lo ya guardado no cambia.
def test_second_writer_is_warned(admin_user, proposal):
    seen = reading(proposal)['test_data_etag']
    write(admin_user, proposal, add(GENERAL, ACCOUNT))
    before = reading(proposal)

    with pytest.raises(DeliveryConflict) as caught:
        write(admin_user, proposal, add(LAST, ACCOUNT), if_match=seen)

    assert caught.value.detail['code'] == 'stale_test_data'
    assert reading(proposal) == before


# Editar el bloque del texto también mueve la huella de los datos.
def test_text_block_moves_the_fingerprint(admin_user, proposal):
    seen = reading(proposal)['test_data_etag']
    document = service.document(proposal)

    service.save(proposal, {**document, 'markdown': LIBRARY.replace('Ana Ruiz', 'Nora Gil')}, actor=admin_user)

    assert reading(proposal)['test_data_etag'] != seen


# Repetir la misma petición no duplica y responde con el estado de ahora.
def test_replay_does_not_repeat_the_write(admin_user, proposal):
    request = {'request_id': 'intento-1', 'if_match': test_data.current_etag(proposal)}
    first = write(admin_user, proposal, add(GENERAL, ACCOUNT), **request)
    write(admin_user, proposal, add(GENERAL, {'label': 'Sala'}))

    again = write(admin_user, proposal, add(GENERAL, ACCOUNT), **request)

    assert (first['added'], again['added'], len(reading(proposal)['general'])) == (1, 1, 2)
    assert again['test_data_etag'] == reading(proposal)['test_data_etag']


def test_request_id_belongs_to_one_change(admin_user, proposal):
    write(admin_user, proposal, add(GENERAL, ACCOUNT), request_id='intento-1')

    with pytest.raises(DeliveryConflict):
        write(admin_user, proposal, add(GENERAL, {'label': 'Sala'}), request_id='intento-1')


# Ni el valor ni la contraseña quedan en recibos, historial o actividad.
def test_password_leaves_no_trace(admin_user, proposal):
    write(admin_user, proposal, add(READER, {**ACCOUNT, 'value': 'correo-unico'}), add(LAST, ACCOUNT))
    stored, values = places_with(SECRET), places_with('correo-unico')
    pk = node(reading(proposal), 'roles', 'lector')['test_data'][0]['id']
    write(admin_user, proposal, {**READER, 'mode': 'remove', 'ids': [pk]})

    assert stored == []
    assert values == ['accounts.RequirementTestData']
    assert places_with('correo-unico') == []
    assert set(RequirementCategoryRequest.objects.latest('pk').result) == {'added', 'updated', 'removed'}


# Sin la llave de cifrado hay un error claro y no se guarda nada a la vista.
def test_missing_key_stores_nothing(admin_user, proposal, monkeypatch, tmp_path):
    from accounts.services import credential_cipher
    monkeypatch.setenv('PROJECT_ACCESS_CIPHER_KEY', '')
    monkeypatch.setenv('PROJECT_ACCESS_CIPHER_KEY_FILE', str(tmp_path / 'missing.key'))
    credential_cipher._get_cipher.cache_clear()

    with pytest.raises(test_data.CipherUnavailable):
        write(admin_user, proposal, add(GENERAL, ACCOUNT))

    assert not RequirementTestData.objects.exists()


# Un documento bloqueado admite datos en todos los niveles y conserva sus bytes.
def test_locked_document_accepts_test_data(admin_user, proposal):
    ProposalDocument.objects.create(proposal=proposal, document_type='legal_annex', title='Anexo de prueba')
    before = service.document(proposal)

    write(admin_user, proposal, add(GENERAL, ACCOUNT), add(ROLES, ACCOUNT), add(READER, ACCOUNT), add(FIRST, ACCOUNT))

    proposal.refresh_from_db()
    assert service.payload(proposal)['text_locked'] is True
    assert service.document(proposal) == before
    assert len(case(reading(proposal), 'REQ-001')['test_data']) == 7


# El historial dice quién, dónde y cuántos.
def test_history_records_names_with_counts(admin_user, proposal):
    write(admin_user, proposal, add(READER, ACCOUNT), add(LAST, ACCOUNT))

    event = current({'proposal': proposal}).events.latest('pk')
    entry = ProposalChangeLog.objects.latest('pk')
    assert (event.author, event.action) == (admin_user, 'test_data')
    assert event.detail == {**READER, 'added': 1, 'updated': 0, 'removed': 0}
    assert entry.description == f'{admin_user.get_username()} cambió los datos de prueba de REQ-003.'


# Lo general se puede guardar antes de tener categorías, sin estorbar a la plantilla.
def test_general_data_precede_the_first_category(admin_user):
    proposal = library()
    write(admin_user, proposal, add(GENERAL, ACCOUNT))

    send(admin_user, {'proposal': proposal}, 'seed', template='default', confirm=True)

    assert current({'proposal': proposal}).categories.count() == 6
    assert len(reading(proposal)['general']) == 1


# Un caso retirado se lleva sus datos, y sólo después de que quien edita los haya visto.
def test_withdrawn_requirement_takes_its_data(admin_user, proposal):
    write(admin_user, proposal, add(LAST, ACCOUNT))
    shorter = LIBRARY.split('### REQ-003')[0]
    value = {**service.document(proposal), 'markdown': shorter, 'categories_etag': reading(proposal)['categories_etag']}
    with pytest.raises(DeliveryConflict, match='REQ-003'):
        service.save(proposal, value, actor=admin_user)

    service.save(proposal, {**value, 'test_data_etag': reading(proposal)['test_data_etag']}, actor=admin_user)
    service.save(proposal, {**service.document(proposal), 'markdown': LIBRARY}, actor=admin_user)

    assert case(reading(proposal), 'REQ-003')['test_data'] == []


# Reemplazar el texto sin nombrar los datos no los borra.
def test_new_text_keeps_saved_data(admin_user, proposal):
    write(admin_user, proposal, add(LAST, ACCOUNT))

    service.save(proposal, {**service.document(proposal), 'markdown': LIBRARY.replace('El lector busca', 'Se busca')},
                 actor=admin_user)

    assert len(case(reading(proposal), 'REQ-003')['test_data']) == 1
