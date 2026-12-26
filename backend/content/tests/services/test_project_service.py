"""The change-client cascade: preview buckets, the two apply modes, and the
hard-delete blockers.

The rules pinned here preserve financial history before any client cascade:
projects with issued or classified accounts, or hosting history, stay with
their owner. Projects without that history still move their incomes, drafts,
folders, and liquid children through the established audited flow.
"""
from decimal import Decimal

import pytest
from accounts.models import (
    Deliverable,
    DeliverableClientUpload,
    DeliverableFile,
    DeliverableVersion,
    Project,
    ProjectPhase,
)
from accounts.services import archive
from django.core.files.base import ContentFile
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from content.models import (
    AccountingChangeLog,
    BusinessProposal,
    CommunicationThread,
    Document,
    DocumentCollectionAccount,
    DocumentFolder,
    HostingRecord,
    IncomeRecord,
    ProposalSection,
)
from content.services import project_service
from content.services.document_type_utils import (
    get_collection_account_document_type,
)

pytestmark = pytest.mark.django_db

EntityType = AccountingChangeLog.EntityType


def make_project(profile, name='Vastago'):
    return Project.objects.create(name=name, client=profile.user)


def make_hosting(profile, project, **overrides):
    fields = {
        'client': profile,
        'project': project,
        'client_name': 'Ana - Vastago',
        'client_email': 'vieja@example.com',
        'monthly_value': Decimal('120000.00'),
    }
    fields.update(overrides)
    return HostingRecord.objects.create(**fields)


def make_income(profile, project, **overrides):
    fields = {
        'concept': 'Vastago - Fase 1',
        'kind': IncomeRecord.Kind.EXPECTED,
        'period_date': '2026-07-01',
        'total_amount': Decimal('1000000.00'),
        'gustavo_amount': Decimal('500000.00'),
        'carlos_amount': Decimal('500000.00'),
        'client': profile,
        'project': project,
    }
    fields.update(overrides)
    return IncomeRecord.objects.create(**fields)


def make_cuenta(project, *, status, income=None, title='CC Vastago'):
    document = Document.objects.create(
        title=title,
        document_type=get_collection_account_document_type(),
        commercial_status=status,
        project=project,
        client_user=project.client,
        income_record=income,
    )
    DocumentCollectionAccount.objects.create(
        document=document, customer_name='Cliente Viejo',
    )
    return document


def make_proposal(profile, project, actor, *, link='phase', title='Sitio web'):
    """A proposal joined to the project by one of its three real links."""
    proposal = BusinessProposal.objects.create(
        title=title, client=profile, status='sent', client_name='Contacto anterior',
        client_phone='111', client_email='anterior@example.com',
    )
    if link == 'phase':
        ProjectPhase.objects.create(project=project, business_proposal=proposal, order=1)
    elif link == 'deliverable':
        proposal.deliverable = Deliverable.objects.create(project=project, title=title, uploaded_by=actor)
        proposal.save(update_fields=['deliverable'])
    else:
        Deliverable.objects.create(
            project=project, title='Módulo', uploaded_by=actor, source_proposal=proposal, source_epic_key='modulo',
        )
    return proposal


def pdf():
    return ContentFile(b'%PDF-resource', name='recurso.pdf')


def make_resource(project, actor, title='Contrato firmado', category=Deliverable.CATEGORY_CONTRACT):
    """A file somebody shared by hand. The platform stores it as the first version too."""
    resource = Deliverable.objects.create(
        project=project, title=title, category=category, uploaded_by=actor, file=pdf(),
    )
    DeliverableVersion.objects.create(deliverable=resource, version_number=1, uploaded_by=actor, file=pdf())
    return resource


def add_file(resource, kind, actor):
    """One more file for the client to open, of one of the kinds a project holds."""
    if kind == 'resource':
        make_resource(resource.project, actor, title='Diseños', category=Deliverable.CATEGORY_DESIGNS)
    elif kind == 'version':
        DeliverableVersion.objects.create(deliverable=resource, version_number=2, uploaded_by=actor, file=pdf())
    elif kind == 'attachment':
        DeliverableFile.objects.create(
            deliverable=resource, category=Deliverable.CATEGORY_AMENDMENT, uploaded_by=actor, file=pdf(),
        )
    else:
        DeliverableClientUpload.objects.create(deliverable=resource, uploaded_by=resource.project.client, file=pdf())


def audit_rows(entity_type, object_id):
    return AccountingChangeLog.objects.filter(
        entity_type=entity_type, object_id=object_id,
    )


class TestPreview:
    def test_buckets_split_movable_blocked_clientless_and_documents(
        self, superuser, make_client_profile,
    ):
        old = make_client_profile()
        new = make_client_profile()
        project = make_project(old)
        movable_hosting = make_hosting(old, project)
        movable_income = make_income(old, project)
        blocked_income = make_income(old, project, concept='Con cuenta')
        make_cuenta(
            project, status=Document.CommercialStatus.DRAFT,
            income=blocked_income, title='Draft de ingreso',
        )
        loose_income = make_income(None, project, concept='Sin cliente')
        following_draft = make_cuenta(
            project, status=Document.CommercialStatus.DRAFT,
            title='Draft de hosting',
        )
        issued = make_cuenta(
            project, status=Document.CommercialStatus.ISSUED, title='Emitida',
        )

        preview = project_service.change_client_preview(project, new)

        assert [row['id'] for row in preview['hostings_move']] == [
            movable_hosting.pk,
        ]
        assert [row['id'] for row in preview['incomes_move']] == [
            movable_income.pk,
        ]
        assert [row['id'] for row in preview['incomes_blocked']] == [
            blocked_income.pk,
        ]
        assert [row['id'] for row in preview['clientless']] == [loose_income.pk]
        assert {row['id'] for row in preview['draft_accounts']} >= {
            following_draft.pk,
        }
        assert [row['id'] for row in preview['issued_accounts']] == [issued.pk]
        # The staleness token covers EVERY linked record, bucket-independent.
        assert set(preview['income_ids']) == {
            movable_income.pk, blocked_income.pk, loose_income.pk,
        }
        assert preview['hosting_ids'] == [movable_hosting.pk]

    def test_a_cancelled_cuenta_does_not_block_its_income(
        self, superuser, make_client_profile,
    ):
        old = make_client_profile()
        new = make_client_profile()
        project = make_project(old)
        income = make_income(old, project)
        make_cuenta(
            project, status=Document.CommercialStatus.CANCELLED, income=income,
        )

        preview = project_service.change_client_preview(project, new)

        assert [row['id'] for row in preview['incomes_move']] == [income.pk]
        assert preview['incomes_blocked'] == []

    @pytest.mark.parametrize('link', ['phase', 'deliverable', 'module'])
    def test_names_the_current_clients_proposals_and_their_fate(
        self, superuser, make_client_profile, link,
    ):
        """Falla si la vista previa calla una propuesta del cliente actual, o promete mover la de un tercero."""
        old = make_client_profile()
        project = make_project(old)
        own = make_proposal(old, project, superuser, link=link)
        make_proposal(make_client_profile(), project, superuser, link=link, title='De un tercero')

        preview = project_service.change_client_preview(project, make_client_profile())

        assert preview['proposals'] == [{'id': own.pk, 'title': 'Sitio web'}]
        assert preview['planned']['move']['records']['proposals_move'] == [own.pk]
        assert preview['planned']['move']['records']['proposals_keep'] == []
        assert preview['planned']['detach']['records']['proposals_move'] == []
        assert preview['planned']['detach']['records']['proposals_keep'] == [own.pk]

    def test_a_proposal_linked_after_the_preview_changes_the_hash(
        self, superuser, make_client_profile,
    ):
        """Falla si se puede confirmar un cambio sin haber visto una propuesta recién unida."""
        old = make_client_profile()
        new = make_client_profile()
        project = make_project(old)
        before = project_service.change_client_preview(project, new)
        make_proposal(old, project, superuser)

        after = project_service.change_client_preview(project, new)

        assert after['impact_hash'] != before['impact_hash']

    def test_names_the_files_of_the_project_by_type_and_count(
        self, superuser, make_client_profile,
    ):
        """Falla si quien decide no lee cuántos archivos hay de cada tipo, o si uno se cuenta 2 veces."""
        old = make_client_profile()
        project = make_project(old)
        contract = make_resource(project, superuser)
        add_file(contract, 'version', superuser)
        add_file(contract, 'attachment', superuser)
        add_file(contract, 'client_upload', superuser)
        # An old upload without its version row, and a module that never had a file.
        Deliverable.objects.create(
            project=project, title='Logo', category=Deliverable.CATEGORY_DESIGNS, uploaded_by=superuser, file=pdf(),
        )
        make_proposal(old, project, superuser, link='module')

        preview = project_service.change_client_preview(project, make_client_profile())

        assert preview['resources'] == {'count': 3, 'files': [
            {'label': 'Contrato', 'count': 2}, {'label': 'Diseños', 'count': 1},
            {'label': 'Otrosí', 'count': 1}, {'label': 'Subidos por el cliente', 'count': 1},
        ]}
        assert preview['planned']['detach']['archived_resources'] == 3
        assert preview['planned']['move']['archived_resources'] == 0

    @pytest.mark.parametrize('kind', ['resource', 'version', 'attachment', 'client_upload'])
    def test_a_file_added_after_the_preview_changes_the_hash(
        self, superuser, make_client_profile, kind,
    ):
        """Falla si se puede confirmar un cambio con un archivo que nadie vio en la vista previa."""
        new = make_client_profile()
        project = make_project(make_client_profile())
        resource = make_resource(project, superuser)
        before = project_service.change_client_preview(project, new)
        add_file(resource, kind, superuser)

        after = project_service.change_client_preview(project, new)

        assert after['impact_hash'] != before['impact_hash']


class TestApplyMove:
    def test_move_refreshes_linked_income_records(
        self, superuser, make_client_profile,
    ):
        """Falla si mover un proyecto sin historia deja ingresos con el cliente previo."""
        old = make_client_profile()
        new = make_client_profile()
        project = make_project(old)
        expected = make_income(old, project)
        liquid = make_income(
            old, project, kind=IncomeRecord.Kind.LIQUID,
            expected_income=expected, concept='Abono',
        )

        project_service.change_client_apply(
            project, new, project_service.MODE_MOVE, superuser,
        )

        project.refresh_from_db()
        expected.refresh_from_db()
        liquid.refresh_from_db()
        assert project.client_id == new.user_id
        assert expected.client_id == new.pk
        # The child follows its parent through the cascade — it is never
        # processed as an independent row, so the count names parents only.
        assert liquid.client_id == new.pk
        assert liquid.project_id == project.pk
        assert expected.project_id == project.pk

    def test_move_synchronizes_managed_folder_tree(
        self, superuser, make_client_profile,
    ):
        """Falla si el cambio de cliente deja la raíz o sus hijos con otro dueño."""
        old = make_client_profile()
        new = make_client_profile()
        project = make_project(old)
        root = project.document_root_folder
        folder_ids = [root.id, *root.children.values_list('id', flat=True)]

        result = project_service.change_client_apply(
            project, new, project_service.MODE_MOVE, superuser,
        )

        assert result['moved']['project_folders'] == len(folder_ids)
        assert list(
            DocumentFolder.objects.filter(pk__in=folder_ids)
            .order_by('id')
            .values_list('project_id', 'client_user_id')
        ) == [(project.id, new.user_id)] * len(folder_ids)

    def test_move_audits_changed_income_records(
        self, superuser, make_client_profile,
    ):
        """Falla si mover ingresos permitidos deja de registrar su auditoría."""
        old = make_client_profile()
        new = make_client_profile()
        project = make_project(old)
        expected = make_income(old, project)
        liquid = make_income(
            old, project, kind=IncomeRecord.Kind.LIQUID,
            expected_income=expected, concept='Abono',
        )

        project_service.change_client_apply(
            project, new, project_service.MODE_MOVE, superuser,
        )

        assert audit_rows(EntityType.PROJECT, project.pk).count() == 1
        assert audit_rows(EntityType.INCOME, expected.pk).count() == 1
        assert audit_rows(EntityType.INCOME, liquid.pk).count() == 1

    def test_a_blocked_income_detaches_and_keeps_its_client(
        self, superuser, make_client_profile,
    ):
        old = make_client_profile()
        new = make_client_profile()
        project = make_project(old)
        blocked = make_income(old, project)
        child = make_income(
            old, project, kind=IncomeRecord.Kind.LIQUID,
            expected_income=blocked, concept='Abono',
        )
        draft = make_cuenta(
            project, status=Document.CommercialStatus.DRAFT, income=blocked,
        )

        result = project_service.change_client_apply(
            project, new, project_service.MODE_MOVE, superuser,
        )

        blocked.refresh_from_db()
        child.refresh_from_db()
        draft.refresh_from_db()
        assert blocked.client_id == old.pk
        assert blocked.project_id is None
        # The child follows the parent's cleared project, not the new client.
        assert child.project_id is None
        assert child.client_id == old.pk
        assert draft.project_id is None
        assert result['detached']['incomes'] == 1
        assert result['detached']['draft_accounts'] == 1

    def test_issued_account_blocks_client_change_before_draft_cascade(
        self, superuser, make_client_profile,
    ):
        """Falla si un cobro emitido permite cambiar dueño o reescribir su draft vecino."""
        old = make_client_profile()
        new = make_client_profile()
        project = make_project(old)
        issued = make_cuenta(
            project, status=Document.CommercialStatus.ISSUED, title='Emitida',
        )
        following = make_cuenta(
            project, status=Document.CommercialStatus.DRAFT, title='Draft',
        )

        with pytest.raises(ValidationError, match='historia financiera'):
            project_service.change_client_apply(
                project, new, project_service.MODE_MOVE, superuser,
            )

        project.refresh_from_db()
        issued.refresh_from_db()
        following.refresh_from_db()
        assert project.client_id == old.user_id
        assert issued.project_id == project.pk
        assert issued.client_user_id == old.user_id
        assert issued.collection_account.customer_name == 'Cliente Viejo'
        assert audit_rows(EntityType.COLLECTION_ACCOUNT, issued.pk).count() == 0
        assert following.project_id == project.pk
        assert following.client_user_id == old.user_id
        assert following.collection_account.customer_name == 'Cliente Viejo'
        assert audit_rows(EntityType.COLLECTION_ACCOUNT, following.pk).count() == 0

    @pytest.mark.parametrize('mode', [project_service.MODE_MOVE, project_service.MODE_DETACH])
    def test_clientless_hosting_blocks_both_change_modes_before_writes(
        self, superuser, make_client_profile, mode,
    ):
        """Falla si un hosting legado sin cliente se mueve o desvincula por cascada."""
        old = make_client_profile()
        new = make_client_profile()
        project = make_project(old)
        loose = make_hosting(None, project, client_name='Sin dueño')

        with pytest.raises(ValidationError, match='historia financiera'):
            project_service.change_client_apply(project, new, mode, superuser)

        project.refresh_from_db()
        loose.refresh_from_db()
        assert project.client_id == old.user_id
        assert loose.project_id == project.pk
        assert loose.client_id is None

class TestApplyDetach:
    def test_every_record_keeps_its_client_and_loses_the_project(
        self, superuser, make_client_profile,
    ):
        old = make_client_profile()
        new = make_client_profile()
        project = make_project(old)
        root = project.document_root_folder
        folder_ids = [root.id, *root.children.values_list('id', flat=True)]
        expected = make_income(old, project)
        child = make_income(
            old, project, kind=IncomeRecord.Kind.LIQUID,
            expected_income=expected, concept='Abono',
        )
        draft = make_cuenta(
            project, status=Document.CommercialStatus.DRAFT, title='Draft',
        )

        result = project_service.change_client_apply(
            project, new, project_service.MODE_DETACH, superuser,
        )

        project.refresh_from_db()
        expected.refresh_from_db()
        child.refresh_from_db()
        draft.refresh_from_db()
        assert project.client_id == new.user_id
        assert expected.project_id is None and expected.client_id == old.pk
        assert child.project_id is None
        assert draft.project_id is None
        assert result['detached'] == {
            'hostings': 0, 'incomes': 1, 'draft_accounts': 1,
        }
        assert list(
            DocumentFolder.objects.filter(pk__in=folder_ids)
            .order_by('id')
            .values_list('project_id', 'client_user_id')
        ) == [(project.id, new.user_id)] * len(folder_ids)


class TestApplyProposals:
    def test_move_takes_the_proposal_and_its_contact_to_the_new_client(
        self, superuser, make_client_profile,
    ):
        """Falla si, al corregir el cliente, la propuesta o su contacto se quedan con el anterior."""
        old = make_client_profile()
        new = make_client_profile(
            first_name='Juana', last_name='Pérez', email='juana@example.com', phone='3001234567',
        )
        project = make_project(old)
        proposal = make_proposal(old, project, superuser)

        result = project_service.change_client_apply(
            project, new, project_service.MODE_MOVE, superuser,
        )

        proposal.refresh_from_db()
        assert proposal.client_id == new.pk
        assert (proposal.client_name, proposal.client_phone, proposal.client_email) == (
            'Juana Pérez', '3001234567', 'juana@example.com',
        )
        assert (result['moved']['proposals'], result['skipped']['proposals']) == (1, 0)
        [logged] = proposal.change_logs.all()
        assert (logged.field_name, logged.old_value, logged.new_value) == (
            'client', 'Contacto anterior', 'Juana Pérez',
        )

    def test_move_to_a_client_without_an_address_drops_the_old_one(
        self, superuser, make_client_profile,
    ):
        """Falla si los avisos de la propuesta siguen saliendo al correo del cliente anterior."""
        old = make_client_profile()
        project = make_project(old)
        proposal = make_proposal(old, project, superuser)

        project_service.change_client_apply(
            project, make_client_profile(email='pendiente@temp.example.com'),
            project_service.MODE_MOVE, superuser,
        )

        proposal.refresh_from_db()
        assert proposal.client_email == ''

    @pytest.mark.parametrize(('written', 'shown', 'to_review'), [
        ('Contacto anterior', 'Juana Pérez', []),
        ('Equipo de ventas', 'Equipo de ventas', [{'proposal': 'Sitio web', 'greeting': 'Equipo de ventas'}]),
    ])
    def test_move_takes_the_greeting_along_or_names_it_for_review(
        self, superuser, make_client_profile, written, shown, to_review,
    ):
        """Falla si la propuesta saluda al cliente anterior, o si pisa sin avisar un saludo escrito a mano."""
        old = make_client_profile()
        project = make_project(old)
        proposal = make_proposal(old, project, superuser)
        greeting = ProposalSection.objects.create(
            proposal=proposal, section_type='greeting', title='Saludo', order=1,
            content_json={'clientName': written},
        )

        result = project_service.change_client_apply(
            project, make_client_profile(first_name='Juana', last_name='Pérez'),
            project_service.MODE_MOVE, superuser,
        )

        greeting.refresh_from_db()
        assert greeting.content_json == {'clientName': shown}
        assert result['greetings_to_review'] == to_review

    @pytest.mark.parametrize('linked', [True, False])
    def test_detach_leaves_the_proposal_with_the_previous_client(
        self, superuser, make_client_profile, linked,
    ):
        """Falla si, al pasar el proyecto a otro, la propuesta deja de ser del anterior, tenga o no su ficha puesta."""
        old = make_client_profile()
        project = make_project(old)
        proposal = make_proposal(old if linked else None, project, superuser)

        result = project_service.change_client_apply(
            project, make_client_profile(), project_service.MODE_DETACH, superuser,
        )

        proposal.refresh_from_db()
        assert proposal.client_id == old.pk
        assert (proposal.client_name, proposal.client_email) == ('Contacto anterior', 'anterior@example.com')
        assert (result['moved']['proposals'], result['skipped']['proposals']) == (0, 1)

    @pytest.mark.parametrize('mode', project_service.MODES)
    def test_a_proposal_of_someone_else_is_left_alone(
        self, superuser, make_client_profile, mode,
    ):
        """Falla si el cambio toca una propuesta que no es del cliente que se va."""
        project = make_project(make_client_profile())
        third = make_client_profile()
        proposal = make_proposal(third, project, superuser)

        result = project_service.change_client_apply(project, make_client_profile(), mode, superuser)

        proposal.refresh_from_db()
        assert proposal.client_id == third.pk
        assert proposal.client_email == 'anterior@example.com'
        assert (result['moved']['proposals'], result['skipped']['proposals']) == (0, 0)


class TestApplyResources:
    def test_detach_archives_all_but_the_resource_that_carries_the_proposal(
        self, superuser, make_client_profile,
    ):
        """Falla si, al pasar el proyecto a otro, un recurso del anterior sigue sin archivar."""
        old = make_client_profile()
        project = make_project(old)
        carrier = make_proposal(old, project, superuser, link='deliverable').deliverable
        make_proposal(old, project, superuser, link='module')
        make_resource(project, superuser)

        result = project_service.change_client_apply(
            project, make_client_profile(), project_service.MODE_DETACH, superuser,
        )

        archived = Deliverable.objects.filter(project=project, is_archived=True, archived_at__isnull=False)
        assert set(archived.values_list('title', flat=True)) == {'Módulo', 'Contrato firmado'}
        assert list(Deliverable.objects.filter(project=project, is_archived=False)) == [carrier]
        assert result['archived_resources'] == 2

    def test_move_leaves_the_resources_in_the_project(
        self, superuser, make_client_profile,
    ):
        """Falla si corregir un cliente mal puesto le quita al correcto los recursos de su proyecto."""
        project = make_project(make_client_profile())
        resource = make_resource(project, superuser)

        result = project_service.change_client_apply(
            project, make_client_profile(), project_service.MODE_MOVE, superuser,
        )

        resource.refresh_from_db()
        assert (resource.project_id, resource.is_archived) == (project.pk, False)
        assert result['archived_resources'] == 0
        assert audit_rows(EntityType.PROJECT, project.pk).count() == 1

    def test_a_resource_that_cannot_be_archived_stops_the_whole_change(
        self, superuser, make_client_profile, monkeypatch,
    ):
        """Falla si un archivado a medias deja el proyecto con otro cliente, o algo escrito a medias."""
        old = make_client_profile()
        project = make_project(old)
        first = make_resource(project, superuser)
        second = make_resource(project, superuser, title='Anexo')
        archive_record = archive.archive_record

        def fail_on_the_second(resource, **options):
            if resource.pk == second.pk:
                raise OSError('No se pudo guardar.')
            archive_record(resource, **options)

        monkeypatch.setattr(archive, 'archive_record', fail_on_the_second)

        with pytest.raises(OSError, match='No se pudo guardar'):
            project_service.change_client_apply(
                project, make_client_profile(), project_service.MODE_DETACH, superuser,
            )

        project.refresh_from_db()
        first.refresh_from_db()
        assert project.client_id == old.user_id
        assert first.is_archived is False
        assert project.communication_threads.count() == 1
        assert not audit_rows(EntityType.PROJECT, project.pk).exists()

    def test_the_project_keeps_who_archived_which_resources_and_when(
        self, superuser, make_client_profile,
    ):
        """Falla si no queda escrito quién archivó qué recursos, y cuándo."""
        project = make_project(make_client_profile())
        contract = make_resource(project, superuser)
        designs = make_resource(project, superuser, title='Diseños', category=Deliverable.CATEGORY_DESIGNS)
        before = timezone.now()

        project_service.change_client_apply(
            project, make_client_profile(), project_service.MODE_DETACH, superuser,
        )

        logged = audit_rows(EntityType.PROJECT, project.pk).order_by('pk').first()
        assert logged.actor == superuser
        assert logged.created_at >= before
        assert [(change['field'], change['label'], change['new']) for change in logged.changes] == [
            (f'resource_{contract.pk}', 'Recurso «Contrato firmado»', 'Archivado'),
            (f'resource_{designs.pk}', 'Recurso «Diseños»', 'Archivado'),
        ]


class TestDeletionBlockers:
    def test_counts_every_linked_record_including_cancelled_cuentas(
        self, make_client_profile,
    ):
        profile = make_client_profile()
        project = make_project(profile)
        make_hosting(profile, project)
        make_cuenta(project, status=Document.CommercialStatus.CANCELLED)
        CommunicationThread.objects.create(
            client=profile,
            project=project,
            title='Histórico del proyecto',
        )

        blockers = project_service.deletion_blockers(project)

        assert blockers == {
            'hostings': 1,
            'incomes': 0,
            'documents': 1,
            # Two: the historical thread created above plus the project's
            # auto-provisioned mother thread. The mother counts on purpose —
            # a hard delete would blank its project with SET_NULL, which is
            # precisely the silent orphaning this guard exists to stop.
            'communication_threads': 2,
        }
