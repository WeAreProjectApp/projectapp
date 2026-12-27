"""The invented library already in a project with a signed contract, ready to deliver its cases."""
from datetime import timedelta
from uuid import uuid4

from django.utils import timezone

from accounts.models import Requirement
from accounts.services import delivery_workflow as delivery
from accounts.services import requirement_cases as cases
from accounts.services import requirement_outline as outline
from accounts.services import requirement_versions as versions
from accounts.tests.delivery_helpers import build_delivery_context, version
from accounts.tests.requirement_category_helpers import classify, with_discovery
from accounts.tests.requirement_test_data_helpers import LIBRARIAN, READER, SECRET, add, case, confirmed, phase, roles, write
from content.models import BusinessProposal

SHELVES = '''# Biblioteca del Parque

La biblioteca presta libros a sus vecinos.

## MÓDULO 1 · Catálogo

### REQ-001 — Buscar un libro
**Prioridad:** Alta
**Descripción:** El lector busca un libro por su título.
**Rol:** Lector
**Qué puede hacer:** Buscar
**Qué puede ver:** Los libros disponibles
**Evento desencadenante:** El lector abre el catálogo.
**Flujo de trabajo:**
1. Escribe el título.
2. Pulsa «Buscar».
**Resultado esperado:** Aparece el libro **con su estante**.

### REQ-002 — Reservar un libro prestado
**Descripción:** El lector guarda su lugar en la fila.
**Rol:** Lector
**Qué puede hacer:** Reservar
**Qué puede ver:** Su lugar en la fila
**Evento desencadenante:** El lector pulsa «Reservar».
**Flujo de trabajo:**
1. Abre el libro prestado.
2. Pulsa «Reservar».
**Resultado esperado:** Queda en la fila tres días.

## MÓDULO 2 · Devoluciones

### REQ-003 — Registrar una devolución
**Descripción:** El bibliotecario recibe el libro.
**Rol:** Bibliotecario
**Qué puede hacer:** Recibir libros
**Qué puede ver:** Los préstamos
**Evento desencadenante:** Un lector devuelve un libro.
**Flujo de trabajo:**
1. Lee el código del libro.
**Resultado esperado:** El libro vuelve al catálogo.
'''
LOANS = SHELVES.replace('Biblioteca del Parque', 'Multas').replace('REQ-00', 'REQ-10')
NOTE = 'La biblioteca bajó el plazo a dos días.'


def swap(text, old, new):
    """Write over something that is really there: otherwise a test would send the same text and believe that it changed."""
    assert old in text, old
    return text.replace(old, new)


def shelves(context, *, title='Catálogo y préstamos', text=SHELVES, order=1, data=True):
    """One phase with three complete cases, classified and with test data at every level."""
    proposal = with_discovery(BusinessProposal.objects.create(title=title, client_name='Biblioteca ficticia', status='negotiating'), text)
    phase(context.project, proposal, context.admin, order=order)
    if data:
        target = {'proposal': proposal}
        roles(context.admin, target)
        classify(context.admin, target, 'REQ-001', READER)
        classify(context.admin, target, 'REQ-002', READER)
        classify(context.admin, target, 'REQ-003', LIBRARIAN)
        write(context.admin, proposal,
              add({'general': True}, {'label': 'Dirección', 'value': 'https://pruebas.example.test'}),
              add({'category': 'roles', 'subcategory': 'lector'}, {'label': 'Ana Ruiz', 'value': 'ana@example.test', 'password': SECRET}),
              add({'category': 'roles', 'subcategory': 'bibliotecario'}, {'label': 'Leo Paz', 'value': 'leo@example.test', 'password': SECRET}),
              add({'req_id': 'REQ-002'}, {'label': 'Libro', 'value': 'LIB-0102'}))
    return proposal


def library_project():
    """A project with people of its own, so that a test can have two."""
    context = build_delivery_context()
    for person in (context.admin, context.client):
        person.username = person.email = f'{uuid4().hex}@example.test'
        person.save()
    # What the general builder writes by hand belongs to other tests.
    context.stage.delete()
    context.phase.delete()
    context.client.first_name, context.client.last_name = 'Nora', 'Díaz'
    context.client.save()
    context.proposal = shelves(context)
    return context


def prepare(context, **data):
    return delivery.prepare_from_discovery(context.project.pk, context.admin, {
        'expected_version': version(context), 'request_id': uuid4().hex, **data})['result']


def publish(context, stage_id=None):
    stage_id = stage_id or Requirement.objects.filter(case__isnull=False).latest('pk').stage_id
    return delivery.publish_stage(context.project.pk, context.admin, stage_id, {
        'expected_version': version(context), 'request_id': uuid4().hex})


def published(context):
    """Prepare and publish everything, which is where most stories start."""
    prepare(context)
    publish(context)
    return context


def place(context, code='REQ-002'):
    return Requirement.objects.select_related('case', 'stage').get(case__proposal=context.proposal, case__code=code)


def client_reading(context):
    return outline.for_delivery(context.project, client=True)


def answer(context, code='REQ-002', decision='approved', message=None, *, read=None, actor=None):
    """What the client sends from the text that he opened, which is ``read`` or the one that he would find now."""
    row = place(context, code)
    seen = read or case(client_reading(context), code)['delivery']
    if message is None:
        message = '' if decision == 'approved' else 'No dice cuánto dura la reserva.'
    return delivery.review_stage(context.project.pk, actor or context.client, row.stage_id, {
        'expected_version': 0, 'request_id': uuid4().hex, 'decisions': [{
            'requirement_id': row.pk, 'version': seen['version'], 'edition': seen['edition'],
            'decision': decision, 'message': message}]})['result']


def approved(context, code='REQ-002'):
    published(context)
    answer(context, code)
    return context


def saved(context, code):
    return next(row for row in cases.of(context.proposal)['cases'] if row['code'] == code)


def change(context, *changes, **extra):
    """Write cases by their fields. ``update`` and ``withdraw`` take the mark that is in force."""
    marked = [{**row, **({'if_match': cases.etag(saved(context, row['code']))} if row['mode'] in ('update', 'withdraw') else {})} for row in changes]
    return cases.write(context.admin, {'request_id': uuid4().hex, 'changes': marked, **extra}, context.proposal)


def rewrite(context, code='REQ-002', **fields):
    fields = fields or {'expected_result': 'Queda en la fila dos días.'}
    return confirmed(change, context, {'mode': 'update', 'code': code, **fields})


def version_data(context, code='REQ-002', **data):
    return {'request_id': uuid4().hex, 'code': code, 'if_match': cases.etag(saved(context, code)),
            'change_note': NOTE, 'content': {'expected_result': 'Queda en la fila dos días.'}, **data}


def new_version(context, code='REQ-002', **data):
    values = version_data(context, code, **data)
    return confirmed(lambda **extra: versions.create(context.admin, {**values, **extra}, context.proposal))


def yesterday():
    return timezone.now() - timedelta(days=1)
