"""A synthetic project exercises classification over the exposed MCP endpoints."""
from collections import Counter
from copy import deepcopy
from uuid import uuid4

import pytest

from accounts.models import Deliverable, ProjectPhase
from accounts.tests.delivery_authoring_helpers import build_authoring_context, guides_payload, guide_leaf, manual_payload, source_document
from accounts.tests.delivery_helpers import GUIDE, RECORDED_AT
from accounts.tests.requirement_category_helpers import labels, markdown
from content.models import BusinessProposal, McpConnector, McpCredential
from content.views.mcp_blog import McpEndpointThrottle


pytestmark = pytest.mark.django_db

GET_CATALOG = 'get_proposal_requirement_catalog'
MANAGE = 'manage_proposal_requirement_catalog'
DISCOVERY = 'get_proposal_requirements_discovery'
QUERY = 'query_requirement_discovery'
ASSIGN = 'set_requirement_discovery_categories'
TEACHER = labels(('roles', 'docente'))
ROLES = [
    ('administrador', 'Administrador', list(range(1, 8)), []),
    ('visitante', 'Visitante', [7, 8, 9, 10], ['Contacto', 'Lector', 'Interesado']),
    ('estudiante', 'Estudiante', [8, 11, 12], ['Inscrito', 'Comprador', 'Pagador']),
    ('cliente-corporativo', 'Cliente corporativo', [5, 11], []),
    ('comercial', 'Comercial', [6], []),
    ('docente', 'Docente', [9], ['Profesor']),
    ('equipo-tecnico', 'Equipo técnico', [], []),
    ('coordinador', 'Coordinador', [], []),
    ('contador', 'Contador', [], []),
]
MODULES = [
    ('venta', 'Venta del curso', [1, 2, 9, 12]),
    ('biblioteca', 'Biblioteca', [3, 4]),
    ('aulas', 'Aulas', [5, 6]),
    ('evaluaciones', 'Evaluaciones', [7, 8]),
    ('oferta', 'Oferta', [10]),
    ('cuenta', 'Cuenta', [11]),
]


class Connector:
    def __init__(self, api_client, slug, actor, allowed_tools=()):
        connector, _ = McpConnector.objects.get_or_create(slug=slug, defaults={'name': slug})
        connector.is_active = True
        connector.save(update_fields=['is_active'])
        credential = McpCredential.objects.create(
            connector=connector, actor=actor, label=uuid4().hex, allowed_tools=list(allowed_tools),
        )
        self.api_client = api_client
        self.slug = slug
        self.token = credential.generate_token()

    def rpc(self, method, params):
        response = self.api_client.post(f'/api/mcp/{self.slug}/', {
            'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params,
        }, format='json', HTTP_AUTHORIZATION=f'Bearer {self.token}')
        assert response.status_code == 200, response.data
        assert 'error' not in response.data, response.data.get('error')
        return response.data['result']

    def call(self, name, *, rejected=False, **arguments):
        result = self.rpc('tools/call', {'name': name, 'arguments': arguments})
        data = result['structuredContent']
        assert result['isError'] is rejected, data.get('error')
        return data

    def confirm(self, preview):
        return self.call('confirm_action', confirmation_id=preview['confirmation_id'])['result']


def _final_phase_markdown():
    rows = []
    for n in range(1, 13):
        module = next(name for _, name, indices in MODULES if n in indices)
        roles = ''.join(
            f'**Rol:** {"Profesor" if key == "docente" else name}\n'
            '**Qué puede hacer:** Consultar el curso\n'
            '**Qué puede ver:** Sus avances\n'
            for key, name, indices, _ in ROLES if n in indices
        )
        rows.append(
            f'### REQ-{n:03} — Consultar curso {n}\n'
            f'**Módulo:** {module} · **Prioridad:** Alta · **Alcance:** Avances\n'
            '**Descripción:** El usuario abre el curso.\n'
            f'{roles}**Resultado esperado:** Se muestran sus avances.\n'
        )
    return '\n'.join(rows) + '\n## Fuentes\nDocumento ficticio.'


@pytest.fixture
def project(api_client, monkeypatch):
    monkeypatch.setattr(McpEndpointThrottle, 'THROTTLE_RATES', {'mcp': '240/min'})
    c = build_authoring_context()
    c.admin.is_staff = True
    c.admin.save(update_fields=['is_staff'])
    c.commercial = Connector(api_client, 'commercial', c.admin)
    c.projects = Connector(api_client, 'projects', c.admin)
    c.scope_args = {'project_id': c.project.pk}
    c.evidence = source_document(c, 'Apruebo la guía de prueba.', title='Aprobación ficticia')
    c.proposals = []
    for n, count in enumerate((39, 25, 37, 35, 12), start=1):
        deliverable = Deliverable.objects.create(project=c.project, title=f'Alcance de prueba {n}',
                                                   uploaded_by=c.admin, category=Deliverable.CATEGORY_DOCUMENTS)
        proposal = BusinessProposal.objects.create(
            title=f'Fase ficticia {n}', client=c.client.profile, client_name='Academia ficticia',
            status=BusinessProposal.Status.ACCEPTED, deliverable=deliverable,
            requirements_discovery={'schema_version': 1, 'markdown': _final_phase_markdown() if n == 5 else markdown(count)},
        )
        c.proposals.append(proposal)
        if n <= 2:
            ProjectPhase.objects.create(project=c.project, business_proposal=proposal, order=n)
    c.document.source_proposal = c.proposals[0]
    c.document.save(update_fields=['source_proposal'])
    return c


def _manage(commercial, target, action, **data):
    current = commercial.call(GET_CATALOG, **target)
    preview = commercial.call(MANAGE, **target, action=action, if_match=current['categories_etag'],
                              request_id=uuid4().hex, **data)
    return commercial.confirm(preview)


def test_littigio_workflow_over_mcp(project):
    c = project
    commercial, projects = c.commercial, c.projects
    final = {'proposal_id': c.proposals[-1].pk}

    public = {tool['name']: tool['inputSchema'] for tool in commercial.rpc('tools/list', {})['tools']}
    for name in (GET_CATALOG, MANAGE, QUERY):
        assert public[name]['additionalProperties'] is False
        assert {'project_id', 'proposal_id'} <= public[name]['properties'].keys()
        assert not {'oneOf', 'anyOf', 'allOf'} & public[name].keys()
    for tool, arguments in [(GET_CATALOG, {}), (QUERY, {}),
                            (MANAGE, {'action': 'seed', 'if_match': 'preview', 'request_id': 'invalid-target'})]:
        for invalid_target in ({}, {**final, **c.scope_args}):
            result = commercial.call(tool, **arguments, **invalid_target, rejected=True)
            assert 'exactamente uno de project_id o proposal_id' in result['error']['message']

    local = commercial.call(QUERY, **final, page_size=100)
    assert all(row['phase_id'] is None and row['phase'] is None and row['stage_id'] is None
               for row in local['requirements'])
    for proposal in c.proposals[2:]:
        projects.call('add_project_commercial_phase', **c.scope_args, proposal_id=proposal.pk)
    assert commercial.call(GET_CATALOG, **c.scope_args)['categories'] == []
    preview = _manage(commercial, c.scope_args, 'seed', template='default')
    assert preview['requires_confirmation']
    assert commercial.call(GET_CATALOG, **final)['categories'] == []
    seeded = _manage(commercial, c.scope_args, 'seed', template='default', confirm=True)
    assert len(seeded['categories']) == 6

    entries = [
        {'key': 'roles', 'selection': 'multiple', 'derive_from': 'role_labels'},
        {'key': 'modulos', 'selection': 'single', 'derive_from': 'module_labels'},
        {'key': 'funcionalidades', 'derive_from': 'scope_items', 'client_visible': False},
        {'key': 'avances', 'category': 'funcionalidades', 'name': 'Avances'},
        *[{'key': key, 'category': 'roles', 'name': name, 'aliases': aliases} for key, name, _, aliases in ROLES],
        *[{'key': key, 'category': 'modulos', 'name': name} for key, name, _ in MODULES],
    ]
    _manage(commercial, final, 'upsert', entries=entries)
    edited = _manage(commercial, c.scope_args, 'upsert', entries=[
        {'key': 'docente', 'category': 'roles', 'name_es': 'Docente',
         'name_en': 'Teacher', 'description': 'Responsable del curso.'},
    ])
    assert commercial.call(GET_CATALOG, **c.scope_args) == commercial.call(GET_CATALOG, **final)
    teacher = next(option for axis in edited['categories'] if axis['key'] == 'roles'
                   for option in axis['subcategories'] if option['key'] == 'docente')
    assert (teacher['name_es'], teacher['name_en'], teacher['description']) == (
        'Docente', 'Teacher', 'Responsable del curso.',
    )

    for proposal in c.proposals:
        target = {'proposal_id': proposal.pk}
        before = commercial.call(DISCOVERY, **target, include_categories=False)
        suggestions = commercial.call('suggest_requirement_discovery_categories', **target)
        assert commercial.call(DISCOVERY, **target, include_categories=False) == before
        args = {**target, 'if_match': before['categories_etag'], 'request_id': uuid4().hex,
                'assignments': suggestions['assignments'], 'accept_suggestions': True, 'confirm': True}
        accepted = commercial.call(ASSIGN, **args)
        assert commercial.call(ASSIGN, **args)['categories_etag'] == accepted['categories_etag']
        after = commercial.call(DISCOVERY, **target, include_categories=False)
        assert before['document'] == after['document']
        assert before['categories_etag'] != after['categories_etag']
        assert before['text_locked'] == (proposal == c.proposals[0])
        assert accepted['document_review']['changes'][0]['type'] == 'metadata'

    locked_target = {'proposal_id': c.proposals[0].pk}
    locked = commercial.call(DISCOVERY, **locked_target, include_categories=False)
    forbidden = commercial.call('update_proposal_requirements_discovery', **locked_target,
                                revision=locked['document']['revision'], schema_version=1,
                                markdown=locked['document']['markdown'] + '\nFuente ficticia.', rejected=True)
    assert 'firmado' in forbidden['error']['message'].lower()

    loaded = commercial.call(DISCOVERY, **final, include_categories=False)
    axes = {axis['key']: axis for axis in loaded['category_tree']}
    assert {axis['count'] for axis in axes.values()} == {12}
    assert sorted((s['count'] for s in axes['roles']['children']), reverse=True) == [7, 4, 3, 2, 1, 1]
    assert sorted((s['count'] for s in axes['modulos']['children']), reverse=True) == [4, 2, 2, 2, 1, 1]
    assert all(row['categories'] for row in loaded['requirements'])
    assert axes['funcionalidades']['children'][0]['count'] == 12

    all_phases = commercial.call(QUERY, **c.scope_args, page_size=100)
    assert all_phases['count'] == 148
    assert sum(f['count'] for f in all_phases['facets']['phase_id']) == 148
    remaining = commercial.call(QUERY, **c.scope_args, page=2, page_size=100)
    rows = all_phases['requirements'] + remaining['requirements']
    assert max(Counter(row['id'] for row in rows).values()) == 5
    assert len({row['row_key'] for row in rows}) == 148
    assert all(row['phase_id'] and row['phase'] and row['stage_id'] is None for row in rows)

    chosen = labels(('roles', 'docente'), ('roles', 'estudiante'))
    union = commercial.call(QUERY, **final, subcategories=chosen, group_by='roles', client_preview=True)
    assert {row['id'] for row in union['requirements']} == {'REQ-008', 'REQ-009', 'REQ-011', 'REQ-012'}
    assert 'funcionalidades' not in {axis['key'] for axis in union['facets']['categories']}
    intersection = commercial.call(QUERY, **c.scope_args, phase_id=union['requirements'][0]['phase_id'],
                                   subcategories=chosen + labels(('modulos', 'venta')), group_by='roles')
    assert {row['id'] for row in intersection['requirements']} == {'REQ-009', 'REQ-012'}
    role_options = next(axis['subcategories'] for axis in intersection['facets']['categories'] if axis['key'] == 'roles')
    assert {option['count'] for option in role_options if option['key'] in ('docente', 'estudiante')} == {2}

    for mode in ('remove', 'add'):
        state = commercial.call(DISCOVERY, **final, include_categories=False)
        changed = commercial.call(ASSIGN, **final, if_match=state['categories_etag'], request_id=uuid4().hex,
                                  assignments=[{'req_id': 'REQ-009', 'mode': mode, 'categories': TEACHER}])
        assert changed['categories_etag'] != state['categories_etag']
    doc = commercial.call(DISCOVERY, **final, include_categories=False)['document']
    assert doc == loaded['document']
    annotated = doc['markdown'].replace('**Descripción:**', '**Categorías:** Roles › Profesor\n**Descripción:**', 1)
    valid = commercial.call('validate_requirements_discovery', **final, markdown=annotated)
    assert valid['valid'] and any(alias['key'] == 'docente' for alias in valid['aliases'])
    invalid = commercial.call('validate_requirements_discovery', **final, markdown=annotated.replace('Profesor', 'Rector', 1))
    assert not invalid['valid']
    assert any(d['rule'] == 'category_unknown' and d['line'] and d['example'] and d['suggestions']
               for d in invalid['diagnostics'])


    compound = doc['markdown'].replace(' · **Prioridad:**', ' · **Categorías:** Roles › Profesor · **Prioridad:**', 1)
    catalog = commercial.call(GET_CATALOG, **final)
    saved = commercial.call('update_proposal_requirements_discovery', **final, schema_version=2,
                            revision=doc['revision'], categories_etag=catalog['categories_etag'], markdown=compound)
    assert any(alias['key'] == 'docente' for alias in saved['aliases'])
    after = commercial.call(DISCOVERY, **final, include_categories=False)
    assert after['document'] == doc
    assert after['categories_etag'] != catalog['categories_etag']
    assert TEACHER[0] in after['requirements'][0]['categories']

    _delivery_workflow(c, final['proposal_id'], intersection['requirements'][0]['phase_id'])


def _delivery_workflow(c, proposal_id, phase_id):
    projects, target = c.projects, c.scope_args
    overview = projects.call('get_delivery_overview', **target)
    prepared = projects.call('create_delivery_guide_prompt', **target,
                             expected_version=overview['version'], request_id='prompt-littigio',
                             contract_id=c.contract.pk, sources=[{
                                 'discovery_proposal_id': proposal_id, 'role': 'reference',
                                 'applicability_note': 'Fase de prueba',
                             }])
    payload = guides_payload(prepared)
    payload['scopes'][0]['phases'][0]['commercial_phase_id'] = phase_id
    leaf = guide_leaf(payload)
    leaf.update(key='REQ-009', categories=TEACHER, discovery_ref={'proposal_id': proposal_id, 'req_id': 'REQ-009'})
    source = next(src for src in prepared['sources'] if src['origin'] == 'requirements_discovery')
    fragment = next(f for f in source['fragments'] if 'REQ-009' in f['text'])
    leaf['source_references'].append({'source_key': source['source_key'], 'locator': fragment['locator'], 'quote': 'REQ-009'})

    current = projects.call('get_delivery_overview', **target)
    expected = {'expected_version': current['version']}
    assert projects.call('preview_delivery_import', **target, **expected, payload=manual_payload(prepared))['valid']
    unknown = deepcopy(payload)
    guide_leaf(unknown)['categories'] = labels(('roles', 'rector'))
    rejected = projects.call('preview_delivery_import', **target, **expected, payload=unknown, rejected=True)
    assert 'rector' in str(rejected['error'])
    preview = projects.call('preview_delivery_import', **target, **expected, payload=payload)
    assert preview['valid'] and preview['classification'][0]['categories'] == TEACHER
    payload['categories_etag'] = preview['categories_etag']
    authorized = projects.call('apply_delivery_import', **target, **expected, payload=payload, request_id='import-littigio')
    imported = projects.confirm(authorized)
    phase = next(p for s in imported['scopes'] for p in s['phases'] if p['commercial_phase_id'] == phase_id)
    stage, = phase['stages']
    requirement, = stage['requirements']
    assert requirement['categories'] == TEACHER
    assert requirement['discovery_ref']['req_id'] == 'REQ-009'

    created = projects.call('create_delivery_requirement', **target, stage_id=stage['id'],
                            key='REQ-ADICIONAL', title='Consultar avances', guide=GUIDE,
                            expected_version=imported['version'], categories=TEACHER,
                            categories_etag=imported['categories_etag'], request_id='create-classified',
                            discovery_ref={'proposal_id': proposal_id, 'req_id': 'REQ-012'})
    additional = projects.call('get_delivery_requirement', **target, node_id=created['result']['id'])
    assert additional['node']['categories'] == TEACHER
    assert additional['node']['discovery_ref']['req_id'] == 'REQ-012'
    publish = projects.call('publish_delivery_stage', **target, stage_id=stage['id'],
                            expected_version=created['version'], request_id='publish-fixture')
    published = projects.confirm(publish)
    approval = projects.call('record_external_delivery_approval', **target, stage_id=stage['id'],
                             expected_version=published['version'], request_id='approve-fixture',
                             decisions=[{'requirement_id': requirement['id'], 'version': requirement['version'],
                                         'decision': 'approved', 'environment': 'DEV'}],
                             client_statement=True, evidence_message='Apruebo la guía de prueba.',
                             evidence_document_ids=[c.evidence.pk], original_reviewer='Cliente de prueba',
                             occurred_at=RECORDED_AT.isoformat(), evidence_channel='document',
                             external_reference='fixture-aprobacion-littigio')
    approved = projects.confirm(approval)
    node = {**target, 'node_id': requirement['id']}
    before = projects.call('get_delivery_requirement', **node)
    assert before['node']['review_status'] == 'approved'
    mutation = {**node, 'expected_version': approved['version'], 'request_id': 'classification-only',
                'categories': [], 'categories_etag': before['categories_etag']}
    after = projects.call('update_delivery_requirement', **mutation)
    assert after['version'] == approved['version']
    assert after['categories_etag'] != before['categories_etag']
    assert projects.call('update_delivery_requirement', **mutation) == after
    projects.call('update_delivery_requirement', **{**mutation, 'request_id': 'stale-classification'}, rejected=True)
    report = projects.call('get_delivery_requirement', **node)
    assert report['node'] == {**before['node'], 'categories': []}
    restored = projects.call('set_delivery_requirement_categories', **target, expected_version=after['version'],
                             if_match=after['categories_etag'], request_id='restore-classification',
                             assignments=[{'delivery_requirement_id': requirement['id'], 'mode': 'add', 'categories': TEACHER}])
    assert restored['categories_etag'] != after['categories_etag']
    reviewed = projects.call('get_delivery_requirement', **node)
    assert reviewed['node'] == before['node']

    client = Connector(projects.api_client, 'projects', c.client, allowed_tools=['query_delivery_requirements'])
    by_role = client.call('query_delivery_requirements', **target, group_by='roles', subcategories=TEACHER)
    by_stage = client.call('query_delivery_requirements', **target, stage_id=stage['id'])
    assert by_role['requirements'] == by_stage['requirements']
    accepted = next(row for row in by_role['requirements'] if row['key'] == 'REQ-009')
    assert accepted['review_status'] == 'approved' and accepted['expected_result'] == before['node']['guide']['expected_result']
