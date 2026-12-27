"""An invented neighbourhood library, with test data at every level of its discovery."""
import json
from uuid import uuid4

from django.apps import apps

from accounts.models import Deliverable, DeliveryStage, ProjectPhase, Requirement
from accounts.services import delivery_cases as deliveries
from accounts.services import requirement_cases as cases
from accounts.services import requirement_outline as outline
from accounts.services import requirement_test_data as test_data
from accounts.tests.requirement_category_helpers import classify, labels, send, with_discovery
from content.models import BusinessProposal

READER = labels(('roles', 'lector'))
LIBRARIAN = labels(('roles', 'bibliotecario'))
SECRET = 'Estante*2026*'

# With the titles that every real discovery has: whatever is below one takes its module from it.
LIBRARY = '''# Biblioteca del Parque

## MÓDULO 1 · Catálogo

### REQ-001 — Buscar un libro
**Descripción:** El lector busca un libro por su título.

**Datos de prueba:**

- **Cuenta:** Ana Ruiz · `ana@example.test` · Lectores
- **Dónde:** Catálogo › Buscar

- **Cuenta:** Leo Paz · `leo@example.test`
- **Dónde:** Catálogo › Novedades
- **Datos para escribir:**
  - **Título:** El jardín de al lado
  - **Autor:** Una persona inventada
- Usa siempre el buscador grande.

**Rol:** Lector
**Qué puede hacer:**
- Buscar
- Filtrar
**Qué puede ver:** Los libros disponibles
**Resultado esperado:** Aparece el libro **con su estante**

### REQ-002 — Reservar un libro prestado
**Descripción:** El lector reserva un libro.
**Evento desencadenante:** El lector pulsa «Reservar».
**Flujo de trabajo:**
1. Se comprueba el préstamo.
2. Se guarda su lugar.
**Resultado esperado:** Queda en la fila.

## MÓDULO 2 · Devoluciones

### REQ-003 — Registrar una devolución
**Descripción:** El bibliotecario recibe el libro.
**Rol:** Bibliotecario
**Qué puede hacer:** Registrar
**Qué puede ver:** Los préstamos
**Resultado esperado:** El libro vuelve al catálogo.
'''


def library(status='negotiating', **extra):
    return with_discovery(BusinessProposal.objects.create(
        title='Biblioteca del Parque', client_name='Biblioteca ficticia', status=status, **extra), LIBRARY)


def roles(actor, target):
    """Prepare two roles and an internal category."""
    send(actor, target, 'upsert', entries=[
        {'key': 'roles', 'name': 'Roles', 'name_en': 'Roles'},
        {'key': 'lector', 'category': 'roles', 'name': 'Lector', 'name_en': 'Reader', 'order': 1},
        {'key': 'bibliotecario', 'category': 'roles', 'name': 'Bibliotecario', 'order': 2},
        {'key': 'equipo', 'name': 'Equipo', 'client_visible': False, 'order': 9},
        {'key': 'soporte', 'category': 'equipo', 'name': 'Soporte'},
    ])


def classified(actor, proposal):
    target = {'proposal': proposal}
    roles(actor, target)
    classify(actor, target, 'REQ-001', READER + labels(('equipo', 'soporte')))
    classify(actor, target, 'REQ-002', READER + LIBRARIAN)
    classify(actor, target, 'REQ-003', LIBRARIAN)
    return proposal


def phase(project, proposal, actor, order=1):
    """Link an accepted proposal the way the commercial flow leaves it."""
    proposal.deliverable = Deliverable.objects.create(
        project=project, title='Contrato de la biblioteca', uploaded_by=actor, category=Deliverable.CATEGORY_DOCUMENTS)
    proposal.client = project.client.profile
    proposal.status = 'accepted'
    proposal.save()
    return ProjectPhase.objects.create(project=project, business_proposal=proposal, order=order)


def write(actor, proposal, *changes, **extra):
    data = {'if_match': test_data.current_etag(proposal), 'request_id': uuid4().hex, 'changes': list(changes), **extra}
    return test_data.write(actor, data, proposal)


def confirmed(call, *args, **extra):
    """Do in two steps what the server asks to confirm, and return what it said and what it did."""
    try:
        return None, call(*args, **extra)
    except cases.ConfirmationRequired as asked:
        return asked.detail, call(*args, **extra, confirm=True, preview_hash=str(asked.detail['preview_hash']))


def add(target, *entries):
    return {**target, 'mode': 'add', 'entries': list(entries)}


def deliver(proposal):
    """Put every case of a proposal in front of its client, the way a published delivery does. Some of them are unfinished."""
    stage = deliveries.prepare(cases.phase_of(proposal).project, proposal_id=proposal.pk)['id']
    DeliveryStage.objects.filter(pk=stage).update(editorial_status='published')
    Requirement.objects.filter(stage=stage).update(review_status='in_review')


def reading(proposal, **options):
    return outline.for_proposal(proposal, **options)


def case(result, req_id):
    return next(row for row in result['requirements'] if row['id'] == req_id)


def node(result, category, subcategory=None):
    axis = next(axis for axis in result['dimensions'] if axis['key'] == category)
    return next(sub for sub in axis['subcategories'] if sub['key'] == subcategory) if subcategory else axis


def places_with(text):
    """Every table that keeps a value in sight, whatever its column."""
    return sorted({
        model._meta.label for model in apps.get_models()
        for row in model._base_manager.values() if text in json.dumps(row, default=str, ensure_ascii=False)
    })
