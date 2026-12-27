"""Synthetic course catalog with two independent classification axes."""
from uuid import uuid4

from accounts.services import requirement_categories as cat
from accounts.services.delivery_workflow import _workspace_version
from content.models import BusinessProposal
from content.services.proposal_requirements_discovery import save


def markdown(count=12):
    return ''.join(
        f"## MÓDULO {n} · {'Venta del curso' if n < 7 else 'Encuestas'}\r\n"
        f'### REQ-{n:03} — Consultar curso {n}\r\n'
        f'**Descripción:** Consultar el curso {n}.\r\n'
        f"**Rol:** {'Profesor' if n % 2 else 'Estudiante'}\r\n"
        '**Qué puede hacer:** Ver avances\r\n**Qué puede ver:** Sus cursos\r\n'
        f'**Resultado esperado:** Aparece el avance {n}.\r\n'
        for n in range(1, count + 1)
    )


def with_discovery(proposal, text):
    """Give a proposal the cases of a document, the way the server saves it."""
    save(proposal, {'schema_version': 1, 'markdown': text}, creating_proposal=True)
    return proposal


def discovery():
    return with_discovery(BusinessProposal.objects.create(
        title='Cursos de prueba', client_name='Escuela ficticia', status='negotiating'), markdown())


def options():
    return [
        {'key': 'docente', 'category': 'roles', 'name': 'Docente', 'aliases': ['Profesor']},
        {'key': 'estudiante', 'category': 'roles', 'name': 'Estudiante'},
        {'key': 'venta', 'category': 'modulos', 'name': 'Venta del curso'},
        {'key': 'encuestas', 'category': 'modulos', 'name': 'Encuestas'},
    ]


def current(target):
    return cat.catalog_for(cat.owner(**target))


def send(actor, target, action, **data):
    extra = {'expected_version': _workspace_version(target['project'])} if 'project' in target else {}
    return cat.write(actor, {'action': action, 'request_id': uuid4().hex, 'if_match': cat.etag(current(target)),
                             **extra, **data}, **target)


def setup(actor, target):
    send(actor, target, 'seed', template='default', confirm=True)
    return send(actor, target, 'upsert', entries=options())


def labels(*keys):
    return [{'category': a, 'subcategory': b} for a, b in keys]


def classify(actor, target, pk, values, mode='replace', **extra):
    return send(actor, target, 'assign', assignments=[{
        'req_id' if 'proposal' in target else 'delivery_requirement_id': pk, 'mode': mode, 'categories': values,
    }], **extra)
