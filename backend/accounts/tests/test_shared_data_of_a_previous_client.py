"""A project goes to another client while its proposal stays with the one who leaves. Nobody inherits his test data."""
import json
from uuid import uuid4

import pytest
from django.urls import reverse
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient

from accounts.admin import ProjectAdmin
from accounts.models import (
    Project, ProjectContract, RequirementAssignment, RequirementCatalog, RequirementCategory, RequirementCategoryEvent, RequirementDatum,
)
from accounts.services import requirement_categories as cat
from accounts.services import requirement_outline as outline
from accounts.services import requirement_test_data as test_data
from accounts.services.delivery_access import DeliveryConflict
from accounts.tests.billing.test_admin_transfer_composition import admin_request
from accounts.tests.delivery_helpers import RECORDED_AT, build_delivery_context
from accounts.tests.requirement_category_helpers import classify, labels, send as edit_catalog
from accounts.tests.requirement_test_data_helpers import SECRET, add, case, classified, confirmed, deliver, library, node, phase, write
from accounts.tests.test_project_handover_privacy import other_client, read, send
from accounts.tests.test_requirement_test_data_transfer import reassign
from content.admin import admin_site
from content.models import Document
from content.tests.views.test_pa401_requirements_mcp import Connector
from content.utils import today_bogota

pytestmark = pytest.mark.django_db
GENERAL, READER = {'general': True}, {'category': 'roles', 'subcategory': 'lector'}
LEFT = {'category': f'{cat.APART}1'}  # Where the first client who leaves stays.
HIS = 'sede-antigua'  # In every datum of the client who leaves.
ADDRESS = {'label': 'Dirección', 'value': f'https://{HIS}.example.test'}
ACCOUNT = {'label': 'Cuenta', 'value': f'ana@{HIS}.example.test', 'password': SECRET}
MINE = {'label': 'Dirección', 'value': 'https://sede-nueva.example.test'}
LATE = {'label': 'Clave de paso', 'value': 'escrito-tarde'}


@pytest.fixture
def c(settings):
    """Its client has not received anything yet, so the project can still go to another one."""
    settings.PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']  # Nobody signs in here, and the others are slow on purpose.
    context = build_delivery_context()
    context.admin.is_staff = context.admin.is_superuser = True
    context.admin.save(update_fields=['is_staff', 'is_superuser'])
    context.first, context.second = context.client, other_client('segunda')
    context.project = Project.objects.create(name='Biblioteca del Parque', client=context.first)
    context.url = f'/api/accounts/projects/{context.project.pk}/delivery/'
    context.old = library(status='accepted')
    phase(context.project, context.old, context.admin)
    classified(context.admin, context.old)
    write(context.admin, context.old,
          add(GENERAL, ADDRESS),
          add({'category': 'roles'}, {'label': 'Horario', 'value': f'El de la {HIS}'}),
          add(READER, ACCOUNT, {'label': 'Dónde', 'value': f'Mostrador de la {HIS}', 'group': 1}),
          add({'category': 'equipo'}, {'label': 'Servidor', 'value': f'interno.{HIS}.example.test'}))
    context.account = datum(ACCOUNT)
    write(context.admin, context.old, {'req_id': 'REQ-003', 'mode': 'point', 'ids': [context.account]})
    return context


def impact(c, receiver):
    response = read(c.admin, f'/api/projects/{c.project.pk}/change-client/preview/?client_profile_id={receiver.profile.pk}')
    assert response.status_code == 200, response.json()
    return response.json()


def impact_for_the_assistant(c, receiver):
    return Connector(APIClient(), 'projects', c.admin).call(
        'preview_project_client_change', project_id=c.project.pk, client_profile_id=receiver.profile.pk)


def confirm(c, receiver, mode, impact_hash):
    return send(c.admin, f'/api/projects/{c.project.pk}/change-client/', {
        'client_profile_id': receiver.profile.pk, 'mode': mode, 'expected_impact_hash': impact_hash})


def pass_on(c, receiver, mode='detach'):
    """Change the client the way the panel does: read the impact, and confirm it with its fingerprint."""
    response = confirm(c, receiver, mode, impact(c, receiver)['impact_hash'])
    assert response.status_code == 200, response.json()
    c.project.refresh_from_db()
    return response.json()


def above(c):
    """What the project keeps at the levels that its client reads."""
    return sorted(test_data.shared(c.project).values_list('value', flat=True))


def datum(entry):
    return str(RequirementDatum.objects.get(value=entry['value']).pk)


def password(c, proposal, pk):
    return send(c.admin, reverse('proposal-requirements-test-data-password', args=[proposal.pk]), {'id': pk})


def his_own(c):
    """The client of now gets a proposal of his own in the project."""
    proposal = library(status='accepted')
    phase(c.project, proposal, c.admin, order=c.project.phases.count() + 1)
    classify(c.admin, {'proposal': proposal}, 'REQ-001', labels(('roles', 'lector')))
    return proposal


def delivered(c, proposal):
    client = c.project.client
    document = Document.objects.create(
        title='Contrato', project=c.project, client_user=client, requires_signature=True, signed_by=client, signed_at=RECORDED_AT,
        signature_name='Firma', is_client_visible=True, content_markdown='# Contrato')
    ProjectContract.objects.create(project=c.project, key='contrato', title='Contrato', document=document, client_visible=True)
    deliver(proposal)


def apart(c):
    """What each category that nobody else reads keeps, by its key."""
    return {home.key: sorted(RequirementDatum.objects.filter(subcategory__category=home).values_list('value', flat=True))
            for home in RequirementCategory.objects.filter(catalog__project=c.project, key__startswith=cat.APART)}


# ── Lo que lee cada uno ──

# El cliente nuevo no lee ni abre nada de lo que el anterior tenía arriba.
def test_the_new_client_reads_none_of_it(c):
    his = [str(row.pk) for row in RequirementDatum.objects.filter(case_version=None)]
    pass_on(c, c.second)
    delivered(c, his_own(c))

    reading = read(c.second, f'{c.url}discovery/')
    opened = {send(c.second, f'{c.url}discovery/password/', {'id': pk}).status_code for pk in his}

    assert (reading.status_code, reading.json()['count'], len(his)) == (200, 3, 5)
    assert HIS not in reading.content.decode()
    assert opened == {404}


# Los suyos sí los lee, en su nivel.
def test_the_new_client_reads_his_own(c):
    pass_on(c, c.second)
    proposal = his_own(c)
    delivered(c, proposal)

    write(c.admin, proposal, add(GENERAL, MINE))

    assert [entry['value'] for entry in read(c.second, f'{c.url}discovery/').json()['general']] == [MINE['value']]


# El equipo no pierde ninguno: están aparte, nivel por nivel, con sus grupos y su contraseña.
def test_the_team_keeps_every_one(c):
    pass_on(c, c.second)

    result = outline.for_proposal(c.old)
    home = node(result, f'{cat.APART}1')
    assert (home['client_visible'], result['general']) == (False, [])
    assert [(sub['name'], [(entry['group'], entry['label']) for entry in sub['test_data']])
            for sub in home['subcategories'] if sub['key']] == [
        ('Datos generales', [(1, 'Dirección')]), ('Roles', [(1, 'Horario')]),
        ('Roles: Lector', [(1, 'Cuenta'), (1, 'Dónde')]), ('Equipo', [(1, 'Servidor')])]
    assert password(c, c.old, c.account).json() == {'password': SECRET}


# Cada categoría dice de quién era, hasta cuándo y cuál es. Quien se va dos veces el mismo día deja dos que se distinguen.
def test_each_one_says_whose_it_was(c):
    for receiver, entry in ((c.second, MINE), (c.first, LATE), (c.second, None)):
        pass_on(c, receiver)
        if entry:
            write(c.admin, his_own(c), add(GENERAL, entry))

    first, second, day = 'Cliente', 'segunda@example.test', f'{today_bogota():%d/%m/%Y}'
    assert list(RequirementCategory.objects.filter(catalog__project=c.project, key__startswith=cat.APART).order_by('key').values_list('name', flat=True)) == [
        f'Cliente anterior 1: {first}, hasta el {day}', f'Cliente anterior 2: {second}, hasta el {day}',
        f'Cliente anterior 3: {first}, hasta el {day}']


# El nombre es sólo para el equipo: el cliente nuevo no se entera de quién estuvo antes.
def test_the_new_client_does_not_learn_who_was_before(c):
    c.first.first_name = 'Nora Díaz'
    c.first.save(update_fields=['first_name'])
    pass_on(c, c.second)
    delivered(c, his_own(c))

    team, client = (read(person, f'{c.url}discovery/').content.decode() for person in (c.admin, c.second))

    assert 'Nora Díaz' in team
    assert 'Nora Díaz' not in client


# Un signo que separa categorías en un documento dejaría el catálogo sin poder guardarse. Del nombre del cliente no pasa.
def test_the_name_of_the_client_never_blocks_the_catalog(c):
    c.first.first_name = 'Libros | Norte; Sede <A>'
    c.first.save(update_fields=['first_name'])
    pass_on(c, c.second)

    edit_catalog(c.admin, {'proposal': his_own(c)}, 'upsert', entries=[{'key': f'{cat.APART}1', 'order': 7}])

    assert RequirementCategory.objects.get(key=f'{cat.APART}1').name.startswith('Cliente anterior 1: Libros Norte Sede A, hasta el ')


# El caso que señalaba un dato lo sigue señalando.
def test_a_case_keeps_pointing_to_its_datum(c):
    pass_on(c, c.second)

    uses = case(outline.for_proposal(c.old), 'REQ-003')['uses']
    assert [(use['id'], use['value'], use['from']['name']) for use in uses] == [(c.account, ACCOUNT['value'], 'Roles: Lector')]


# Uno del cliente nuevo no puede señalarlo.
def test_a_case_of_the_new_client_cannot_point_to_it(c):
    pass_on(c, c.second)

    with pytest.raises(ValidationError) as refused:
        write(c.admin, his_own(c), {'req_id': 'REQ-001', 'mode': 'point', 'ids': [c.account]})
    assert refused.value.detail['code'] == 'test_data_unknown'


# Quien elige los datos de un caso manda la lista entera, también el que ya tenía y quedó aparte. Guarda, y no le quita ninguno.
def test_a_case_with_one_apart_can_still_choose(c):
    pass_on(c, c.second)
    pass_on(c, c.first)
    write(c.admin, c.old, add(GENERAL, MINE))
    mine = datum(MINE)

    write(c.admin, c.old, {'req_id': 'REQ-003', 'mode': 'point', 'ids': [c.account, mine]})

    assert {use['id'] for use in case(outline.for_proposal(c.old), 'REQ-003')['uses']} == {c.account, mine}


# Pero no suma otro que quedó aparte: el suyo no abre la puerta a los demás.
def test_a_case_with_one_apart_cannot_add_another(c):
    pass_on(c, c.second)
    pass_on(c, c.first)

    with pytest.raises(ValidationError) as refused:
        write(c.admin, c.old, {'req_id': 'REQ-003', 'mode': 'point', 'ids': [c.account, datum(ADDRESS)]})
    assert refused.value.detail['code'] == 'test_data_unknown'


# Ni se lo pasa a un caso que no lo tenía.
def test_a_case_does_not_lend_it_to_another(c):
    pass_on(c, c.second)
    pass_on(c, c.first)

    with pytest.raises(ValidationError) as refused:
        write(c.admin, c.old, {'req_id': 'REQ-002', 'mode': 'point', 'ids': [c.account]})
    assert refused.value.detail['code'] == 'test_data_unknown'


# Una copia a otro proyecto del cliente nuevo lleva lo suyo y nada del anterior.
def test_a_copy_to_another_project_takes_none(c):
    pass_on(c, c.second)
    proposal = his_own(c)
    write(c.admin, proposal, add(GENERAL, MINE))
    other = Project.objects.create(name='Otra biblioteca', client=c.second)

    reassign(c, proposal, other)

    assert list(RequirementDatum.objects.filter(catalog__project=other).values_list('value', flat=True)) == [MINE['value']]
    assert not RequirementDatum.objects.filter(category__catalog__project=other).exists()
    assert not RequirementDatum.objects.filter(subcategory__category__catalog__project=other).exists()


# ── En qué orden lo lee el equipo ──

# Sin clasificar, el levantamiento del cliente nuevo empieza por sus casos y no por lo que dejó el anterior.
def test_an_unclassified_discovery_starts_with_its_cases(c):
    pass_on(c, c.second)
    proposal = library(status='accepted')
    phase(c.project, proposal, c.admin, order=2)

    listed, home = outline.for_proposal(proposal)['dimensions']

    assert (listed['key'], [sub['requirements'] for sub in listed['subcategories']]) == (
        None, [[f'{proposal.pk}-{code}' for code in ('REQ-001', 'REQ-002', 'REQ-003')]])
    assert home['key'] == f'{cat.APART}1'


# Y clasificado, lo del anterior va al final, aunque una categoría llegue después con otro orden.
def test_what_is_apart_goes_last(c):
    pass_on(c, c.second)
    proposal = his_own(c)
    edit_catalog(c.admin, {'proposal': proposal}, 'upsert', entries=[
        {'key': 'zonas', 'name': 'Zonas', 'order': 50}, {'key': 'norte', 'category': 'zonas', 'name': 'Norte'}])
    write(c.admin, proposal, add({'category': 'zonas'}, MINE))

    assert [axis['key'] for axis in outline.for_proposal(proposal)['dimensions']] == ['roles', 'zonas', f'{cat.APART}1']


# El equipo sabe qué está archivado, porque ahí no se clasifica nada nuevo. Al cliente no se le dice.
def test_only_the_team_is_told_what_is_archived(c):
    edit_catalog(c.admin, {'proposal': c.old}, 'upsert', entries=[{'key': 'visitante', 'category': 'roles', 'name': 'Visitante', 'archived': True}])
    write(c.admin, c.old, add({'category': 'roles', 'subcategory': 'visitante'}, LATE))

    team, client = (node(outline.for_proposal(c.old, client_preview=preview), 'roles') for preview in (False, True))

    assert (team['archived'], {sub['key']: sub['archived'] for sub in team['subcategories']}) == (
        False, {'lector': False, 'bibliotecario': False, 'visitante': True})
    assert not [row for row in (client, *client['subcategories']) if 'archived' in row]


# ── Lo que se dice antes de cambiar ──

# Dice cuántos hay, cuántos llevan contraseña y qué les pasa con cada respuesta. No dice ninguno.
@pytest.mark.parametrize('door', [impact, impact_for_the_assistant])
def test_the_impact_counts_them(c, door):
    told = door(c, c.second)

    assert told['test_data'] == {'count': 5, 'passwords': 1}
    assert {mode: plan['test_data_apart'] for mode, plan in told['planned'].items()} == {'move': 0, 'detach': 5}
    assert ['datos de prueba' in answer['effect'] for answer in told['mode_question']['answers']] == [True, True]
    assert ['no regresan solos' in answer['effect'] for answer in told['mode_question']['answers']] == [False, True]
    assert HIS not in json.dumps(told)


# Si alguien añade uno después de revisar, hay que revisar otra vez.
def test_one_added_after_the_review_asks_again(c):
    reviewed = impact(c, c.second)['impact_hash']
    write(c.admin, c.old, add(GENERAL, LATE))

    response = confirm(c, c.second, 'detach', reviewed)

    assert (response.status_code, response.json()['code']) == (409, 'records_changed')
    assert Project.objects.get(pk=c.project.pk).client == c.first


# La historia del catálogo guarda cuántos y dónde, sin decir ninguno.
def test_the_history_counts_them(c):
    assert pass_on(c, c.second)['test_data_apart'] == 5

    event = RequirementCategoryEvent.objects.filter(catalog__project=c.project).latest('pk')
    assert (event.author, event.action) == (c.admin, 'test_data')
    assert event.detail == {'category': f'{cat.APART}1', 'added': 5, 'updated': 0, 'removed': 0}


# Un proyecto sin datos de arriba no gana una categoría vacía.
def test_a_project_without_any_gets_no_category(c):
    RequirementDatum.objects.filter(case_version=None).delete()

    pass_on(c, c.second)

    assert apart(c) == {}


# El admin de Django no pregunta qué hacer con ellos: basta uno para que lo deje al panel.
def test_the_django_admin_leaves_it_to_the_panel(c):
    project = Project.objects.create(name='Sólo quedan sus datos', client=c.first)
    RequirementDatum.objects.create(catalog=RequirementCatalog.objects.create(project=project), **ADDRESS)

    response = ProjectAdmin(Project, admin_site).changeform_view(admin_request(c.admin, project, c.second), str(project.pk))

    assert 'Cambia el cliente desde el panel' in response.rendered_content
    assert Project.objects.get(pk=project.pk).client == c.first


# ── Si sólo se corrige un cliente mal puesto ──

# La propuesta y sus datos son del nuevo, y quedan en su nivel.
def test_a_corrected_client_keeps_them_in_their_levels(c):
    before = list(test_data.shared(c.project).order_by('pk').values())

    pass_on(c, c.second, mode='move')

    assert list(test_data.shared(c.project).order_by('pk').values()) == before
    assert apart(c) == {}


# Si el proyecto ya guardaba la propuesta de un tercero, lo de él sigue aparte y ella sigue sin escribir arriba.
def test_correcting_after_a_handover_leaves_the_first_one_apart(c):
    pass_on(c, c.second)
    write(c.admin, his_own(c), add(GENERAL, MINE))
    kept = apart(c)

    pass_on(c, other_client('tercera'), mode='move')

    with pytest.raises(ValidationError) as refused:
        write(c.admin, c.old, add(GENERAL, LATE))
    assert refused.value.detail['code'] == 'proposal_of_another_client'
    assert (apart(c), above(c)) == (kept, [MINE['value']])


# ── Lo que ya no se puede hacer ──

def through_the_panel(c, change):
    response = send(c.admin, reverse('proposal-requirements-test-data', args=[c.old.pk]), {
        'if_match': test_data.current_etag(c.old), 'request_id': uuid4().hex, 'changes': [change]})
    return response.status_code == 200, response.json()


def through_the_connector(c, change):
    connector = Connector(c.api, 'commercial', c.admin)
    result = connector.rpc('tools/call', {'name': 'set_requirement_discovery_test_data', 'arguments': {
        'proposal_id': c.old.pk, 'if_match': test_data.current_etag(c.old), 'request_id': uuid4().hex, 'changes': [change]}})
    answer = result['structuredContent']
    return not result['isError'] and answer.get('saved', True), answer.get('error', answer)


# La propuesta del anterior ya no escribe arriba, en ningún nivel. El rechazo dice por qué y dónde sí.
@pytest.mark.parametrize(('door', 'level'), [
    (through_the_panel, GENERAL), (through_the_panel, {'category': 'roles'}), (through_the_connector, READER),
], ids=['panel-general', 'panel-category', 'connector-subcategory'])
def test_the_proposal_left_behind_writes_nothing_above(c, api_client, door, level):
    c.api = api_client
    pass_on(c, c.second)

    saved, answer = door(c, add(level, LATE))

    said = answer.get('detail') or answer.get('message')
    assert (saved, answer['code'].lower()) == (False, 'proposal_of_another_client')
    assert 'los puede ver el cliente actual del proyecto: cámbialos desde una propuesta suya' in said
    assert 'Desde ésta se cambian los de cada caso y los que quedaron aparte' in said
    assert above(c) == []


# En su caso sí, y de ahí no pasa al cliente nuevo.
def test_the_proposal_left_behind_still_writes_in_its_cases(c):
    pass_on(c, c.second)
    delivered(c, his_own(c))

    write(c.admin, c.old, add({'req_id': 'REQ-003'}, LATE))

    assert [entry['value'] for entry in case(outline.for_proposal(c.old), 'REQ-003')['test_data']] == [LATE['value']]
    assert LATE['value'] not in read(c.second, f'{c.url}discovery/').content.decode()


def as_a_document(c, api, block):
    return api.patch(reverse('proposal-requirements-discovery', args=[c.old.pk]), block, format='json')


def as_a_json(c, api, block):
    return api.put(reverse('update-proposal-from-json', args=[c.old.pk]), {
        'title': c.old.title, 'client_name': c.old.client_name,
        'sections': {'general': {'clientName': c.old.client_name}, 'requirementsDiscovery': block}}, format='json')


# Un documento o un JSON de esa propuesta sólo llega a sus casos, aunque traiga un título de datos generales.
@pytest.mark.parametrize('door', [as_a_document, as_a_json])
def test_a_document_of_the_proposal_left_behind_only_reaches_its_cases(c, api_client, door):
    api_client.force_authenticate(c.admin)
    pass_on(c, c.second)
    block = api_client.get(reverse('export-proposal-json', args=[c.old.pk])).json()['requirementsDiscovery']
    block['markdown'] = block['markdown'].replace(
        '**Resultado esperado:** El libro vuelve al catálogo.',
        f"**Datos de prueba:**\n\n- **{LATE['label']}:** {LATE['value']}\n\n**Resultado esperado:** El libro vuelve al catálogo.",
    ) + '\n## Datos de prueba generales\n\n- **Dirección:** https://escrito-arriba.example.test\n'

    response = door(c, api_client, block)

    assert response.status_code == 200, response.json()
    assert [entry['value'] for entry in case(outline.for_proposal(c.old), 'REQ-003')['test_data']] == [LATE['value']]
    assert above(c) == []


# Lo apartado no se hace visible, tampoco desde el asistente.
def test_what_is_apart_never_becomes_visible(c, api_client):
    pass_on(c, c.second)
    proposal = his_own(c)

    connector = Connector(api_client, 'commercial', c.admin)
    asked = connector.call('manage_proposal_requirement_catalog', **{
        'proposal_id': proposal.pk, 'action': 'upsert', 'request_id': uuid4().hex,
        'if_match': cat.etag(cat.catalog_for(cat.owner(proposal))), 'entries': [{'key': f'{cat.APART}1', 'client_visible': True}]})
    refused = connector.call('confirm_action', rejected=True, confirmation_id=asked['confirmation_id'])

    assert refused['error']['message'].startswith('Esta categoría guarda los datos de un cliente anterior, y sólo la ve el equipo.')
    assert not RequirementCategory.objects.get(key=f'{cat.APART}1').client_visible


def the_one_left_behind(c):
    return c.old


# El equipo sí lo puede quitar, desde cualquier propuesta del proyecto. Si el cliente nuevo aún no tiene, basta la que quedó.
@pytest.mark.parametrize('proposal', [his_own, the_one_left_behind])
def test_the_team_can_remove_what_is_apart(c, proposal):
    pass_on(c, c.second)

    _, receipt = confirmed(write, c.admin, proposal(c), {**LEFT, 'subcategory': 'nivel-1', 'mode': 'replace', 'entries': []})

    assert receipt['removed'] == 1
    assert ADDRESS['value'] not in apart(c)[f'{cat.APART}1']
    assert len(apart(c)[f'{cat.APART}1']) == 4


# Borra la fila con su contraseña y nadie más la guarda: se pregunta siempre, aunque ningún caso la use. Vale por las dos puertas.
@pytest.mark.parametrize(('door', 'remove'), [
    (through_the_panel, lambda ids: {'mode': 'replace', 'entries': []}), (through_the_connector, lambda ids: {'mode': 'remove', 'ids': ids}),
], ids=['panel', 'connector'])
def test_taking_away_what_is_apart_always_asks(c, api_client, door, remove):
    c.api = api_client
    write(c.admin, c.old, {'req_id': 'REQ-003', 'mode': 'point', 'ids': []})
    pass_on(c, c.second)
    kept = apart(c)
    level = RequirementDatum.objects.filter(subcategory__category__key=LEFT['category'], subcategory__key='nivel-3')

    saved, answer = door(c, {**LEFT, 'subcategory': 'nivel-3', **remove([str(pk) for pk in level.values_list('pk', flat=True)])})

    assert answer['detail'] == 'Se borran 2 datos de un cliente anterior, 1 con contraseña. No se puede deshacer. Revísalo y confirma.'
    assert [row['has_password'] for row in answer['preview']['apart_removed']] == [True, False]
    assert (saved, apart(c)) == (False, kept)


# La huella es de esos datos: con ella no se borran otros, aunque sean los mismos en número.
def test_the_confirmation_is_for_those_data(c):
    pass_on(c, c.second)
    first, second = ({**LEFT, 'subcategory': level, 'mode': 'replace', 'entries': []} for level in ('nivel-1', 'nivel-2'))
    with pytest.raises(DeliveryConflict) as asked:
        write(c.admin, c.old, first)

    with pytest.raises(DeliveryConflict) as again:
        write(c.admin, c.old, second, confirm=True, preview_hash=asked.value.detail['preview_hash'])

    assert again.value.detail['detail'] == 'Se borra 1 dato de un cliente anterior, sin contraseña. No se puede deshacer. Revísalo y confirma.'
    assert len(apart(c)[f'{cat.APART}1']) == 5


# Los demás niveles siguen como estaban: si ningún caso usa el dato, se quita sin preguntar.
def test_any_other_level_is_asked_as_before(c):
    receipt = write(c.admin, c.old, {**GENERAL, 'mode': 'replace', 'entries': []})

    assert receipt['removed'] == 1


# Quien empieza usa la plantilla de categorías, aunque el proyecto guarde lo de un cliente anterior.
def test_the_template_ignores_what_is_apart(c):
    RequirementDatum.objects.filter(category__isnull=False).delete()
    RequirementDatum.objects.filter(subcategory__isnull=False).delete()
    RequirementAssignment.objects.all().delete()
    RequirementCategory.objects.filter(catalog__project=c.project).delete()
    pass_on(c, c.second)
    proposal = library(status='accepted')
    phase(c.project, proposal, c.admin, order=2)

    edit_catalog(c.admin, {'proposal': proposal}, 'seed', template='default', confirm=True)

    keys = [axis['key'] for axis in cat.axes(cat.catalog_for({'project_id': c.project.pk}))]
    assert (keys.count(f'{cat.APART}1'), len(keys)) == (1, 1 + len(cat.DEFAULT_AXES))


# El aviso de un dato repetido no manda a lo apartado, porque ahí nadie lo puede señalar.
def test_a_repeated_datum_is_not_sent_to_what_is_apart(c):
    pass_on(c, c.second)
    proposal = his_own(c)

    write(c.admin, proposal, add({'req_id': 'REQ-002'}, ADDRESS), add({'req_id': 'REQ-003'}, ADDRESS))

    [notice] = [row for row in outline.for_proposal(proposal)['notices'] if row.get('datum') == ADDRESS['value']]
    assert (notice['requirement_ids'], notice.get('already_in')) == (['REQ-002', 'REQ-003'], None)


# ── El proyecto vuelve al primero ──

# Lo de cada uno queda en su sitio aparte. Nada se pierde, nada se mezcla y arriba no queda nada de ninguno.
def test_going_back_mixes_nothing(c):
    his = above(c)
    pass_on(c, c.second)
    write(c.admin, his_own(c), add(GENERAL, MINE))

    pass_on(c, c.first)

    assert (apart(c), above(c)) == ({f'{cat.APART}1': his, f'{cat.APART}2': [MINE['value']]}, [])


# Y el primero vuelve a escribir arriba desde su propuesta de siempre.
def test_going_back_opens_his_proposal_again(c):
    pass_on(c, c.second)
    pass_on(c, c.first)

    write(c.admin, c.old, add(GENERAL, MINE))

    assert above(c) == [MINE['value']]
