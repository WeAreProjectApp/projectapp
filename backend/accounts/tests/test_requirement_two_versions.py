"""The previous version can be installed again, on purpose or by itself, and whatever anybody writes with it is not lost."""
import json
import logging
from hashlib import sha256
from io import StringIO
from uuid import uuid4

import pytest
from django.core.management import CommandError, call_command
from django.db.models.signals import post_migrate

from accounts import migration_hooks
from accounts.models import RequirementAssignment, RequirementCase, RequirementCaseVersion, RequirementDatum, RequirementTestData
from accounts.services import requirement_cases as cases
from accounts.services import requirement_categories as cat
from accounts.services import requirement_conversion as conversion
from accounts.services import requirement_forms as forms
from accounts.tests.requirement_category_helpers import classify, labels
from accounts.tests.requirement_conversion_helpers import (
    ask, decide, entry, keep, label, old_data, old_label, old_library, old_text, seen, seen_before,
)
from accounts.tests.requirement_test_data_helpers import SECRET, add, case, node, reading, roles, write
from content.models import BusinessProposal, ProposalChangeLog
from content.tests.data_integrity_helpers import scan

pytestmark = pytest.mark.django_db
WAIT, TWO_DAYS, FIVE_DAYS = 'Queda en la fila.', 'Queda en la fila dos días.', 'Queda en la fila cinco días.'


@pytest.fixture
def proposal(admin_user):
    """A discovery that already became cases, with data and labels at every level."""
    found = old_library()
    roles(admin_user, {'proposal': found})
    keep(entry('Cuenta', 'Ana Ruiz'), subcategory=reader(found))
    keep(entry('Libro', 'LIB-0102'), proposal=found, req_id='REQ-002')
    label(found, 'REQ-002', reader(found))
    conversion.convert()
    return found


def group(proposal, key):
    return cat.catalog_for(cat.owner(proposal)).categories.get(key='roles').subcategories.get(key=key)


def reader(proposal):
    return group(proposal, 'lector')


def said(proposal, code='REQ-002'):
    return case(reading(proposal), code)


def change(actor, proposal, code='REQ-002', **fields):
    row = next(row for row in cases.of(proposal)['cases'] if row['code'] == code)
    cases.write(actor, {'request_id': uuid4().hex, 'changes': [{'mode': 'update', 'code': code, 'if_match': cases.etag(row), **fields}]}, proposal)


def everything():
    models = (RequirementCase, RequirementCaseVersion, RequirementDatum, RequirementAssignment, RequirementTestData, ProposalChangeLog)
    return [list(model.objects.order_by('pk').values()) for model in models] + [
        list(BusinessProposal.objects.order_by('pk').values('requirements_discovery'))]


def deploy():
    call_command('migrate', verbosity=0, interactive=False)


# ── Las dos historias, de principio a fin ──

# El despliegue falla y vuelve solo a la versión anterior, sin que nadie corra nada. Lo que se escribe con ella llega en el siguiente.
def test_a_deployment_that_goes_back_by_itself_loses_nothing(proposal):
    old_text(proposal, WAIT, TWO_DAYS)
    old_data(entry('Libro', 'LIB-0999'), proposal=proposal, req_id='REQ-002')
    old_data(entry('Cuenta', 'Leo Paz'), subcategory=reader(proposal))
    old_label(proposal, 'REQ-002', away=reader(proposal), to=group(proposal, 'bibliotecario'))

    deploy()

    row = said(proposal)
    assert (row['expected_result'], [datum['value'] for datum in row['test_data']]) == (TWO_DAYS, ['LIB-0999'])
    assert row['categories'] == labels(('roles', 'bibliotecario'))
    assert [datum['value'] for datum in node(reading(proposal), 'roles', 'lector')['test_data']] == ['Leo Paz']


# Alguien vuelve a propósito, escribe con la anterior y después con la nueva. Convertir más tarde ya no pisa lo último.
def test_going_back_on_purpose_and_forward_loses_nothing(admin_user, proposal):
    change(admin_user, proposal, title='Pedir un libro')
    call_command('requirement_cases', 'restore')
    old_text(proposal, WAIT, TWO_DAYS)
    deploy()
    change(admin_user, proposal, expected_result=FIVE_DAYS)

    call_command('requirement_cases', 'convert')
    assert (said(proposal)['title'], said(proposal)['expected_result']) == ('Pedir un libro', FIVE_DAYS)

    call_command('requirement_cases', 'restore')
    assert seen_before(proposal)['REQ-002']['expected_result'] == FIVE_DAYS


# ── Sólo cambió una ──

@pytest.mark.parametrize('part', ['text', 'own data', 'shared data', 'labels'])
def test_what_only_the_previous_version_changed_becomes_cases(proposal, part):
    {'text': lambda: old_text(proposal, WAIT, TWO_DAYS),
     'own data': lambda: old_data(proposal=proposal, req_id='REQ-002'),
     'shared data': lambda: old_data(entry('Cuenta', 'Leo Paz'), subcategory=reader(proposal)),
     'labels': lambda: old_label(proposal, 'REQ-001', to=reader(proposal))}[part]()

    assert conversion.catch_up()[1] == []

    assert {
        'text': said(proposal)['expected_result'], 'own data': said(proposal)['test_data'],
        'shared data': [datum['value'] for datum in node(reading(proposal), 'roles', 'lector')['test_data']],
        'labels': said(proposal, 'REQ-001')['categories'],
    }[part] == {'text': TWO_DAYS, 'own data': [], 'shared data': ['Leo Paz'], 'labels': labels(('roles', 'lector'))}[part]


# Lo que sólo cambió en ésta se queda, y quien vuelve lo encuentra.
def test_what_only_the_cases_changed_stays(admin_user, proposal):
    change(admin_user, proposal, expected_result=TWO_DAYS)
    classify(admin_user, {'proposal': proposal}, 'REQ-002', labels(('roles', 'bibliotecario')))
    before = everything()

    deploy()
    assert everything() == before

    call_command('requirement_cases', 'restore')
    assert seen_before(proposal)['REQ-002']['expected_result'] == TWO_DAYS
    assert list(RequirementAssignment.objects.values_list('req_id', 'subcategory__key')) == [('REQ-002', 'bibliotecario')]


# Las etiquetas son filas de las dos: quitar una desde los casos no parece un cambio de la versión anterior.
def test_a_label_that_leaves_from_the_cases_is_not_a_clash(admin_user, proposal):
    classify(admin_user, {'proposal': proposal}, 'REQ-002', labels(('roles', 'bibliotecario')))
    old_text(proposal, 'Buscar un libro', 'Encontrar un libro')

    done, stuck = conversion.catch_up()

    assert (done, len(stuck)) == ([], 1)
    old_text(proposal, 'Encontrar un libro', 'Buscar un libro')
    assert conversion.catch_up() == ([], [])


# ── Cambiaron las dos ──

@pytest.fixture
def clash(admin_user, proposal):
    old_text(proposal, WAIT, TWO_DAYS)
    change(admin_user, proposal, 'REQ-001', title='Encontrar un libro')
    return proposal


@pytest.mark.parametrize('action', ['convert', 'restore', 'check'])
def test_when_both_changed_nothing_is_written(clash, action):
    before = everything()

    with pytest.raises(CommandError):
        call_command('requirement_cases', action)
    assert everything() == before


# Dice qué propuesta y qué casos, y nunca lo que dicen.
def test_a_clash_names_the_proposal_and_its_cases(clash):
    with pytest.raises(conversion.Clash) as error:
        conversion.convert()

    assert str(error.value).startswith(f'Propuesta {clash.pk}: ')
    assert error.value.different == ['REQ-001', 'REQ-002']
    assert not any(word in str(error.value) for word in ('fila', 'Encontrar'))


# El choque de una no detiene a las demás, no tumba el despliegue y se dice en su salida y en el registro.
def test_a_clash_neither_stops_the_deployment_nor_passes_unnoticed(admin_user, capsys, caplog, clash):
    other = old_library()
    before = [row for row in everything()[0] if row['proposal_id'] == clash.pk]

    with caplog.at_level(logging.ERROR, logger='accounts.migration_hooks'):
        deploy()

    told = capsys.readouterr().err
    assert f'Propuesta {clash.pk}: ' in told and 'REQ-001, REQ-002' in told
    assert f'Propuesta {clash.pk}: ' in caplog.text
    assert [row for row in everything()[0] if row['proposal_id'] == clash.pk] == before
    assert list(case_codes(other)) == ['REQ-001', 'REQ-002', 'REQ-003']


def case_codes(proposal):
    return [row['code'] for row in cases.of(proposal)['cases']]


# Sigue a la vista donde se trabaja hasta que alguien decide: en la integridad de datos y en el propio levantamiento.
def test_a_clash_stays_in_sight_until_somebody_decides(clash):
    finding, = scan(rule_ids=['PR10'])
    assert finding.evidence == {'proposal': clash.pk, 'both': True, 'different': ['REQ-001', 'REQ-002']}
    assert reading(clash)['previous_version'] == ['REQ-001', 'REQ-002']

    decide('cases', proposal=clash.pk)
    clash.refresh_from_db()

    assert (scan(rule_ids=['PR10']), reading(clash)['previous_version']) == ([], [])


# Quien decide ve lo que no se queda, y lo descartado no vuelve solo aunque la versión anterior escriba otra vez.
@pytest.mark.parametrize(('form', 'titles', 'shown'), [
    ('cases', ('Encontrar un libro', WAIT), TWO_DAYS), ('previous', ('Buscar un libro', TWO_DAYS), 'Encontrar un libro'),
])
def test_deciding_leaves_both_saying_the_same(clash, form, titles, shown):
    assert shown in decide(form, proposal=clash.pk)

    assert (said(clash, 'REQ-001')['title'], said(clash)['expected_result']) == titles
    old_text(clash, 'Registrar una devolución', 'Recibir una devolución')
    deploy()
    assert (said(clash, 'REQ-001')['title'], said(clash)['expected_result']) == titles
    assert said(clash, 'REQ-003')['title'] == 'Recibir una devolución'


# Los datos que comparte un catálogo chocan y se deciden igual.
def test_shared_data_clash_and_are_decided(admin_user, proposal):
    old_data(entry('Cuenta', 'Leo Paz'), subcategory=reader(proposal))
    write(admin_user, proposal, add({'category': 'roles', 'subcategory': 'lector'}, {'label': 'Sala', 'value': 'Norte'}))
    catalog = cat.catalog_for(cat.owner(proposal))

    assert conversion.catch_up() == ([], [str(conversion.Clash(forms.Levels(None, catalog), ['los datos de Roles › Lector']))])

    decide('previous', catalog=catalog.pk)
    assert [datum['value'] for datum in node(reading(proposal), 'roles', 'lector')['test_data']] == ['Leo Paz']


def test_there_is_nothing_to_decide_without_a_clash(proposal):
    with pytest.raises(CommandError, match='no hay nada que decidir'):
        call_command('requirement_cases', 'keep', proposal=proposal.pk, form='cases')


# ── Antes de borrar, se enseña todo ──

@pytest.fixture
def only_here(admin_user, clash):
    """A case that the previous version never knew, with everything that a case can have."""
    cases.write(admin_user, {'request_id': uuid4().hex, 'changes': [{
        'mode': 'add', 'title': 'Renovar un préstamo', 'internal_notes': 'Acta del 12', 'categories': labels(('roles', 'lector'))}]}, clash)
    account = node(reading(clash), 'roles', 'lector')['test_data'][0]['id']
    write(admin_user, clash, add({'req_id': 'REQ-004'}, {'label': 'Tarjeta', 'value': 'T-77', 'password': SECRET}),
          {'req_id': 'REQ-004', 'mode': 'point', 'ids': [account]})
    return clash


WHOLE = ('REQ-004 · sólo está aquí', 'Renovar un préstamo', 'Tarjeta: T-77 (con contraseña)', 'Notas internas: Acta del 12',
         'Etiquetas: Roles › Lector', 'Datos de otro nivel que usa:\n  - Cuenta: Ana Ruiz')


# Un caso que sólo está en una se pierde para siempre: la primera vez se lee entero y no se toca nada.
def test_the_first_time_it_only_shows_what_would_be_deleted(only_here):
    before = everything()

    told = ask('previous', proposal=only_here.pk)

    assert [words for words in WHOLE if words not in told] == []
    assert 'Contraseñas que no se podrán recuperar: Tarjeta, en REQ-004.' in told
    assert SECRET not in told
    assert everything() == before


def test_it_deletes_when_somebody_confirms_what_they_saw(only_here):
    decide('previous', proposal=only_here.pk)

    assert case_codes(only_here) == ['REQ-001', 'REQ-002', 'REQ-003']


# La marca es de lo que se enseñó: si alguien escribe después, en la forma que sea, se vuelve a enseñar y no se borra nada.
@pytest.mark.parametrize('what', ['its note', 'its text', 'its password', 'its labels', 'the data it uses', 'the previous version'])
def test_a_change_after_looking_is_shown_again(admin_user, only_here, what):
    mark = seen(ask('previous', proposal=only_here.pk))
    {'its note': lambda: change(admin_user, only_here, 'REQ-004', internal_notes='Acta del 19'),
     'its text': lambda: change(admin_user, only_here, 'REQ-004', expected_result='Se guarda otra fecha.'),
     'its password': lambda: RequirementDatum.objects.filter(label='Tarjeta').update(password_encrypted='another-token'),
     'its labels': lambda: classify(admin_user, {'proposal': only_here}, 'REQ-004', labels(('roles', 'bibliotecario'))),
     'the data it uses': lambda: write(admin_user, only_here, {'req_id': 'REQ-004', 'mode': 'point', 'ids': []}),
     'the previous version': lambda: old_text(only_here, 'El lector reserva un libro.', 'El lector aparta un libro.')}[what]()
    before, told = everything(), StringIO()

    with pytest.raises(CommandError, match='Algo cambió desde que lo viste'):
        call_command('requirement_cases', 'keep', form='previous', proposal=only_here.pk, confirm=mark, stdout=told)

    assert everything() == before
    assert seen(told.getvalue()) != mark


# Un caso que sigue no pierde lo que la versión anterior no conoce, y no se anuncia como perdido.
def test_a_case_that_goes_on_keeps_its_note(admin_user, clash):
    change(admin_user, clash, 'REQ-001', internal_notes='Acta del 12')

    told = decide('previous', proposal=clash.pk)

    assert said(clash, 'REQ-001')['internal_notes'] == 'Acta del 12'
    assert 'Acta del 12' not in told
    assert 'conserva sus notas internas' in told


# Si la que se va no tiene nada propio, se dice, en vez de una lista vacía.
def test_it_says_when_nothing_would_be_lost(admin_user, proposal):
    old_text(proposal, WAIT, TWO_DAYS)
    change(admin_user, proposal, expected_result=TWO_DAYS)
    cases.write(admin_user, {'request_id': uuid4().hex, 'changes': [{'mode': 'add', 'title': 'Renovar un préstamo'}]}, proposal)

    assert 'Nada: la que se queda ya tiene todo lo de ésta.' in ask('cases', proposal=proposal.pk)


# Quien mira las dos antes de decidir lee lo mismo que verá al elegir.
def test_looking_at_both_shows_everything_of_each(capsys, only_here):
    with pytest.raises(CommandError):
        call_command('requirement_cases', 'check', texts=True)

    told = capsys.readouterr().out
    assert [words for words in WHOLE if words not in told] == []
    assert TWO_DAYS in told


# Los datos que se comparten dicen qué casos los usan, porque dejarían de tenerlos.
def test_shared_data_say_who_uses_them(admin_user, proposal):
    old_data(entry('Cuenta', 'Leo Paz'), subcategory=reader(proposal))
    write(admin_user, proposal, add({'category': 'roles', 'subcategory': 'lector'}, {'label': 'Sala', 'value': 'Norte', 'password': SECRET}))
    room = node(reading(proposal), 'roles', 'lector')['test_data'][1]['id']
    write(admin_user, proposal, {'req_id': 'REQ-003', 'mode': 'point', 'ids': [room]})

    told = ask('previous', catalog=cat.catalog_for(cat.owner(proposal)).pk)

    assert f'Sala: Norte (con contraseña) (lo usan REQ-003 de la propuesta {proposal.pk})' in told
    assert 'Contraseñas que no se podrán recuperar: Sala, en los datos de Roles › Lector.' in told


# ── Un renglón suelto ──

LOOSE = 'Preguntar a la biblioteca cuántos días.'


def loose(proposal):
    """The previous version accepts a row without a field. Nobody else reads it, so for us it is a note of the team."""
    old_text(proposal, 'Reservar un libro prestado\n', f'Reservar un libro prestado\n{LOOSE}\n')


def test_a_loose_row_of_the_previous_version_reaches_the_notes(proposal):
    loose(proposal)

    assert conversion.catch_up() == ([f'Propuesta {proposal.pk}'], [])
    assert said(proposal)['internal_notes'] == LOOSE


def test_a_loose_row_is_shown_before_it_is_deleted(admin_user, proposal):
    loose(proposal)
    change(admin_user, proposal, 'REQ-001', title='Encontrar un libro')

    assert f'Notas internas: {LOOSE}' in ask('cases', proposal=proposal.pk)


# ── Un texto que no se puede leer ──

@pytest.fixture
def unreadable(clash):
    old_text(clash, '### REQ-003', '### REQ-002')
    return clash


# Nadie sabe decir qué trae, así que se enseña tal como está antes de descartarlo.
def test_a_text_that_cannot_be_read_is_shown_as_it_is(unreadable):
    told = decide('cases', proposal=unreadable.pk)

    assert unreadable.requirements_discovery['markdown'].rstrip() in told
    assert scan(rule_ids=['PR10']) == []


# No se queda, y dice dónde está el problema y cómo salir de ahí.
def test_a_text_that_cannot_be_read_never_stays(capsys, unreadable):
    before = everything()

    with pytest.raises(CommandError, match='no se puede convertir.*descártalo con --form cases'):
        call_command('requirement_cases', 'keep', form='previous', proposal=unreadable.pk)

    assert 'No cuadra: REQ-002, renglón' in capsys.readouterr().out
    assert everything() == before


# Aunque los casos no hayan cambiado: nadie puede traerlo, así que alguien tiene que poder descartarlo.
def test_a_text_that_cannot_be_read_can_leave_without_a_clash(proposal):
    old_text(proposal, '### REQ-003', '### REQ-002')

    told = decide('cases', proposal=proposal.pk)

    proposal.refresh_from_db()
    assert '### REQ-002 — Registrar una devolución' in told
    assert '### REQ-003 — Registrar una devolución' in proposal.requirements_discovery['markdown']
    assert scan(rule_ids=['PR10']) == []


def test_looking_says_where_a_text_cannot_be_read(capsys, unreadable):
    with pytest.raises(CommandError):
        call_command('requirement_cases', 'check')
    assert 'No cuadra: REQ-002, renglón' in capsys.readouterr().out


# Escribir lo mismo en las dos no es un choque.
def test_the_same_change_on_both_sides_is_not_a_clash(admin_user, proposal):
    old_text(proposal, WAIT, TWO_DAYS)
    change(admin_user, proposal, expected_result=TWO_DAYS)

    assert conversion.catch_up() == ([f'Propuesta {proposal.pk}'], [])


# ── migrate, todas las veces ──

def test_migrating_three_times_writes_once(proposal):
    old_text(proposal, WAIT, TWO_DAYS)
    deploy()
    once = everything()

    deploy()
    deploy()

    assert everything() == once
    assert said(proposal)['expected_result'] == TWO_DAYS


# Un texto que no se puede leer no tumba el despliegue: se dice cuál, y los demás pasan.
def test_a_text_that_cannot_be_read_does_not_stop_the_rest(capsys, proposal):
    old_text(proposal, '### REQ-003', '### REQ-002')
    other = old_library()

    deploy()

    assert f'Propuesta {proposal.pk}: ' in capsys.readouterr().err
    assert case_codes(other) == ['REQ-001', 'REQ-002', 'REQ-003']
    assert case_codes(proposal) == ['REQ-001', 'REQ-002', 'REQ-003']


@pytest.mark.parametrize(('module', 'step'), [(conversion, 'catch_up'), (migration_hooks, '_up_to_date')])
def test_an_unexpected_error_does_not_stop_the_deployment(capsys, monkeypatch, proposal, module, step):
    def broken(*args):
        raise RuntimeError('algo que nadie previó')
    monkeypatch.setattr(module, step, broken)

    deploy()

    assert 'no se pudo mirar' in capsys.readouterr().err


# Vaciar una base también avisa como migrate, pero sin plan. Ahí no hay nada que traer.
def test_emptying_a_database_brings_nothing(monkeypatch, proposal):
    monkeypatch.setattr(conversion, 'catch_up', lambda: pytest.fail('it should not run'))

    migration_hooks.bring_discoveries(sender=None)

    assert any(migration_hooks.bring_discoveries in receiver for receiver in [
        [found() if callable(found) and not hasattr(found, '__name__') else found for found in entry_] for entry_ in post_migrate.receivers])


# ── Lo que queda anotado ──

# Una contraseña puede estar en el texto o en un dato. La nota lleva una huella que sólo repite este servidor.
def test_a_note_cannot_be_guessed_from_the_history(settings, admin_user, proposal):
    old_text(proposal, WAIT, f'Queda en la fila. Contraseña: {SECRET}')
    conversion.convert()
    note = ProposalChangeLog.objects.filter(proposal=proposal, field_name=forms.STATE).order_by('-pk').first()
    marks, form = json.loads(note.old_value), forms.Discovery(forms.tables(), proposal).previous()
    plain = sha256(json.dumps(form, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    settings.SECRET_KEY = 'another-server'

    assert SECRET not in note.old_value + note.description
    assert plain not in marks.values()
    assert forms.mark(form) != marks['previous']


# Cambiar la llave del servidor no parece un cambio mientras la de antes siga anotada.
def test_a_new_secret_is_not_a_change(settings, proposal):
    settings.SECRET_KEY_FALLBACKS = [settings.SECRET_KEY]
    settings.SECRET_KEY = 'another-key'

    assert forms.moved(forms.Discovery(forms.tables(), proposal)) == (False, None)
