"""A project that changes hands does not take the previous client's papers with it."""
from decimal import Decimal
from types import SimpleNamespace

import pytest
from content.models import AccountingChangeLog, BusinessProposal, Document, ProposalDocument
from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.test import APIClient

from accounts.models import (
    ContractAmendment,
    Deliverable,
    DeliverableClientUpload,
    DeliverableFile,
    DeliverableVersion,
    DeliveryDocumentLink,
    HostingSubscription,
    Project,
    ProjectContract,
    ProjectPhase,
    UserProfile,
)
from accounts.services import appi_sources
from accounts.services import delivery_documents as documents
from accounts.services import delivery_workflow as delivery
from accounts.tests.delivery_authoring_helpers import pdf_bytes
from accounts.tests.delivery_helpers import build_delivery_context, publish
from accounts.tests.platform_media_helpers import KINDS
from accounts.tests.test_delivery_approval_sources import confirmed_file
from accounts.tests.test_delivery_documents import guide_document

pytestmark = pytest.mark.django_db

DOORS = ('detail', 'approved_file', 'commercial_pdf', 'technical_pdf', 'old_copy', 'module', 'module_data_model')
CONTRACT_TEXT = 'El pago inicial del cliente anterior es de 1000.'
PRICE = Decimal('12000000')


@pytest.fixture
def context():
    """Build the isolated project with real delivery users and documents."""
    return build_delivery_context()


@pytest.fixture
def package(context):
    """The client's proposal: its confirmed file, an old copy and a module of its technical document."""
    source = confirmed_file(context)
    copy = DeliverableFile.objects.create(
        deliverable=source.deliverable, title='Propuesta comercial', uploaded_by=context.admin,
        file=ContentFile(b'%PDF-copy', name='Propuesta_Comercial.pdf'),
    )
    module = Deliverable.objects.create(
        project=context.project, category=Deliverable.CATEGORY_DOCUMENTS, title='Módulo de pagos',
        description='Alcance del módulo.', uploaded_by=context.admin,
        source_proposal=source.proposal, source_epic_key='pagos', source_epic_title='Módulo de pagos',
    )
    return SimpleNamespace(source=source, copy=copy, module=module, proposal=source.proposal)


@pytest.fixture
def pdf_engines(monkeypatch):
    """Replace only the rendering; routes, access and records stay real."""
    monkeypatch.setattr('content.services.proposal_pdf_service.ProposalPdfService.generate',
                        lambda *args, **kwargs: b'%PDF-commercial')
    monkeypatch.setattr('content.services.technical_document_pdf.generate_technical_document_pdf',
                        lambda *args, **kwargs: b'%PDF-technical')


def other_client(username='new-owner'):
    user = User.objects.create_user(username, f'{username}@example.test', 'test-password')
    UserProfile.objects.create(user=user, role='client', is_onboarded=True, email_verified=True)
    return user


def hand_over(context):
    """Leave the project as a transfer made before today's guards left it."""
    user = other_client()
    Project.objects.filter(pk=context.project.pk).update(client=user)
    return user


def read(user, url):
    client = APIClient()
    client.force_authenticate(user)
    return client.get(url)


def door_url(package, door):
    project = f'/api/accounts/projects/{package.source.project_id}'
    deliverable = f'{project}/deliverables/{package.source.deliverable_id}'
    module = f'{project}/deliverables/{package.module.pk}'
    return {
        'detail': f'{deliverable}/',
        'approved_file': f'{project}/approval-files/{package.source.pk}/',
        'commercial_pdf': f'{deliverable}/download/commercial-proposal-pdf/',
        'technical_pdf': f'{deliverable}/download/technical-document-pdf/',
        'old_copy': f'{deliverable}/files/attachment/?file_id={package.copy.pk}',
        'module': f'{module}/',
        'module_data_model': f'{module}/data-model-entities/',
    }[door]


@pytest.mark.parametrize('door', DOORS)
def test_new_client_cannot_open_the_previous_clients_proposal(context, package, pdf_engines, door):
    """Falla si el cliente nuevo de un proyecto ve o baja la propuesta del anterior."""
    new_client = hand_over(context)

    response = read(new_client, door_url(package, door))

    assert response.status_code == 404


@pytest.mark.parametrize('door', DOORS)
def test_own_client_keeps_every_door(context, package, pdf_engines, door):
    """Falla si la comparación le quita a un cliente su propia propuesta."""
    response = read(context.client, door_url(package, door))

    assert response.status_code == 200


@pytest.mark.parametrize('door', DOORS)
def test_team_keeps_every_door_after_the_handover(context, package, pdf_engines, door):
    """Falla si el equipo deja de ver una propuesta porque su proyecto cambió de cliente."""
    hand_over(context)

    response = read(context.admin, door_url(package, door))

    assert response.status_code == 200


@pytest.mark.parametrize('scope', ['project', 'every_project'])
def test_lists_omit_the_previous_clients_proposal(context, package, scope):
    """Falla si la propuesta del anterior, o un módulo suyo, aparece en una lista del cliente nuevo."""
    url = {'project': f'/api/accounts/projects/{context.project.pk}/deliverables/',
           'every_project': '/api/accounts/deliverables/'}[scope]
    new_client = hand_over(context)

    response = read(new_client, url)

    assert response.status_code == 200
    assert response.json() == []


def test_proposal_without_a_linked_client_stays_readable(context, package, pdf_engines):
    """Falla si un proyecto creado desde una propuesta sin cliente vinculado pierde sus documentos."""
    BusinessProposal.objects.filter(pk=package.proposal.pk).update(client=None)

    listed = read(context.client, f'/api/accounts/projects/{context.project.pk}/deliverables/')
    download = read(context.client, door_url(package, 'commercial_pdf'))

    assert {row['id'] for row in listed.json()} == {package.source.deliverable_id, package.module.pk}
    assert download.status_code == 200


def contract_from_document(context):
    return context.contract


def contract_from_proposal_pdf(context):
    proposal = BusinessProposal.objects.create(
        title='Acuerdo comercial', client_name='Cliente', client=context.client.profile,
    )
    ProjectPhase.objects.create(project=context.project, business_proposal=proposal, order=1)
    source = ProposalDocument.objects.create(
        proposal=proposal, title='PDF comercial', document_type='contract',
        file=ContentFile(pdf_bytes(CONTRACT_TEXT), name='commercial.pdf'),
    )
    return ProjectContract.objects.create(
        project=context.project, key='comercial', title='Contrato comercial',
        proposal_document=source, client_visible=True,
    )


def contract_from_approved_file(context):
    return ProjectContract.objects.create(
        project=context.project, key='aprobado', title='Contrato aprobado',
        approval_file=confirmed_file(context), client_visible=True,
    )


@pytest.mark.parametrize('builder', [contract_from_document, contract_from_proposal_pdf])
def test_new_client_cannot_read_the_previous_clients_contract(context, builder):
    """Falla si un contrato visible entrega al cliente nuevo el documento del anterior."""
    contract = builder(context)
    new_client = hand_over(context)

    with pytest.raises(NotFound):
        documents.contract_pdf(context.project.pk, new_client, 'contracts', contract.pk)


@pytest.mark.parametrize('builder', [contract_from_document, contract_from_proposal_pdf])
def test_own_client_keeps_reading_an_unsigned_contract(context, builder):
    """Falla si la comparación le quita a un cliente su propio contrato."""
    contract = builder(context)

    body, _title = documents.contract_pdf(context.project.pk, context.client, 'contracts', contract.pk)

    assert body.startswith(b'%PDF-')


def test_an_amendment_stays_with_its_own_client(context):
    """Falla si un otrosí llega al cliente nuevo, o si su propio cliente deja de leerlo."""
    contract = contract_from_proposal_pdf(context)
    amendment = ContractAmendment.objects.create(
        contract=contract, key='ampliacion', title='Otrosí comercial',
        proposal_document=contract.proposal_document, client_visible=True,
    )
    body, _title = documents.contract_pdf(context.project.pk, context.client, 'amendments', amendment.pk)
    new_client = hand_over(context)

    with pytest.raises(NotFound):
        documents.contract_pdf(context.project.pk, new_client, 'amendments', amendment.pk)

    assert body.startswith(b'%PDF-')


def test_new_client_cannot_read_a_contract_from_the_approved_package(context):
    """Falla si un contrato sacado del paquete aprobado se entrega sin comparar el cliente."""
    contract = contract_from_approved_file(context)
    new_client = hand_over(context)

    with pytest.raises(ValidationError) as rejected:
        documents.contract_pdf(context.project.pk, new_client, 'contracts', contract.pk)

    assert rejected.value.detail['code'] == 'document_context'


@pytest.mark.parametrize('builder', [
    contract_from_document, contract_from_proposal_pdf, contract_from_approved_file,
])
def test_delivery_screen_offers_nothing_for_the_previous_clients_contract(context, builder):
    """Falla si la pantalla de entregas ofrece bajar o firmar el contrato del cliente anterior."""
    contract = builder(context)
    new_client = hand_over(context)

    workspace = delivery.overview(context.project.pk, new_client)

    row = next(item for item in workspace['contracts'] if item['id'] == contract.pk)
    assert (row['pdf_url'], row['source_download_url'], row['document_uuid']) == (None, None, None)


@pytest.fixture
def shared_document(context):
    """A document of the current client, shown at the project level of the delivery."""
    return DeliveryDocumentLink.objects.create(
        project=context.project, document=guide_document(context), level='project', created_by=context.admin,
    )


def test_new_client_cannot_open_a_document_linked_for_the_previous_one(context, shared_document):
    """Falla si un documento enganchado a la entrega pasa a la vista del cliente nuevo."""
    new_client = hand_over(context)

    listed = documents.list_documents(context.project.pk, new_client)
    with pytest.raises(NotFound):
        documents.document_pdf(context.project.pk, new_client, shared_document.pk)

    assert listed == {'documents': []}


@pytest.fixture
def stage_document(context):
    """A guide linked to a stage that is not published yet."""
    return DeliveryDocumentLink.objects.create(
        project=context.project, document=guide_document(context), level='stage',
        stage=context.stage, created_by=context.admin,
    )


def test_published_document_stays_with_the_client_who_received_it(context, stage_document):
    """Falla si pasar el documento a otra ficha le quita a su cliente una entrega ya publicada."""
    publish(context)
    Document.objects.filter(pk=stage_document.document_id).update(client_user=other_client())

    body, title = documents.document_pdf(context.project.pk, context.client, stage_document.pk)

    assert body.startswith(b'%PDF-')
    assert title == 'Guía original'


def test_publishing_refuses_a_document_of_another_client(context, stage_document):
    """Falla si publicar una etapa le entrega a su cliente un documento que es de otro."""
    Document.objects.filter(pk=stage_document.document_id).update(client_user=other_client())

    with pytest.raises(ValidationError, match='es de otro cliente'):
        publish(context)

    assert not context.stage.publications.exists()


def test_assistant_does_not_quote_the_previous_clients_contract(context):
    """Falla si el asistente responde al cliente nuevo con el contrato de la propuesta del anterior."""
    contract = contract_from_proposal_pdf(context)
    new_client = hand_over(context)

    result = appi_sources.snapshot(
        new_client, context.project.pk,
        {'scenario': 'contract_clause', 'topic': 'payments', 'entity_id': f'contract:{contract.pk}'}, 'es',
    )

    assert result['basis']['fragments'] == [{'id': f'contract:{contract.pk}', 'fingerprint': 'unavailable'}]
    assert CONTRACT_TEXT not in '\n'.join(fact['text'] for fact in result['facts'])


def test_assistant_does_not_list_the_previous_clients_proposal(context, package):
    """Falla si el asistente le nombra al cliente nuevo la entrega con la propuesta del anterior."""
    new_client = hand_over(context)

    result = appi_sources.snapshot(
        new_client, context.project.pk, {'scenario': 'deliverables', 'topic': 'general'}, 'es',
    )

    assert result['candidates'] == []


def send(user, url, data):
    client = APIClient()
    client.force_authenticate(user)
    return client.post(url, data, format='json')


@pytest.fixture
def staff():
    """A team member who works in the platform and in the panel."""
    user = User.objects.create_user('panel-admin', 'panel@example.test', 'test-password', is_staff=True)
    UserProfile.objects.create(user=user, role='admin', is_onboarded=True, email_verified=True)
    return user


@pytest.fixture
def started(staff):
    """A project the team started for its first client, from a proposal nobody approved yet."""
    first = other_client('first-owner')
    proposal = BusinessProposal.objects.create(
        title='Sitio web', client=first.profile, client_name='Primer cliente', client_email=first.email, status='sent',
        total_investment=PRICE,
    )
    project_id = send(staff, '/api/accounts/projects/', {
        'name': 'Sitio web', 'client_id': first.pk, 'proposal_id': proposal.pk,
    }).json()['id']
    # A proposal with an investment section also leaves its hosting prices written on the project.
    Project.objects.filter(pk=project_id).update(hosting_tiers=[{'frequency': 'semiannual', 'billing_amount': 1920000}])
    proposal.refresh_from_db()
    return SimpleNamespace(
        first=first, proposal=proposal, change_url=f'/api/projects/{project_id}/change-client/',
        project_url=f'/api/accounts/projects/{project_id}/',
        pdf_url=f'/api/accounts/projects/{project_id}/deliverables/{proposal.deliverable_id}'
                '/download/commercial-proposal-pdf/',
    )


def change_client(staff, started, new_client, mode):
    """The two steps of the panel: read the impact, then confirm it."""
    target = new_client.profile.pk
    impact = read(staff, f'{started.change_url}preview/?client_profile_id={target}').json()
    return send(staff, started.change_url, {
        'client_profile_id': target, 'mode': mode, 'expected_impact_hash': impact['impact_hash'],
    })


def test_a_wrong_client_is_corrected_together_with_the_proposal(started, staff, pdf_engines):
    """Falla si, al corregir un cliente mal puesto, el correcto no ve su propuesta o el anterior la conserva."""
    right = other_client('right-owner')

    changed = change_client(staff, started, right, 'move')

    assert changed.status_code == 200
    assert read(right, started.pdf_url).content == b'%PDF-commercial'
    assert [row['id'] for row in read(right, '/api/accounts/deliverables/').json()] == [started.proposal.deliverable_id]
    assert read(started.first, started.pdf_url).status_code == 403
    assert read(started.first, '/api/accounts/deliverables/').json() == []
    started.proposal.refresh_from_db()
    assert started.proposal.client_id == right.profile.pk


@pytest.mark.parametrize('linked', [True, False])
def test_a_project_passed_to_someone_else_leaves_the_proposal_behind(started, staff, pdf_engines, linked):
    """Falla si quien recibe el proyecto ve la propuesta del anterior, o si el anterior la pierde."""
    BusinessProposal.objects.filter(pk=started.proposal.pk).update(client=started.first.profile if linked else None)
    receiver = other_client('next-owner')

    changed = change_client(staff, started, receiver, 'detach')

    assert changed.status_code == 200
    assert read(receiver, started.pdf_url).status_code == 404
    assert read(receiver, '/api/accounts/deliverables/').json() == []
    assert APIClient().get(f'/api/proposals/{started.proposal.uuid}/').json()['client_name'] == 'Primer cliente'
    started.proposal.refresh_from_db()
    assert started.proposal.client_id == started.first.profile.pk


@pytest.fixture
def shared(started, staff):
    """A resource shared by hand with the first client, holding the 4 kinds of file the platform hands out."""
    def pdf(kind):
        return ContentFile(f'%PDF-{kind}'.encode(), name=f'{kind}.pdf')

    resource = Deliverable.objects.create(
        project=Project.objects.get(client=started.first), title='Contrato firmado', category='contract',
        uploaded_by=staff, file=pdf('current'),
    )
    files = {
        'version': DeliverableVersion.objects.create(
            deliverable=resource, version_number=1, uploaded_by=staff, file=pdf('version')),
        'attachment': DeliverableFile.objects.create(deliverable=resource, uploaded_by=staff, file=pdf('attachment')),
        'client_upload': DeliverableClientUpload.objects.create(
            deliverable=resource, uploaded_by=started.first, file=pdf('client_upload')),
    }
    base = f'{started.project_url}deliverables/{resource.pk}/files'
    return {'current': f'{base}/current/', **{kind: f'{base}/{kind}/?file_id={row.pk}' for kind, row in files.items()}}


@pytest.mark.parametrize('kind', KINDS)
def test_the_receiver_opens_none_of_the_files_shared_with_the_previous_client(started, staff, shared, kind):
    """Falla si quien recibe el proyecto encuentra un archivo del anterior, o si el equipo deja de abrirlo."""
    receiver = other_client('next-owner')

    changed = change_client(staff, started, receiver, 'detach')

    assert changed.json()['archived_resources'] == 1
    assert read(receiver, shared[kind]).status_code == 404
    assert read(receiver, '/api/accounts/deliverables/').json() == []
    assert read(staff, shared[kind]).status_code == 200


@pytest.mark.parametrize('kind', KINDS)
def test_the_right_client_keeps_the_files_of_the_project(started, staff, shared, kind):
    """Falla si corregir un cliente mal puesto le quita al correcto un archivo de su proyecto."""
    right = other_client('right-owner')

    changed = change_client(staff, started, right, 'move')

    assert changed.json()['archived_resources'] == 0
    assert read(right, shared[kind]).status_code == 200


def test_a_file_the_client_left_inside_the_proposal_stays_with_it(started, staff):
    """Falla si quien recibe el proyecto baja lo que el anterior subió dentro de su propuesta."""
    upload = DeliverableClientUpload.objects.create(
        deliverable=started.proposal.deliverable, uploaded_by=started.first,
        file=ContentFile(b'%PDF-client', name='notas.pdf'),
    )
    url = (f'{started.project_url}deliverables/{started.proposal.deliverable_id}'
           f'/files/client_upload/?file_id={upload.pk}')
    receiver = other_client('next-owner')

    change_client(staff, started, receiver, 'detach')

    assert read(receiver, url).status_code == 404
    assert read(staff, url).status_code == 200


def test_a_file_uploaded_after_the_review_has_to_be_reviewed(started, staff):
    """Falla si el proyecto pasa a otro con un archivo que el equipo no vio en la vista previa."""
    target = other_client('next-owner').profile.pk
    reviewed = read(staff, f'{started.change_url}preview/?client_profile_id={target}').json()
    portal = APIClient()
    portal.force_authenticate(started.first)
    uploaded = portal.post(f'{started.project_url}deliverables/', {
        'title': 'Notas', 'category': 'other',
        'file': SimpleUploadedFile('notas.pdf', b'%PDF-1.4', content_type='application/pdf'),
    }, format='multipart')

    changed = send(staff, started.change_url, {
        'client_profile_id': target, 'mode': 'detach', 'expected_impact_hash': reviewed['impact_hash'],
    })

    assert uploaded.status_code == 201
    assert (changed.status_code, changed.json()['code']) == (409, 'records_changed')
    assert Project.objects.filter(client=started.first).exists()
    assert Deliverable.objects.filter(title='Notas', is_archived=False).exists()


def shown_project(user, started, screen):
    """The project as the list, or its own page, shows it to someone."""
    if screen == 'list':
        return read(user, '/api/accounts/projects/').json()[0]
    return read(user, started.project_url).json()


@pytest.mark.parametrize('screen', ['list', 'detail'])
def test_the_receiver_does_not_see_what_the_previous_proposal_costs(started, staff, screen):
    """Falla si quien recibe el proyecto ve el valor o el título de la propuesta del anterior."""
    receiver = other_client('next-owner')
    change_client(staff, started, receiver, 'detach')

    shown = shown_project(receiver, started, screen)

    assert shown['proposal_id'] is None
    assert shown['proposal_title'] is None
    assert Decimal(str(shown['phases_total_amount'])) == 0


@pytest.mark.parametrize('screen', ['list', 'detail'])
def test_the_team_keeps_the_price_of_a_proposal_left_behind(started, staff, screen):
    """Falla si el equipo deja de ver una propuesta y su valor porque el proyecto pasó a otro cliente."""
    change_client(staff, started, other_client('next-owner'), 'detach')

    shown = shown_project(staff, started, screen)

    assert shown['proposal_title'] == 'Sitio web'
    assert Decimal(str(shown['phases_total_amount'])) == PRICE
    assert [phase['proposal']['id'] for phase in read(staff, f'{started.project_url}phases/').json()] == [
        started.proposal.pk,
    ]


@pytest.mark.parametrize('screen', ['list', 'detail'])
def test_the_right_client_sees_the_price_that_came_with_the_project(started, staff, screen):
    """Falla si la comparación le tapa a un cliente el valor de su propia propuesta."""
    right = other_client('right-owner')
    change_client(staff, started, right, 'move')

    shown = shown_project(right, started, screen)

    assert shown['proposal_title'] == 'Sitio web'
    assert Decimal(str(shown['phases_total_amount'])) == PRICE


def test_the_receiver_gets_no_hosting_plan_from_the_previous_proposal(started, staff):
    """Falla si quien recibe el proyecto ve o activa un plan con el precio de la propuesta del anterior."""
    receiver = other_client('next-owner')
    change_client(staff, started, receiver, 'detach')

    activated = send(receiver, f'{started.project_url}subscription/', {'plan': 'semiannual'})

    assert read(receiver, f'{started.project_url}phases/').json() == []
    assert read(receiver, started.project_url).json()['hosting_tiers'] == []
    assert activated.status_code == 400
    assert not HostingSubscription.objects.exists()


@pytest.mark.parametrize('mode', ['move', 'detach'])
def test_an_approved_proposal_holds_the_project_with_its_client(started, staff, mode):
    """Falla si un proyecto con propuesta aprobada cambia de cliente, o si el suyo deja de bajar lo aprobado."""
    project = Project.objects.get(client=started.first)
    approved = confirmed_file(SimpleNamespace(admin=staff, client=started.first, project=project))
    file_url = f'/api/accounts/projects/{project.pk}/approval-files/{approved.pk}/'
    other = other_client('other-owner')

    changed = change_client(staff, started, other, mode)

    assert changed.status_code == 400
    assert 'fusiónalas' in changed.json()['detail']
    assert 'vuelve a aprobar la propuesta' in changed.json()['detail']
    assert read(started.first, file_url).status_code == 200
    assert read(other, file_url).status_code == 403


def release(proposal):
    """Take out the phase, which is what keeps a proposal from being deleted."""
    ProjectPhase.objects.filter(business_proposal=proposal).delete()


def delete_in_the_panel(staff, proposal):
    client = APIClient()
    client.force_authenticate(staff)
    client.delete(f'/api/proposals/{proposal.pk}/delete/')


def delete_in_a_batch(staff, proposal):
    send(staff, '/api/proposals/bulk-action/', {'ids': [proposal.pk], 'action': 'delete'})


def delete_anywhere_else(staff, proposal):
    """What the assistant and Django Admin end up doing."""
    BusinessProposal.objects.get(pk=proposal.pk).delete()


@pytest.mark.parametrize('delete', [delete_in_the_panel, delete_in_a_batch, delete_anywhere_else])
def test_deleting_a_proposal_left_behind_shows_nothing_of_it_to_the_receiver(started, staff, delete):
    """Falla si, al borrar la propuesta del anterior, quien recibió el proyecto ve sus archivos o su precio."""
    receiver = other_client('next-owner')
    change_client(staff, started, receiver, 'detach')
    release(started.proposal)

    delete(staff, started.proposal)

    assert not BusinessProposal.objects.filter(pk=started.proposal.pk).exists()
    assert read(receiver, '/api/accounts/deliverables/').json() == []
    assert read(receiver, started.project_url).json()['hosting_tiers'] == []
    assert read(staff, f'{started.project_url}deliverables/{started.proposal.deliverable_id}/').status_code == 200


def test_the_project_keeps_who_deleted_the_proposal_and_what_went_with_it(started, staff):
    """Falla si la bitácora no dice quién borró la propuesta ni qué dejó de estar en el proyecto."""
    change_client(staff, started, other_client('next-owner'), 'detach')
    module = Deliverable.objects.create(
        project=Project.objects.get(name='Sitio web'), title='Módulo de pagos', category='documents',
        uploaded_by=staff, source_proposal=started.proposal, source_epic_key='pagos',
    )
    release(started.proposal)

    delete_in_the_panel(staff, started.proposal)

    row = AccountingChangeLog.objects.filter(entity_type=AccountingChangeLog.EntityType.PROJECT).latest('pk')
    archived = {started.proposal.deliverable_id, module.pk}
    assert row.actor_id == staff.pk
    assert {change['field'] for change in row.changes} == {f'resource_{pk}' for pk in archived} | {'hosting_tiers'}
    assert set(Deliverable.objects.filter(is_archived=True).values_list('pk', flat=True)) == archived


def test_deleting_a_proposal_takes_nothing_from_its_own_client(started, staff):
    """Falla si borrar una propuesta le quita a su propio cliente el recurso o el precio del proyecto."""
    release(started.proposal)

    delete_in_the_panel(staff, started.proposal)

    assert not BusinessProposal.objects.filter(pk=started.proposal.pk).exists()
    assert [row['id'] for row in read(started.first, '/api/accounts/deliverables/').json()] == [
        started.proposal.deliverable_id,
    ]
    assert read(started.first, started.project_url).json()['hosting_tiers'] != []


def test_a_proposal_that_cannot_be_deleted_changes_nothing(started, staff):
    """Falla si un borrado rechazado archiva igual el recurso o quita el precio."""
    change_client(staff, started, other_client('next-owner'), 'detach')

    delete_in_the_panel(staff, started.proposal)

    assert BusinessProposal.objects.filter(pk=started.proposal.pk).exists()
    assert Deliverable.objects.get(pk=started.proposal.deliverable_id).is_archived is False
    assert Project.objects.get(name='Sitio web').hosting_tiers != []
