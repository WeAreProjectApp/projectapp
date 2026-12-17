"""Private discovery, cited draft imports and optional labels."""
import pytest
from rest_framework.exceptions import ValidationError

from accounts.models import DiscoveryReference, ProjectPhase
from accounts.services import delivery_workflow as delivery, requirement_categories as cat
from accounts.services.delivery_access import DeliveryConflict
from accounts.tests.delivery_authoring_helpers import build_authoring_context, guide_leaf, guides_payload
from accounts.tests.delivery_helpers import prepare_prompt, version
from accounts.tests.requirement_category_helpers import classify, discovery, labels, setup

pytestmark = pytest.mark.django_db


@pytest.fixture
def cited():
    c = build_authoring_context()
    proposal = discovery()
    c.phase_link = ProjectPhase.objects.create(project=c.project, business_proposal=proposal, order=1)
    setup(c.admin, {'project': c.project})
    classify(c.admin, {'proposal': proposal}, 'REQ-009', labels(('roles', 'docente')))
    c.prepared = prepare_prompt(c, sources=[{
        'discovery_proposal_id': proposal.pk, 'role': 'reference', 'applicability_note': 'Curso publicado',
    }])
    c.payload = guides_payload(c.prepared)
    c.payload['scopes'][0]['phases'][0]['commercial_phase_id'] = c.phase_link.pk
    c.leaf = guide_leaf(c.payload)
    c.leaf['discovery_ref'] = {'proposal_id': proposal.pk, 'req_id': 'REQ-009'}
    source = next(s for s in c.prepared['sources'] if s['origin'] == 'requirements_discovery')
    fragment = next(f for f in source['fragments'] if 'REQ-009' in f['text'])
    c.leaf['source_references'].append({'source_key': source['source_key'], 'locator': fragment['locator'], 'quote': 'REQ-009'})
    return c


def run(c, *, apply=False):
    return delivery.import_payload(c.project.pk, c.admin, c.payload, version(c), apply=apply, request_id='import-courses')


# La previa no debe crear vínculos ni importar estados editoriales.
def test_cited_draft_inherits_assignment(cited):
    preview = run(cited)
    assert preview['classification'][0]['categories'] == labels(('roles', 'docente'))
    assert not DiscoveryReference.objects.exists()
    cited.payload['categories_etag'] = preview['categories_etag']
    run(cited, apply=True)
    reference = DiscoveryReference.objects.get()
    assert (reference.req_id, reference.requirement.stage.editorial_status) == ('REQ-009', 'draft')
    assert cat.Assignment.objects.get(delivery_requirement=reference.requirement).source == 'import'


# Las claves desconocidas se reportan sin crear opciones nuevas.
def test_preview_rejects_unknown_key(cited):
    cited.leaf['categories'] = labels(('roles', 'rector'))
    with pytest.raises(ValidationError, match='rector'):
        run(cited)
    assert not cat.Subcategory.objects.filter(key='rector').exists()


# El contexto de otro REQ no acredita la referencia elegida.
def test_discovery_reference_requires_exact_quote(cited):
    cited.leaf['discovery_ref']['req_id'] = 'REQ-010'
    with pytest.raises(ValidationError, match='cita del REQ'):
        run(cited)


# Un catálogo cambiado impide crear borradores desde una previa anterior.
def test_import_requires_current_category_tag(cited):
    cited.payload['categories_etag'] = 'a' * 64
    with pytest.raises(DeliveryConflict):
        run(cited, apply=True)
    assert not DiscoveryReference.objects.exists()


# La selección de una propuesta ajena no debe capturar su cuerpo.
def test_prompt_rejects_unlinked_source():
    ctx = build_authoring_context()
    with pytest.raises(ValidationError, match='levantamiento'):
        prepare_prompt(ctx, sources=[{'discovery_proposal_id': discovery().pk, 'role': 'reference',
                                      'applicability_note': 'Fase no vinculada'}])
