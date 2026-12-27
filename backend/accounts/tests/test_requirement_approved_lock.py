"""What a client approved is closed in the discovery, whatever the way in. A signature closes only what is not a case."""
import pytest
from django.core.management import CommandError
from django.db import transaction
from rest_framework.exceptions import ValidationError

from accounts.models import RequirementCaseVersion, RequirementDatum, RequirementSignedCopy
from accounts.services import delivery_workflow as delivery
from accounts.services import requirement_cases as cases
from accounts.services import requirement_categories as cat
from accounts.services import requirement_conversion as conversion
from accounts.services import requirement_outline as outline
from accounts.tests.delivery_helpers import GUIDE, version
from accounts.tests.requirement_category_helpers import classify, labels, send
from accounts.tests.requirement_conversion_helpers import ask, decide, old_text
from accounts.tests.requirement_delivery_helpers import (
    SHELVES, answer, approved, change, client_reading, confirmed, library_project, place, rewrite, saved, swap,
)
from accounts.tests.requirement_test_data_helpers import SECRET, case, node, write
from content.models import ProposalChangeLog, ProposalDocument
from content.services.proposal_requirements_discovery import document, save
from content.tests.data_integrity_helpers import scan

pytestmark = pytest.mark.django_db
BOOK = {'req_id': 'REQ-002'}


@pytest.fixture
def c():
    with transaction.atomic():
        return approved(library_project())


def text_of(c):
    return document(c.proposal)['markdown']


def sent(c, text, **extra):
    """A whole document with the two marks that the screen sends: the one of its text and the one of its labels."""
    labels_mark = cat.etag(cat.catalog_for(cat.owner(c.proposal)))
    return save(c.proposal, {**document(c.proposal), 'markdown': text, 'categories_etag': labels_mark, **extra}, actor=c.admin)


def own(c, code='REQ-002'):
    return case(outline.for_proposal(c.proposal), code)['test_data']


def everything(c):
    """What nobody may move while it is approved, and what a refused write must leave as it was."""
    return (cases.of(c.proposal), list(RequirementCaseVersion.objects.values()), list(RequirementDatum.objects.values()),
            ProposalChangeLog.objects.count())


def refused(c, call):
    before = everything(c)
    # Nothing here undoes what the service writes: if it left something behind, it is seen.
    with pytest.raises(ValidationError) as error:
        call()
    assert everything(c) == before
    return error.value.detail


# ── El candado, por cada vía ──

@pytest.mark.parametrize('fields', [
    {'title': 'Apartar un libro'}, {'description': 'El lector aparta un libro.'}, {'expected_result': 'Queda en la fila tres días'},
    {'roles': []}, {'workflows': [{'trigger': 'El lector pulsa «Reservar».', 'steps': ['Pulsa «Reservar».', 'Abre el libro prestado.']}]},
], ids=['title', 'a word', 'a full stop', 'roles', 'order of the steps'])
def test_the_text_of_an_approved_case_does_not_change(c, fields):
    detail = refused(c, lambda: change(c, {'mode': 'update', 'code': 'REQ-002', **fields}))

    assert detail['code'] == 'case_approved'
    assert (detail['cases'][0]['req_id'], detail['cases'][0]['by']) == ('REQ-002', 'Nora Díaz')


def test_the_refusal_says_what_and_what_to_do(c):
    detail = refused(c, lambda: change(c, {'mode': 'update', 'code': 'REQ-002', 'title': 'Apartar un libro'}))

    assert str(detail['detail']) == 'No se guardó nada. El cliente ya aprobó: REQ-002, cambió el título. Déjalo como estaba o crea una versión nueva.'


@pytest.mark.parametrize('action', [
    lambda c: change(c, {'mode': 'withdraw', 'code': 'REQ-002'}),
    lambda c: write(c.admin, c.proposal, {**BOOK, 'mode': 'add', 'entries': [{'label': 'Sala', 'value': '2'}]}),
    lambda c: write(c.admin, c.proposal, {**BOOK, 'mode': 'replace', 'entries': []}),
    lambda c: write(c.admin, c.proposal, {**BOOK, 'mode': 'update', 'entries': [{'id': own(c)[0]['id'], 'value': 'LIB-0103'}]}),
    lambda c: write(c.admin, c.proposal, {**BOOK, 'mode': 'update', 'entries': [{'id': own(c)[0]['id'], 'value': 'LIB - 0102'}]}),
    lambda c: write(c.admin, c.proposal, {**BOOK, 'mode': 'update', 'entries': [{'id': own(c)[0]['id'], 'password': SECRET}]}),
    lambda c: sent(c, swap(text_of(c), 'tres días', 'dos días')),
    lambda c: sent(c, swap(text_of(c), '### REQ-002', '### REQ-020')),
    lambda c: sent(c, swap(text_of(c), '**Qué puede ver:** Su lugar en la fila\n', '**Qué puede ver:** Su lugar en la fila\n**Datos de prueba:**\n- **Libro:** LIB-9999\n')),
], ids=['withdraw', 'add a datum', 'empty its data', 'change a datum', 'spaces inside a datum', 'a password', 'document', 'another code', 'data in a document'])
def test_no_other_way_in_changes_an_approved_case(c, action):
    assert refused(c, lambda: action(c))['code'] == 'case_approved'


def test_the_model_is_the_last_door(c):
    """Fails if somebody could write an approved version without passing through the service."""
    version_row = RequirementCaseVersion.objects.get(case__code='REQ-002', case__proposal=c.proposal)
    version_row.title = 'Apartar un libro'

    with pytest.raises(ValueError):
        version_row.save()
    with pytest.raises(ValueError):
        RequirementCaseVersion.objects.filter(pk=version_row.pk).update(title='Apartar un libro')
    with pytest.raises(ValueError):
        version_row.data.first().delete()


def test_a_direct_write_still_moves_the_mark(c):
    """Fails if somebody could change a text by itself and let the client approve one that he never read."""
    before = saved(c, 'REQ-001')

    RequirementCaseVersion.objects.filter(pk=before['version']).update(title='Encontrar un libro')

    assert saved(c, 'REQ-001')['edition'] == before['edition'] + 1


def test_one_approved_case_stops_the_whole_change(c):
    detail = refused(c, lambda: change(c, {'mode': 'update', 'code': 'REQ-001', 'title': 'Encontrar un libro'},
                                       {'mode': 'update', 'code': 'REQ-002', 'title': 'Apartar un libro'}))

    assert [row['req_id'] for row in detail['cases']] == ['REQ-002']


def test_several_approved_cases_are_spoken_of_together(c):
    answer(c, 'REQ-001')

    detail = refused(c, lambda: change(c, {'mode': 'update', 'code': 'REQ-001', 'title': 'Encontrar un libro'},
                                       {'mode': 'withdraw', 'code': 'REQ-002'}))

    assert str(detail['detail']) == ('No se guardó nada. El cliente ya aprobó: REQ-001, cambió el título; REQ-002, falta. '
                                     'Déjalos como estaban o crea una versión nueva de cada uno.')


# ── Lo que sí se puede ──

def test_the_others_still_change(c):
    rewrite(c, 'REQ-001', title='Encontrar un libro')

    assert case(client_reading(c), 'REQ-001')['title'] == 'Encontrar un libro'


def test_the_same_document_is_accepted(c):
    text = swap(text_of(c), '1. Abre el libro prestado.', '1)   Abre el libro prestado.\n')

    confirmed(lambda **extra: sent(c, swap(text, 'Buscar un libro', 'Encontrar un libro'), **extra))

    assert saved(c, 'REQ-001')['title'] == 'Encontrar un libro'
    assert place(c).review_status == 'approved'


def test_what_is_not_content_moves_freely(c):
    before = saved(c, 'REQ-002')['edition']
    change(c, {'mode': 'update', 'code': 'REQ-002', 'module': 'Reservas', 'priority': 'Alta', 'internal_notes': 'Acta del 12'},
           {'mode': 'move', 'code': 'REQ-002', 'before': 'REQ-001'})
    classify(c.admin, {'proposal': c.proposal}, 'REQ-002', labels(('roles', 'bibliotecario')))
    account = node(outline.for_proposal(c.proposal), 'roles', 'bibliotecario')['test_data'][0]['id']
    write(c.admin, c.proposal, {**BOOK, 'mode': 'point', 'ids': [account]})

    row, read = saved(c, 'REQ-002'), case(client_reading(c), 'REQ-002')
    assert (row['module'], row['priority'], row['internal_notes'], row['edition']) == ('Reservas', 'Alta', 'Acta del 12', before)
    assert [code['id'] for code in client_reading(c)['requirements']][0] == 'REQ-002'
    assert ([tag['subcategory'] for tag in read['categories']], [entry['id'] for entry in read['uses']]) == (['bibliotecario'], [account])
    assert place(c).review_status == 'approved'


def test_the_same_password_again_is_not_a_change(c):
    """Fails if the lock compared the encrypted token, which is another one every time."""
    with transaction.atomic():
        other = library_project()
    write(other.admin, other.proposal, {**BOOK, 'mode': 'update', 'entries': [{'id': own(other)[0]['id'], 'password': SECRET}]})
    approved(other)

    write(other.admin, other.proposal, {**BOOK, 'mode': 'update', 'entries': [{'id': own(other)[0]['id'], 'password': SECRET}]})

    assert place(other).review_status == 'approved'


def test_the_data_of_its_group_still_change(c):
    write(c.admin, c.proposal, {'category': 'roles', 'subcategory': 'lector', 'mode': 'add', 'entries': [{'label': 'Sala', 'value': '2'}]})

    assert [entry['label'] for entry in node(client_reading(c), 'roles', 'lector')['test_data']] == ['Ana Ruiz', 'Sala']


def test_merging_groups_moves_an_approved_case(c):
    fields = {'category': 'roles', 'from': 'lector', 'into': 'bibliotecario'}
    report = send(c.admin, {'proposal': c.proposal}, 'merge', **fields)

    send(c.admin, {'proposal': c.proposal}, 'merge', **fields, confirm=True, preview_hash=report['preview_hash'])

    assert case(client_reading(c), 'REQ-002')['categories'][0]['subcategory'] == 'bibliotecario'


# Quien fusiona sabe antes cuántos casos que el cliente ya ve cambian de grupo.
def test_merging_says_how_many_published_cases_move(c):
    report = send(c.admin, {'proposal': c.proposal}, 'merge', category='roles', **{'from': 'lector', 'into': 'bibliotecario'})

    assert report['preview']['published_cases'] == 2


# ── La sincronización tampoco se rompe desde Entregas ──

@pytest.mark.parametrize('fields', [{'title': 'Apartar un libro'}, {'guide': GUIDE}, {'description': 'Otra.'}], ids=['title', 'guide', 'description'])
def test_a_delivery_does_not_write_its_cases(c, fields):
    row = place(c, 'REQ-001')

    detail = refused(c, lambda: delivery.mutate_node(c.project.pk, c.admin, 'requirements', {'expected_version': version(c), **fields}, node_id=row.pk))

    assert detail['code'] == 'comes_from_discovery'
    assert 'levantamiento de «Catálogo y préstamos»' in str(detail['detail'])


def test_nothing_written_by_hand_enters_a_delivery_of_cases(c):
    detail = refused(c, lambda: delivery.mutate_node(c.project.pk, c.admin, 'requirements', {
        'expected_version': version(c), 'stage_id': place(c).stage_id, 'key': 'mano', 'title': 'A mano', 'guide': GUIDE}))

    assert detail['code'] == 'comes_from_discovery'


# ── La firma ──

def sign(c):
    ProposalDocument.objects.create(proposal=c.proposal, document_type='legal_annex', title='Anexo de prueba')


def test_a_signature_leaves_open_what_nobody_approved(c):
    sign(c)

    rewrite(c, 'REQ-001', title='Encontrar un libro')

    assert saved(c, 'REQ-001')['title'] == 'Encontrar un libro'


def test_the_first_change_after_a_signature_keeps_what_was_signed(c):
    signed = text_of(c)
    sign(c)

    rewrite(c, 'REQ-001', title='Encontrar un libro')
    rewrite(c, 'REQ-003', title='Recibir un libro')

    assert RequirementSignedCopy.objects.get(proposal=c.proposal).markdown == signed


def test_a_signature_closes_the_texts_that_are_not_cases(c):
    sign(c)

    detail = refused(c, lambda: sent(c, swap(text_of(c), 'presta libros a sus vecinos', 'presta libros y revistas')))

    assert detail['code'] == 'discovery_locked'


def test_another_case_after_a_signature_says_what_it_means(c):
    sign(c)

    asked, _ = confirmed(change, c, {'mode': 'add', 'title': 'Renovar un préstamo'})

    assert 'El contrato ya está firmado' in str(asked['detail'])


# ── Volver a la versión anterior ──

def test_the_previous_version_does_not_change_what_was_approved(c):
    conversion.restore()
    with transaction.atomic():
        other = approved(library_project())
    conversion_text(other, 'Queda en la fila tres días.', 'Queda en la fila dos días.')

    with pytest.raises(conversion.Clash) as clash:
        conversion.convert()

    assert clash.value.approved == ['REQ-002']
    assert saved(other, 'REQ-002')['expected_result'] == 'Queda en la fila tres días.'


# No entra solo ni a mano. Quien administra el servidor lo lee antes de descartarlo: si no, el aviso se quedaría para siempre.
def test_what_was_written_over_an_approval_is_read_and_discarded(c):
    conversion_text(c, 'Queda en la fila tres días.', 'Queda en la fila dos días.')

    told = decide('cases', proposal=c.proposal.pk)

    assert 'Queda en la fila dos días.' in told
    assert saved(c, 'REQ-002')['expected_result'] == 'Queda en la fila tres días.'
    assert scan(rule_ids=['PR10']) == []


def test_what_was_written_over_an_approval_cannot_stay(c):
    conversion_text(c, 'Queda en la fila tres días.', 'Queda en la fila dos días.')
    before = everything(c)

    with pytest.raises(CommandError, match='REQ-002. Lo aprobado sólo cambia con una versión nueva.*Usa --form cases'):
        ask('previous', proposal=c.proposal.pk)

    assert everything(c) == before


def conversion_text(c, old, new):
    """Write the previous form with what it says now, and then change it the way the previous version would."""
    from accounts.services import requirement_forms as forms
    subject = forms.Discovery(forms.tables(), c.proposal)
    subject.lock()
    subject.proposal.requirements_discovery = {'schema_version': 1, 'markdown': SHELVES}
    subject.proposal.save(update_fields=['requirements_discovery'])
    subject.note(forms.CONVERTED, 'Las dos dicen lo mismo.')
    old_text(c.proposal, old, new)


def test_going_back_leaves_a_guide_that_the_previous_version_can_read(c):
    conversion.restore()

    row = place_by_key(c)
    assert (row.case_id, row.title, row.guide['steps'], row.guide['expected_result']) == (
        None, 'Reservar un libro prestado', ['Abre el libro prestado.', 'Pulsa «Reservar».'], 'Queda en la fila tres días.')
    assert (row.review_status, row.reviews.count()) == ('approved', 1)


# La guía escrita a mano tiene sitio para todo lo que decía el caso.
@pytest.mark.parametrize(('lang', 'starts', 'does'), [
    ('es', 'Empieza cuando: El lector pulsa «Reservar».', 'Lector\nPuede hacer: Reservar\nPuede ver: Su lugar en la fila'),
    ('en', 'Starts when: El lector pulsa «Reservar».', 'Lector\nCan do: Reservar\nCan see: Su lugar en la fila'),
])
def test_going_back_keeps_when_it_starts_and_what_each_role_does(c, lang, starts, does):
    type(c.proposal).objects.filter(pk=c.proposal.pk).update(language=lang)

    conversion.restore()

    guide = place_by_key(c).guide
    assert (guide['preparation'], guide['allowed_actions']) == (starts, does)


def place_by_key(c, code='REQ-002'):
    from accounts.models import Requirement
    return Requirement.objects.get(stage__phase__scope__contract__project=c.project, key=code)
