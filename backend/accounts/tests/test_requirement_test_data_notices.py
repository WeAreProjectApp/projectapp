"""Notices tell the author what to tidy up. None of them stops a save."""
import pytest

from accounts.tests.delivery_helpers import build_delivery_context
from accounts.tests.requirement_category_helpers import classify, labels
from accounts.tests.requirement_test_data_helpers import (
    LIBRARY, READER as READER_TAG, SECRET, add, classified, library, phase, reading, share, write,
)
from content.models import BusinessProposal
from content.services.proposal_requirements_discovery import document, save

pytestmark = pytest.mark.django_db
GENERAL, READER = {'general': True}, {'category': 'roles', 'subcategory': 'lector'}
MAIL = {'label': 'Cuenta', 'value': 'Ana · `ana@example.test`'}


@pytest.fixture
def proposal(admin_user):
    return classified(admin_user, library())


def repeated(proposal):
    return [notice for notice in reading(proposal)['notices'] if notice['rule'] == 'test_data_repeated']


# El aviso dice qué dato, en qué casos y dónde ponerlo una sola vez.
def test_repeated_datum_names_its_shared_level(admin_user, proposal):
    write(admin_user, proposal, add({'req_id': 'REQ-002'}, MAIL))

    notice, = repeated(proposal)
    assert (notice['datum'], notice['requirement_ids']) == ('ana@example.test', ['REQ-001', 'REQ-002'])
    assert (notice['category'], notice['subcategory']) == ('roles', 'lector')
    assert 'Roles › Lector' in notice['message']


# Si los casos sólo comparten la categoría, el sitio es la categoría.
def test_repeated_datum_names_the_shared_category(admin_user, proposal):
    write(admin_user, proposal, add({'req_id': 'REQ-003'}, MAIL))

    notice, = repeated(proposal)
    assert notice['category'] == 'roles'
    assert 'subcategory' not in notice


# Un dato que está en todos los casos es general.
def test_datum_in_every_requirement_is_general(admin_user, proposal):
    write(admin_user, proposal, add({'req_id': 'REQ-002'}, MAIL), add({'req_id': 'REQ-003'}, MAIL))

    assert repeated(proposal)[0]['general'] is True


# Lo que ya está arriba no se vuelve a avisar.
@pytest.mark.parametrize('level', [GENERAL, {'category': 'roles'}, READER], ids=str)
def test_datum_already_above_is_silent(admin_user, proposal, level):
    write(admin_user, proposal, add({'req_id': 'REQ-002'}, MAIL), add(level, MAIL))

    assert repeated(proposal) == []


# Si el dato ya tiene sitio en otro lado, el aviso dice dónde en vez de proponer un segundo.
def test_repeated_datum_names_the_place_it_already_has(admin_user, proposal):
    classify(admin_user, {'proposal': proposal}, 'REQ-002', READER_TAG)
    write(admin_user, proposal, add({'req_id': 'REQ-002'}, MAIL), add({**READER, 'subcategory': 'bibliotecario'}, MAIL))

    notice, = repeated(proposal)
    assert (notice['requirement_ids'], notice['already_in']) == (['REQ-001', 'REQ-002'], 'Roles › Bibliotecario')
    assert 'ya está guardado en Roles › Bibliotecario' in notice['message']


# Dos enlaces que sólo cambian en una mayúscula son distintos.
def test_links_are_compared_as_written(admin_user, proposal):
    first, second = ({'label': 'Sala', 'value': f'https://biblioteca.example.test/{room}'} for room in ('Sala', 'sala'))
    write(admin_user, proposal, add({'req_id': 'REQ-002'}, first), add({'req_id': 'REQ-003'}, second))

    assert repeated(proposal) == []


def field_names(markdown):
    proposal = BusinessProposal.objects.create(title='Biblioteca del Río', client_name='Biblioteca ficticia')
    result = save(proposal, {'schema_version': 1, 'markdown': markdown}, creating_proposal=True)
    return [(notice['requirement_ids'], notice['message']) for notice in result['notices']]


# Al llegar un documento, una viñeta del primer nivel con nombre de campo termina la lista sin error: se dice cuál y en qué caso.
@pytest.mark.parametrize('name', [
    'Descripción', 'Resultado esperado', 'Módulo', 'Alcance', 'Prioridad', 'Verificación', 'Evento desencadenante',
])
def test_datum_called_like_a_field_is_noticed(name):
    (requirements, message), = field_names(LIBRARY.replace('- Usa siempre el buscador', f'- **{name}:** Un taller\n- Usa siempre el buscador'))

    assert requirements == ['REQ-001']
    assert f'«{name}»' in message
    assert 'Un taller' not in message


# Dentro de otro dato, o fuera de la lista, ese nombre no se señala.
@pytest.mark.parametrize('markdown', [
    LIBRARY, LIBRARY.replace('  - **Título:**', '  - **Descripción:**'),
    LIBRARY.replace('**Resultado esperado:** Aparece', '- **Resultado esperado:** Aparece'),
], ids=['none', 'nested', 'after-another-field'])
def test_field_name_out_of_the_list_is_silent(markdown):
    assert field_names(markdown) == []


def returned(proposal, actor):
    """Send the library again as it was written, with its data inside, and tell which cases it gave data to."""
    result = save(proposal, {**document(proposal), 'markdown': LIBRARY}, actor=actor)
    return [notice['requirement_ids'] for notice in result['notices'] if notice['rule'] == 'test_data_from_document']


# Un documento viejo puede devolver los datos que el equipo había quitado. Se guardan, y se dice en qué casos.
def test_data_that_an_old_document_brings_back_are_noticed(admin_user, proposal):
    write(admin_user, proposal, {'req_id': 'REQ-001', 'mode': 'replace', 'entries': []})

    assert returned(proposal, admin_user) == [['REQ-001']]


# Si trae los mismos que ya están, no hay nada que avisar.
def test_data_that_were_already_there_are_silent(admin_user, proposal):
    assert returned(proposal, admin_user) == []


# Un dato en un solo caso no se avisa.
def test_unique_datum_is_silent(proposal):
    assert reading(proposal)['notices'] == []


# Una contraseña a la vista se avisa, se guarda igual y no se repite.
@pytest.mark.parametrize('entry', [
    {'label': 'Contraseña', 'value': SECRET}, {'label': 'password', 'value': f'`{SECRET}`'},
    {'label': 'Datos para escribir', 'value': f'- **Clave:** {SECRET}'},
], ids=['spanish', 'code', 'nested'])
def test_password_in_sight_is_noticed(admin_user, proposal, entry):
    result = write(admin_user, proposal, add({'req_id': 'REQ-003'}, entry))

    assert [(n['rule'], n['requirement_ids']) for n in result['notices']] == [('test_data_password', ['REQ-003'])]
    assert SECRET not in str(result['notices'])


# Un dato legítimo que nombra una contraseña no se señala.
@pytest.mark.parametrize('entry', [
    {'label': 'Recuperar la contraseña', 'value': 'ana1'}, {'label': 'Contraseña que se rechaza', 'value': '12345678'},
    {'label': 'Contraseña', 'value': 'La envía el equipo'},
], ids=['recovery', 'rejected', 'sentence'])
def test_ordinary_datum_is_not_a_password(admin_user, proposal, entry):
    assert write(admin_user, proposal, add({'req_id': 'REQ-003'}, entry))['notices'] == []


# Sin una categoría común el aviso no inventa el sitio.
def test_unrelated_requirements_get_a_neutral_place(admin_user, proposal):
    target = {'proposal': proposal}
    classify(admin_user, target, 'REQ-001', READER_TAG)
    classify(admin_user, target, 'REQ-003', labels(('equipo', 'soporte')))
    write(admin_user, proposal, add({'req_id': 'REQ-003'}, MAIL))

    notice, = repeated(proposal)
    assert not {'general', 'category'} & notice.keys()


# Los avisos son del equipo: el cliente no los recibe.
def test_client_reading_has_no_notices():
    c = build_delivery_context()
    proposal = library()
    phase(c.project, proposal, c.admin)
    write(c.admin, proposal, add({'req_id': 'REQ-002'}, MAIL))
    share(c.admin, proposal)

    assert 'notices' not in reading(proposal, client_preview=True)
