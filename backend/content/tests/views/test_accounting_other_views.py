"""API tests for hosting/pocket/recurring/ads/card-snapshot/dashboard."""
from datetime import date
from decimal import Decimal
from unittest.mock import patch

import pytest

from content.models import (
    AccountingChangeLog, AccountingSettings, HostingRecord, IncomeRecord,
    PocketMovement, RecurringPayment,
)
from content.services import accounting_service


@pytest.fixture(autouse=True)
def _mute_notifications():
    with patch.object(accounting_service, '_notify'):
        yield


@pytest.mark.django_db
class TestHostingEndpoints:
    def test_create_defaults_payment_per_cycle(self, super_client, make_client_profile):
        response = super_client.post(
            '/api/accounting/hostings/create/',
            {
                'client': make_client_profile().pk,
                'client_name': 'German - Kore',
                'domain_url': 'https://korehealths.com/',
                'monthly_value': '91667.00',
                'payment_modality': 'semiannual',
            },
            format='json',
        )
        assert response.status_code == 201, response.data
        assert response.data['payment_per_cycle'] == '550002.00'

    def test_create_nine_month_defaults_payment_per_cycle(
        self, super_client, make_client_profile,
    ):
        response = super_client.post(
            '/api/accounting/hostings/create/',
            {
                'client': make_client_profile().pk,
                'client_name': 'Cliente 9 meses',
                'monthly_value': '100000.00',
                'payment_modality': 'nine_month',
            },
            format='json',
        )

        assert response.status_code == 201, response.data
        assert response.data['payment_per_cycle'] == '900000.00'

    @pytest.mark.parametrize('legacy_modality', ['monthly', 'annual'])
    def test_create_rejects_legacy_modality(
        self, super_client, make_client_profile, legacy_modality,
    ):
        response = super_client.post(
            '/api/accounting/hostings/create/',
            {
                'client': make_client_profile().pk,
                'client_name': 'Cliente histórico',
                'monthly_value': '100000.00',
                'payment_modality': legacy_modality,
            },
            format='json',
        )

        assert response.status_code == 400
        assert 'payment_modality' in response.data

    def test_create_without_client_is_rejected(self, super_client):
        # Every hosting belongs to a client; new ones must say which.
        response = super_client.post(
            '/api/accounting/hostings/create/',
            {'client_name': 'German - Kore', 'monthly_value': '91667.00'},
            format='json',
        )
        assert response.status_code == 400
        assert 'cliente' in str(response.data['client'])

    def test_list_meta_reports_active_monthly_income(self, super_client):
        HostingRecord.objects.create(
            client_name='A', monthly_value=Decimal('100.00'), is_active=True,
        )
        HostingRecord.objects.create(
            client_name='B', monthly_value=Decimal('50.00'), is_active=False,
        )
        response = super_client.get('/api/accounting/hostings/')
        assert response.data['meta']['active_count'] == 1
        assert response.data['meta']['monthly_income'] == '100.00'

    def test_meta_reports_expiring_soon_and_total_paid(self, super_client):
        from datetime import timedelta

        from content.utils import today_bogota

        today = today_bogota()
        HostingRecord.objects.create(
            client_name='Pronto', monthly_value=Decimal('10.00'),
            is_active=True, valid_to=today + timedelta(days=15),
            total_paid=Decimal('600.00'),
        )
        HostingRecord.objects.create(
            client_name='Lejano', monthly_value=Decimal('10.00'),
            is_active=True, valid_to=today + timedelta(days=90),
            total_paid=Decimal('400.00'),
        )
        HostingRecord.objects.create(
            client_name='Inactivo', monthly_value=Decimal('10.00'),
            is_active=False, valid_to=today + timedelta(days=5),
        )
        response = super_client.get('/api/accounting/hostings/')
        meta = response.data['meta']
        assert meta['expiring_soon_count'] == 1
        assert meta['total_paid'] == '1000.00'

    def test_filter_by_modality(self, super_client):
        HostingRecord.objects.create(
            client_name='Anual', monthly_value=Decimal('10.00'),
            payment_modality='annual',
        )
        HostingRecord.objects.create(
            client_name='Mensual', monthly_value=Decimal('10.00'),
            payment_modality='monthly',
        )
        response = super_client.get(
            '/api/accounting/hostings/?payment_modality=annual',
        )
        assert [r['client_name'] for r in response.data['results']] == ['Anual']
        assert response.data['results'][0]['payment_modality_label'] == 'Anual (histórico)'

    def test_bulk_assign_client_refreshes_billing_snapshot(
        self, super_client, make_client_profile,
    ):
        """Reassigning a hosting refreshes name/email/contact/identification.

        test_hosting_client_endpoints.py::TestSnapshotFollowsTheClient::
        test_bulk_assign_refreshes_and_audits_the_snapshot only checks
        name/email, for a NIT-bearing client (the company-name branch of
        legal_name_for). This exercises the no-NIT -> full_name branch and
        also asserts client_contact_name/client_identification, which
        nothing else checks — a narrowed refresh would leave them stale,
        and the cuenta de cobro would print the wrong contact.
        """
        new_client = make_client_profile(
            company='Nueva Cliente SAS', email='nueva@example.com',
            first_name='Laura', last_name='Nueva',
        )
        hosting = HostingRecord.objects.create(
            client_name='Vieja A', client_email='stale-a@old.com',
            client_contact_name='Contacto Viejo A',
            client_identification='CC 999999999',
            monthly_value=Decimal('50000.00'),
        )

        response = super_client.post(
            '/api/accounting/hostings/bulk-assign-client/',
            {'hosting_ids': [hosting.id], 'client': new_client.pk},
            format='json',
        )

        assert response.status_code == 200, response.data
        hosting.refresh_from_db()
        assert hosting.client_email == 'nueva@example.com'
        assert hosting.client_name == 'Laura Nueva'
        assert hosting.client_contact_name == 'Laura Nueva'
        assert hosting.client_identification == ''

    def test_bulk_assign_client_refreshes_every_row_not_just_the_first(
        self, super_client, make_client_profile,
    ):
        """Bulk-reassigning N>1 hostings refreshes ALL of them, not just
        the first record in the loop.

        Catches an off-by-one/indexing bug (or a refactor that only
        refreshes ``records[0]``) that would leave every row past the
        first with a STALE client_email — nothing else bulk-asserts a
        second row's snapshot after a multi-record reassignment.
        """
        new_client = make_client_profile(email='nueva@example.com')
        hosting_a = HostingRecord.objects.create(
            client_name='Vieja A', client_email='stale-a@old.com',
            monthly_value=Decimal('50000.00'),
        )
        hosting_b = HostingRecord.objects.create(
            client_name='Vieja B', client_email='stale-b@old.com',
            monthly_value=Decimal('70000.00'),
        )

        response = super_client.post(
            '/api/accounting/hostings/bulk-assign-client/',
            {
                'hosting_ids': [hosting_a.id, hosting_b.id],
                'client': new_client.pk,
            },
            format='json',
        )

        assert response.status_code == 200, response.data
        assert response.data['updated'] == 2
        hosting_a.refresh_from_db()
        hosting_b.refresh_from_db()
        assert hosting_a.client_email == 'nueva@example.com'
        assert hosting_b.client_email == 'nueva@example.com'

    def test_bulk_assign_client_repeat_call_is_a_no_op(
        self, super_client, make_client_profile,
    ):
        """A same-client repeat must be a true no-op: updated == 0 AND no
        new AccountingChangeLog row.

        The sibling null-repeat test (test_hosting_client_endpoints.py::
        test_null_unlinks_and_repeating_it_is_a_no_op) only checks
        `updated`, never the log. A regression that keeps `updated` right
        but still writes a row on repeat would double-log (and
        double-notify) silently.
        """
        new_client = make_client_profile(email='nueva@example.com')
        hosting_ids = [
            HostingRecord.objects.create(
                client_name=name, monthly_value=Decimal('50000.00'),
            ).id
            for name in ('Vieja A', 'Vieja B')
        ]
        payload = {'hosting_ids': hosting_ids, 'client': new_client.pk}

        first = super_client.post(
            '/api/accounting/hostings/bulk-assign-client/', payload,
            format='json',
        )
        assert first.status_code == 200, first.data
        assert first.data['updated'] == 2
        log_count = AccountingChangeLog.objects.filter(
            entity_type=AccountingChangeLog.EntityType.HOSTING,
        ).count()
        assert log_count == 2

        repeat = super_client.post(
            '/api/accounting/hostings/bulk-assign-client/', payload,
            format='json',
        )

        assert repeat.status_code == 200, repeat.data
        assert repeat.data['updated'] == 0
        assert AccountingChangeLog.objects.filter(
            entity_type=AccountingChangeLog.EntityType.HOSTING,
        ).count() == log_count


@pytest.mark.django_db
class TestPocketEndpoints:
    def test_list_meta_reports_balance(self, super_client):
        PocketMovement.objects.create(
            concept='In', movement_date=date(2026, 4, 1),
            direction='in', amount=Decimal('100.00'),
        )
        PocketMovement.objects.create(
            concept='Out', movement_date=date(2026, 4, 2),
            direction='out', amount=Decimal('40.00'),
        )
        response = super_client.get('/api/accounting/pocket/')
        assert response.data['meta']['balance'] == '60.00'

    def test_manual_movement_crud(self, super_client):
        create = super_client.post(
            '/api/accounting/pocket/create/',
            {
                'concept': 'Trans. Gustavo',
                'movement_date': '2026-05-09',
                'direction': 'out',
                'amount': '200000.00',
            },
            format='json',
        )
        assert create.status_code == 201, create.data
        movement_id = create.data['id']

        delete = super_client.delete(
            f'/api/accounting/pocket/{movement_id}/delete/',
        )
        assert delete.status_code == 204

    @pytest.mark.parametrize(('attribution', 'gustavo', 'carlos'), [
        ('gustavo', '238866.00', '0.00'),
        ('carlos', '0.00', '238866.00'),
        ('company', '119433.00', '119433.00'),
    ])
    def test_manual_income_attribution_updates_totals_and_reverses(
        self, super_client, attribution, gustavo, carlos,
    ):
        created = super_client.post(
            '/api/accounting/pocket/create/',
            {
                'concept': 'Ingreso manual de prueba', 'movement_date': '2026-12-02',
                'direction': 'in', 'amount': '238866.00',
                'income_attribution': attribution,
            },
            format='json',
        )
        assert created.status_code == 201, created.data
        assert created.data['linked_ledger'] == attribution
        assert created.data['can_edit_income_attribution'] is True
        movement_id = created.data['id']
        movement = PocketMovement.objects.get(pk=movement_id)
        income = movement.income_records.get()
        assert created.data['linked_income_id'] == income.pk
        assert (income.kind, income.destination, income.ledger) == ('liquid', 'pocket', 'company')
        assert (income.gustavo_amount, income.carlos_amount) == (Decimal(gustavo), Decimal(carlos))
        assert PocketMovement.objects.count() == 1

        summary = accounting_service.dashboard_summary(2026)
        assert summary['pocket_balance'] == summary['liquid_utility'] == Decimal('238866.00')
        assert summary['partners']['gustavo']['participation']['liquid'] == Decimal(gustavo)
        assert summary['partners']['carlos']['participation']['liquid'] == Decimal(carlos)

        detail = super_client.get(f'/api/accounting/pocket/{movement_id}/')
        assert detail.data['running_balance'] == '238866.00'
        assert detail.data['linked_ledger'] == attribution

        response = super_client.delete(f'/api/accounting/pocket/{movement_id}/delete/')
        assert response.status_code == 204
        assert not IncomeRecord.objects.filter(pk=income.pk).exists()
        summary = accounting_service.dashboard_summary(2026)
        assert summary['pocket_balance'] == summary['liquid_utility'] == 0

    def test_manual_income_correction_updates_the_same_mirror_and_audits_attribution(
        self, super_client,
    ):
        created = super_client.post(
            '/api/accounting/pocket/create/',
            {
                'concept': 'Ingreso de prueba', 'movement_date': '2026-12-02',
                'direction': 'in', 'amount': '238866.00', 'income_attribution': 'gustavo',
            },
            format='json',
        )
        assert created.status_code == 201, created.data
        movement_id = created.data['id']
        income = IncomeRecord.objects.get(pk=created.data['linked_income_id'])
        endpoint = f'/api/accounting/pocket/{movement_id}/update/'

        updated = super_client.patch(endpoint, {'amount': '140000.00'}, format='json')
        assert updated.status_code == 200, updated.data
        assert updated.data['linked_ledger'] == 'gustavo'
        income.refresh_from_db()
        assert (income.gustavo_amount, income.carlos_amount) == (Decimal('140000.00'), 0)

        conflicting = super_client.patch(
            f'/api/accounting/incomes/{income.pk}/update/',
            {'gustavo_amount': '0.00', 'carlos_amount': '140000.00'},
            format='json',
        )
        assert conflicting.status_code == 400, conflicting.data

        for attribution, split in [('carlos', (0, 140000)), ('company', (70000, 70000))]:
            updated = super_client.patch(
                endpoint, {'income_attribution': attribution}, format='json',
            )
            assert updated.status_code == 200, updated.data
            assert updated.data['linked_ledger'] == attribution
            assert updated.data['linked_income_id'] == income.pk
            income.refresh_from_db()
            assert (income.gustavo_amount, income.carlos_amount) == split

        assert accounting_service.pocket_balance() == Decimal('140000.00')
        assert accounting_service.dashboard_summary(2026)['liquid_utility'] == Decimal('140000.00')
        audit = AccountingChangeLog.objects.filter(
            entity_type=AccountingChangeLog.EntityType.POCKET, object_id=movement_id,
            action=AccountingChangeLog.Action.UPDATED,
        ).latest('pk')
        assert audit.changes == [{
            'field': 'income_attribution', 'label': 'Atribuir a',
            'old': 'Carlos', 'new': 'Empresa',
        }]

    @pytest.mark.parametrize(('direction', 'attribution'), [('out', 'gustavo'), ('in', 'otro')])
    def test_rejects_invalid_income_attribution(self, super_client, direction, attribution):
        response = super_client.post(
            '/api/accounting/pocket/create/',
            {
                'concept': 'Ingreso de prueba', 'movement_date': '2026-12-02',
                'direction': direction, 'amount': '238866.00',
                'income_attribution': attribution,
            },
            format='json',
        )
        assert response.status_code == 400
        assert 'income_attribution' in response.data
        assert not PocketMovement.objects.exists()

    def test_manual_income_attribution_requires_superuser(self, admin_client):
        response = admin_client.post(
            '/api/accounting/pocket/create/',
            {
                'concept': 'Ingreso de prueba', 'movement_date': '2026-12-02',
                'direction': 'in', 'amount': '238866.00', 'income_attribution': 'gustavo',
            },
            format='json',
        )
        assert response.status_code == 403
        assert not PocketMovement.objects.exists()

    def test_linked_movement_edit_mirrors_into_income(self, super_client):
        income = super_client.post(
            '/api/accounting/incomes/create/',
            {
                'concept': 'Vastago (Fase 1)',
                'kind': 'liquid',
                'destination': 'pocket',
                'period_date': '2026-04',
                'total_amount': '2123000.00',
                'origin': 'development',
            },
            format='json',
        )
        movement_id = income.data['pocket_movement']
        assert movement_id is not None

        attribution = super_client.patch(
            f'/api/accounting/pocket/{movement_id}/update/',
            {'income_attribution': 'gustavo'},
            format='json',
        )
        assert attribution.status_code == 400, attribution.data
        assert 'income_attribution' in attribution.data

        update = super_client.patch(
            f'/api/accounting/pocket/{movement_id}/update/',
            {'amount': '1500000.00'},
            format='json',
        )
        assert update.status_code == 200, update.data
        linked = super_client.get(
            f'/api/accounting/incomes/{income.data["id"]}/',
        )
        assert linked.data['total_amount'] == '1500000.00'

        locked = super_client.patch(
            f'/api/accounting/pocket/{movement_id}/update/',
            {'direction': 'out'},
            format='json',
        )
        assert locked.status_code == 400
        assert locked.data['code'] == 'linked_direction_locked'

        delete = super_client.delete(
            f'/api/accounting/pocket/{movement_id}/delete/',
        )
        assert delete.status_code == 204
        gone = super_client.get(
            f'/api/accounting/incomes/{income.data["id"]}/',
        )
        assert gone.status_code == 404


def _seed_pocket_attribution_rows(client):
    """One movement per attribution value the panel can filter by.

    Linked rows go through the API so the mirror is built by the service (the
    only thing that knows a partner draw is a company expense assigned 100% to
    that partner); the unlinked one is written straight to the ORM because that
    is what a historical movement is — nothing mirrors it.
    """
    draw = client.post(
        '/api/accounting/pocket/create/',
        {
            'concept': 'Retiro Gustavo', 'movement_date': '2026-06-01',
            'direction': 'out', 'amount': '300000.00', 'ledger': 'gustavo',
        },
        format='json',
    )
    assert draw.status_code == 201, draw.data

    company_out = client.post(
        '/api/accounting/pocket/create/',
        {
            'concept': 'Hosting anual', 'movement_date': '2026-06-02',
            'direction': 'out', 'amount': '120000.00', 'ledger': 'company',
        },
        format='json',
    )
    assert company_out.status_code == 201, company_out.data

    company_in = client.post(
        '/api/accounting/pocket/create/',
        {
            'concept': 'Abono cliente', 'movement_date': '2026-06-03',
            'direction': 'in', 'amount': '500000.00', 'ledger': 'company',
        },
        format='json',
    )
    assert company_in.status_code == 201, company_in.data

    historical = PocketMovement.objects.create(
        concept='Movimiento viejo', movement_date=date(2026, 6, 4),
        direction='out', amount=Decimal('80000.00'),
    )

    # A shared abono movement (N income children) — the cardinality the
    # singular rows cannot represent. Built through the real endpoint so the
    # children ride the movement exactly like production rows; the parity
    # test then guards property vs SQL where the plural link gets involved.
    parents = [
        IncomeRecord.objects.create(
            concept=f'Abono demo {suffix}', kind=IncomeRecord.Kind.EXPECTED,
            period_date=date(2026, 6, day), total_amount=Decimal(total),
            gustavo_amount=Decimal(total) / 2, carlos_amount=Decimal(total) / 2,
        )
        for suffix, day, total in (('A', 1, '200000.00'), ('B', 2, '300000.00'))
    ]
    shared = client.post(
        '/api/accounting/incomes/bulk-settle/',
        {
            'allocations': [
                {'income_id': parents[0].pk, 'amount': '200000.00'},
                {'income_id': parents[1].pk, 'amount': '300000.00'},
            ],
            'total_amount': '500000.00',
            'period_date': '2026-06-05',
            'notes': '',
        },
        format='json',
    )
    assert shared.status_code == 201, shared.data

    return {
        'gustavo': draw.data['id'],
        'company_out': company_out.data['id'],
        'company_in': company_in.data['id'],
        'unlinked': historical.pk,
        'abono': shared.data['movement']['id'],
    }


def _pocket_ids(client, query=''):
    response = client.get(f'/api/accounting/pocket/{query}')
    assert response.status_code == 200, response.data
    return {row['id'] for row in response.data['results']}


@pytest.mark.django_db
class TestPocketAttributionAndLinkFilters:
    """The two filters the panel's "Atribuir a" and "Vínculo" controls send.

    They keep the export and MCP results in sync with the attribution and
    linkage shown in the table.
    """

    def test_attribution_isolates_the_partner_draw(self, super_client):
        ids = _seed_pocket_attribution_rows(super_client)
        assert _pocket_ids(super_client, '?attribution=gustavo') == {
            ids['gustavo'],
        }

    def test_attribution_company_covers_both_directions(self, super_client):
        ids = _seed_pocket_attribution_rows(super_client)
        assert _pocket_ids(super_client, '?attribution=company') == {
            ids['company_out'], ids['company_in'], ids['abono'],
        }

    def test_attribution_none_is_the_unlinked_movement(self, super_client):
        ids = _seed_pocket_attribution_rows(super_client)
        assert _pocket_ids(super_client, '?attribution=none') == {
            ids['unlinked'],
        }

    def test_attribution_carlos_excludes_the_other_partners_draw(
        self, super_client,
    ):
        _seed_pocket_attribution_rows(super_client)
        assert _pocket_ids(super_client, '?attribution=carlos') == set()

    def test_linked_splits_mirrored_from_historical(self, super_client):
        ids = _seed_pocket_attribution_rows(super_client)
        assert _pocket_ids(super_client, '?linked=true') == {
            ids['gustavo'], ids['company_out'], ids['company_in'], ids['abono'],
        }
        assert _pocket_ids(super_client, '?linked=false') == {ids['unlinked']}

    def test_manual_partner_income_agrees_in_list_and_csv(self, super_client):
        ids = _seed_pocket_attribution_rows(super_client)
        created = super_client.post(
            '/api/accounting/pocket/create/',
            {
                'concept': 'Ingreso Gustavo de prueba', 'movement_date': '2026-06-06',
                'direction': 'in', 'amount': '238866.00', 'income_attribution': 'gustavo',
            },
            format='json',
        )
        assert created.status_code == 201, created.data
        assert _pocket_ids(super_client, '?attribution=gustavo') == {created.data['id'], ids['gustavo']}
        assert _pocket_ids(super_client, '?attribution=company') == {
            ids['company_out'], ids['company_in'], ids['abono'],
        }

        response = super_client.get('/api/accounting/export/?section=pocket&attribution=gustavo')
        assert response.status_code == 200
        exported = response.content.decode('utf-8-sig').splitlines()
        assert len(exported) == 3
        assert any(row.startswith('Ingreso Gustavo de prueba,') and row.endswith('Gustavo,Sí')
                   for row in exported[1:])

    def test_attribution_filter_agrees_with_the_serialized_ledger(
        self, super_client,
    ):
        """Guard against the SQL restatement drifting from the property.

        `_POCKET_ATTRIBUTION_Q` and `PocketMovement.attribution` are two
        spellings of one rule; this fails the moment they disagree on a row.
        """
        _seed_pocket_attribution_rows(super_client)
        rows = super_client.get('/api/accounting/pocket/').data['results']
        assert len(rows) == 5

        for token in ('company', 'gustavo', 'carlos', 'none'):
            expected = {
                row['id'] for row in rows
                if (row['linked_ledger'] or 'none') == token
            }
            assert _pocket_ids(super_client, f'?attribution={token}') == (
                expected
            ), f'attribution={token} disagrees with linked_ledger'

    def test_a_shared_abono_movement_filters_once_and_reads_company(
        self, super_client,
    ):
        """The plural link must not fan the movement out across its children.

        The income branches of the Q filters go through EXISTS: a JOIN would
        return the abono once per child, duplicating table rows and inflating
        the client-side running balance.
        """
        ids = _seed_pocket_attribution_rows(super_client)
        rejected = super_client.patch(
            f'/api/accounting/pocket/{ids["abono"]}/update/',
            {'income_attribution': 'carlos'},
            format='json',
        )
        assert rejected.status_code == 400, rejected.data
        rows = super_client.get(
            '/api/accounting/pocket/?attribution=company',
        ).data['results']

        occurrences = [row for row in rows if row['id'] == ids['abono']]
        assert len(occurrences) == 1
        assert occurrences[0]['linked_ledger'] == 'company'
        assert len(occurrences[0]['allocations']) == 2


@pytest.mark.django_db
class TestRecurringEndpoints:
    def test_meta_reports_monthly_cop_total(self, super_client):
        RecurringPayment.objects.create(
            name='Claude Code 20x', price=Decimal('200.00'), currency='USD',
            cop_equivalent=Decimal('800000.00'), frequency='monthly',
        )
        RecurringPayment.objects.create(
            name='NameCheap', price=Decimal('10.98'), currency='USD',
            cop_equivalent=Decimal('43920.00'), frequency='annual',
        )
        response = super_client.get('/api/accounting/recurring/')
        assert response.data['meta']['monthly_cop_total'] == '803660.00'

    def test_meta_reports_usd_totals_from_settings_rate(self, super_client):
        from content.models import AccountingSettings

        config = AccountingSettings.load()
        config.usd_exchange_rate = Decimal('4000.00')
        config.save()
        RecurringPayment.objects.create(
            name='Claude Code 20x', price=Decimal('200.00'), currency='USD',
            cop_equivalent=Decimal('800000.00'), frequency='monthly',
        )
        RecurringPayment.objects.create(
            name='Hosting COP', price=Decimal('400000.00'), currency='COP',
            cop_equivalent=Decimal('400000.00'), frequency='monthly',
        )
        response = super_client.get('/api/accounting/recurring/')
        meta = response.data['meta']
        # (800000 + 400000) / 4000 = 300 USD
        assert meta['monthly_usd_total'] == '300.00'
        assert meta['usd_native_total'] == '200.00'
        assert meta['usd_exchange_rate'] == '4000.00'

    def test_filter_by_frequency_and_method(self, super_client):
        RecurringPayment.objects.create(
            name='Efectivo mensual', price=Decimal('400000.00'),
            payment_method='cash', frequency='monthly',
        )
        RecurringPayment.objects.create(
            name='TC anual', price=Decimal('43920.00'),
            payment_method='credit_card', frequency='annual',
        )
        response = super_client.get(
            '/api/accounting/recurring/?frequency=monthly&payment_method=cash',
        )
        assert [r['name'] for r in response.data['results']] == [
            'Efectivo mensual',
        ]

    def test_create_quarterly_prorates_the_monthly_columns(self, super_client):
        response = super_client.post(
            '/api/accounting/recurring/create/',
            {
                'name': 'Figma equipo',
                'price': '300000.00',
                'currency': 'COP',
                'frequency': 'quarterly',
            },
            format='json',
        )
        assert response.status_code == 201
        assert response.data['monthly_cop_cost'] == '100000.00'
        assert response.data['monthly_price'] == '100000.00'
        assert response.data['frequency_label'] == 'Trimestral'

    def test_create_custom_frequency_reports_its_cycle(self, super_client):
        response = super_client.post(
            '/api/accounting/recurring/create/',
            {
                'name': 'Mantenimiento servidor',
                'price': '500000.00',
                'currency': 'COP',
                'frequency': 'custom',
                'custom_months': 5,
            },
            format='json',
        )
        assert response.status_code == 201
        assert response.data['monthly_cop_cost'] == '100000.00'
        assert response.data['frequency_label'] == 'Cada 5 meses'

    def test_create_custom_frequency_requires_its_month_count(self, super_client):
        response = super_client.post(
            '/api/accounting/recurring/create/',
            {
                'name': 'Sin ciclo',
                'price': '500000.00',
                'currency': 'COP',
                'frequency': 'custom',
            },
            format='json',
        )
        assert response.status_code == 400
        assert 'custom_months' in str(response.data)

    def test_update_to_a_catalog_frequency_drops_the_month_count(
        self, super_client,
    ):
        payment = RecurringPayment.objects.create(
            name='Servidor', price=Decimal('700000.00'),
            cop_equivalent=Decimal('700000.00'),
            frequency='custom', custom_months=7,
        )
        response = super_client.patch(
            f'/api/accounting/recurring/{payment.id}/update/',
            {'frequency': 'semiannual'},
            format='json',
        )
        assert response.status_code == 200
        assert response.data['custom_months'] is None
        # The stale 7 must not survive to skew the proration.
        assert response.data['monthly_cop_cost'] == '116666.67'

    def test_update_price_recalculates_usd_equivalent(self, super_client):
        payment = RecurringPayment.objects.create(
            name='Chat-GPT', price=Decimal('20.00'), currency='USD',
            frequency='monthly',
        )

        response = super_client.patch(
            f'/api/accounting/recurring/{payment.id}/update/',
            {'price': '200.00'},
            format='json',
        )

        assert response.status_code == 200
        assert response.data['cop_equivalent'] == '800000.00'
        assert response.data['monthly_cop_cost'] == '800000.00'

    def test_update_currency_recalculates_cop_equivalent(self, super_client):
        payment = RecurringPayment.objects.create(
            name='Chat-GPT', price=Decimal('200.00'), currency='USD',
            frequency='monthly',
        )

        response = super_client.patch(
            f'/api/accounting/recurring/{payment.id}/update/',
            {'currency': 'COP'},
            format='json',
        )

        assert response.status_code == 200
        assert response.data['cop_equivalent'] == '200.00'
        assert response.data['monthly_cop_cost'] == '200.00'

    def test_update_frequency_recalculates_monthly_cop_cost(self, super_client):
        AccountingSettings.objects.update_or_create(
            pk=1, defaults={'usd_exchange_rate': Decimal('4000.00')},
        )
        payment = RecurringPayment.objects.create(
            name='Chat-GPT', price=Decimal('200.00'), currency='USD',
            frequency='monthly',
        )

        response = super_client.patch(
            f'/api/accounting/recurring/{payment.id}/update/',
            {'frequency': 'annual'},
            format='json',
        )

        assert response.status_code == 200
        assert response.data['cop_equivalent'] == '800000.00'
        assert response.data['monthly_cop_cost'] == '66666.67'


@pytest.mark.django_db
class TestAdsEndpoints:
    def test_list_includes_running_accumulated(self, super_client):
        for day, amount in (
            ('2026-01-25', '143820.00'),
            ('2026-01-17', '146103.00'),
        ):
            response = super_client.post(
                '/api/accounting/ads/create/',
                {'spend_date': day, 'amount': amount, 'origin_card': 'T.C 0655'},
                format='json',
            )
            assert response.status_code == 201, response.data

        response = super_client.get('/api/accounting/ads/')
        rows = response.data['results']
        assert rows[0]['spend_date'] == '2026-01-17'
        assert rows[0]['accumulated'] == '146103.00'
        assert rows[1]['accumulated'] == '289923.00'


@pytest.mark.django_db
class TestCardSnapshotAndDashboard:
    def test_card_snapshot_crud(self, super_client):
        create = super_client.post(
            '/api/accounting/card-snapshots/create/',
            {
                'snapshot_date': '2026-07-01',
                'card_name': 'T.C 0064',
                'available_amount': '3849046.00',
                'debt_amount': '4150954.00',
            },
            format='json',
        )
        assert create.status_code == 201, create.data

        listing = super_client.get(
            '/api/accounting/card-snapshots/?card_name=T.C 0064',
        )
        assert len(listing.data['results']) == 1

    def test_dashboard_payload_shape(self, super_client, make_income):
        make_income(kind='expected', total_amount=Decimal('1500.00'))
        make_income(kind='liquid', total_amount=Decimal('900.00'))
        response = super_client.get('/api/accounting/dashboard/?year=2026')
        assert response.status_code == 200
        data = response.data
        assert data['expected_total'] == Decimal('1500.00')
        assert data['liquid_total'] == Decimal('900.00')
        assert len(data['monthly']) == 12
        assert set(data['partners'].keys()) == {'gustavo', 'carlos', 'company'}
        assert 'pocket_balance' in data
        assert 'hostings' in data

    def test_dashboard_rejects_invalid_year(self, super_client):
        response = super_client.get('/api/accounting/dashboard/?year=abc')
        assert response.status_code == 400


@pytest.mark.django_db
class TestCreditCardCatalogEndpoints:
    PAYLOAD = {
        'name': 'T.C Nueva',
        'credit_limit': '5000000.00',
        'statements_since': '2026-06',
    }

    def test_create_update_and_list(self, super_client):
        create = super_client.post(
            '/api/accounting/credit-cards/create/', self.PAYLOAD, format='json',
        )
        assert create.status_code == 201, create.data
        assert create.data['statements_since'] == '2026-06-01'

        update = super_client.patch(
            f"/api/accounting/credit-cards/{create.data['id']}/update/",
            {'credit_limit': '9000000.00'},
            format='json',
        )
        assert update.status_code == 200
        assert update.data['credit_limit'] == '9000000.00'

        listing = super_client.get('/api/accounting/credit-cards/')
        names = [row['name'] for row in listing.data['results']]
        assert 'T.C Nueva' in names

    def test_delete_blocked_when_referenced(self, super_client):
        from content.models import CardBalanceSnapshot, CreditCard

        card = CreditCard.objects.create(
            name='T.C Referenciada', credit_limit=Decimal('1000000.00'),
        )
        CardBalanceSnapshot.objects.create(
            snapshot_date=date(2026, 7, 1),
            card_name=card.name,
            available_amount=Decimal('500000.00'),
            debt_amount=Decimal('500000.00'),
        )
        response = super_client.delete(
            f'/api/accounting/credit-cards/{card.id}/delete/',
        )
        assert response.status_code == 400
        assert response.data['code'] == 'credit_card_referenced'
        assert CreditCard.objects.filter(pk=card.pk).exists()

    def test_delete_unreferenced_card(self, super_client):
        from content.models import CreditCard

        card = CreditCard.objects.create(
            name='T.C Sin Uso', credit_limit=Decimal('1000000.00'),
        )
        response = super_client.delete(
            f'/api/accounting/credit-cards/{card.id}/delete/',
        )
        assert response.status_code == 204
        assert not CreditCard.objects.filter(pk=card.pk).exists()
