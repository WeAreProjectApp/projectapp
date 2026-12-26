"""CRUD + audit pipeline tests for accounting_service."""
from decimal import Decimal
from unittest.mock import patch

import pytest

from content.api_errors import ProposalActionError
from content.models import AccountingChangeLog, IncomeRecord
from content.serializers.accounting import (
    IncomeRecordCreateUpdateSerializer,
    PocketMovementCreateUpdateSerializer,
)
from content.services import accounting_service

EntityType = AccountingChangeLog.EntityType
Action = AccountingChangeLog.Action


def valid_serializer(data, instance=None):
    serializer = IncomeRecordCreateUpdateSerializer(
        instance=instance, data=data, partial=instance is not None,
    )
    assert serializer.is_valid(), serializer.errors
    return serializer


def income_payload(**overrides):
    payload = {
        'concept': 'Kore - Inicio 40%',
        'kind': 'expected',
        'period_date': '2026-02',
        'total_amount': '1160000.00',
        # Required since Aug 2026: nothing new lands unclassified.
        'origin': 'development',
    }
    payload.update(overrides)
    return payload


@pytest.mark.django_db
class TestCreateRecord:
    def test_creates_logs_and_sets_created_by(self, superuser):
        with patch.object(accounting_service, '_notify') as notify:
            income = accounting_service.create_record(
                EntityType.INCOME,
                valid_serializer(income_payload()),
                superuser,
            )
        assert income.created_by == superuser
        log = AccountingChangeLog.objects.get(
            entity_type=EntityType.INCOME, object_id=income.pk,
        )
        assert log.action == Action.CREATED
        assert log.actor == superuser
        assert log.actor_username == superuser.username
        assert any(c['field'] == 'total_amount' for c in log.changes)
        notify.assert_called_once_with(log)

    def test_create_survives_notification_failure(self, superuser, django_capture_on_commit_callbacks):
        with (
            patch(
                'content.tasks.send_accounting_change_email',
                side_effect=RuntimeError('queue down'),
            ) as task,
            django_capture_on_commit_callbacks(execute=True),
        ):
            income = accounting_service.create_record(
                EntityType.INCOME,
                valid_serializer(income_payload()),
                superuser,
            )
        task.assert_called_once()
        assert IncomeRecord.objects.filter(pk=income.pk).exists()


@pytest.mark.django_db
class TestUpdateRecord:
    def test_logs_only_changed_fields(self, superuser, make_income):
        income = make_income(total_amount=Decimal('1000000.00'))
        serializer = valid_serializer(
            {'total_amount': '1200000.00'}, instance=income,
        )
        with patch.object(accounting_service, '_notify') as notify:
            accounting_service.update_record(
                EntityType.INCOME, income, serializer, superuser,
            )
        log = AccountingChangeLog.objects.filter(action=Action.UPDATED).get()
        assert len(log.changes) == 1
        change = log.changes[0]
        assert change['field'] == 'total_amount'
        # Money fields are audited with COP formatting (shared helper).
        assert change['old'] == "$1'000.000"
        assert change['new'] == "$1'200.000"
        notify.assert_called_once()

    def test_logs_client_change_using_the_display_name(
        self, superuser, make_income, make_client_profile,
    ):
        """Fails if the UserProfile branch is dropped and '__str__' noise leaks in."""
        income = make_income()
        profile = make_client_profile()
        serializer = valid_serializer({'client': profile.pk}, instance=income)
        with patch.object(accounting_service, '_notify') as notify:
            accounting_service.update_record(
                EntityType.INCOME, income, serializer, superuser,
            )
        log = AccountingChangeLog.objects.filter(action=Action.UPDATED).get()
        assert len(log.changes) == 1
        change = log.changes[0]
        assert change['field'] == 'client'
        assert change['old'] == ''
        assert change['new'] == profile.user.get_full_name()
        notify.assert_called_once()

    def test_noop_update_writes_no_log_and_no_email(
        self, superuser, make_income,
    ):
        income = make_income()
        serializer = valid_serializer(
            {'concept': income.concept}, instance=income,
        )
        with patch.object(accounting_service, '_notify') as notify:
            accounting_service.update_record(
                EntityType.INCOME, income, serializer, superuser,
            )
        assert not AccountingChangeLog.objects.filter(
            action=Action.UPDATED,
        ).exists()
        notify.assert_not_called()


@pytest.mark.django_db
class TestDeleteRecord:
    def test_deletes_and_logs_repr_with_old_values(
        self, superuser, make_income,
    ):
        income = make_income(concept='Universidad Nacional')
        income_pk = income.pk
        with patch.object(accounting_service, '_notify') as notify:
            accounting_service.delete_record(
                EntityType.INCOME, income, superuser,
            )
        assert not IncomeRecord.objects.filter(pk=income_pk).exists()
        log = AccountingChangeLog.objects.filter(action=Action.DELETED).get()
        assert log.object_repr == 'Universidad Nacional'
        assert log.object_id == income_pk
        assert any(
            c['field'] == 'concept' and c['old'] == 'Universidad Nacional'
            for c in log.changes
        )
        notify.assert_called_once()


@pytest.mark.django_db
class TestLinkedMovementEditing:
    def _linked_movement(self, superuser):
        income = accounting_service.create_record(
            EntityType.INCOME,
            valid_serializer(income_payload(
                kind='liquid', destination='pocket',
            )),
            superuser,
        )
        return income.pocket_movement

    def test_linked_movement_update_mirrors_into_income(self, superuser):
        movement = self._linked_movement(superuser)
        serializer = PocketMovementCreateUpdateSerializer(
            instance=movement, data={'amount': '999000.00'}, partial=True,
        )
        assert serializer.is_valid(), serializer.errors
        with patch.object(accounting_service, '_notify'):
            accounting_service.update_record(
                EntityType.POCKET, movement, serializer, superuser,
            )
        income = movement.income_records.get()
        income.refresh_from_db()
        assert income.total_amount == Decimal('999000.00')

    def test_linked_movement_direction_change_is_rejected(self, superuser):
        movement = self._linked_movement(superuser)
        serializer = PocketMovementCreateUpdateSerializer(
            instance=movement, data={'direction': 'out'}, partial=True,
        )
        assert serializer.is_valid(), serializer.errors
        with pytest.raises(ProposalActionError) as exc_info:
            accounting_service.update_record(
                EntityType.POCKET, movement, serializer, superuser,
            )
        assert exc_info.value.code == 'linked_direction_locked'

    def test_linked_movement_delete_cascades_to_income(self, superuser):
        movement = self._linked_movement(superuser)
        income_pk = movement.income_records.get().pk
        with patch.object(accounting_service, '_notify'):
            accounting_service.delete_record(
                EntityType.POCKET, movement, superuser,
            )
        assert not IncomeRecord.objects.filter(pk=income_pk).exists()


@pytest.mark.django_db
class TestObjectReprStatementEntities:
    def _statement(self):
        from datetime import date

        from content.models import CreditCardStatement

        return CreditCardStatement.objects.create(
            card_name='T.C 0064',
            period_date=date(2026, 5, 1),
            purchases_total=Decimal('100000.00'),
        )

    def test_statement_label_combines_card_and_month(self):
        statement = self._statement()

        label = accounting_service.object_repr(EntityType.STATEMENT, statement)

        assert label == 'T.C 0064 — Mayo 2026'

    def test_transaction_label_prefers_the_merchant_name(self):
        from datetime import date

        from content.models import CreditCardTransaction

        tx = CreditCardTransaction.objects.create(
            statement=self._statement(),
            transaction_date=date(2026, 5, 10),
            raw_description='PAYU*NETFLIX 990011',
            merchant_name='Netflix',
            amount=Decimal('26900.00'),
        )

        label = accounting_service.object_repr(EntityType.STATEMENT_TX, tx)

        assert label == 'Netflix'

    def test_transaction_label_falls_back_to_the_raw_description(self):
        from datetime import date

        from content.models import CreditCardTransaction

        tx = CreditCardTransaction.objects.create(
            statement=self._statement(),
            transaction_date=date(2026, 5, 11),
            raw_description='RARO SAS BOGOTA',
            amount=Decimal('50000.00'),
        )

        label = accounting_service.object_repr(EntityType.STATEMENT_TX, tx)

        assert label == 'RARO SAS BOGOTA'

    def test_merchant_alias_label_uses_the_match_text(self):
        from content.models import MerchantAlias

        alias = MerchantAlias.objects.create(
            match_text='PAYU*NETFLIX',
            merchant_name='Netflix',
            default_category='software',
        )

        label = accounting_service.object_repr(
            EntityType.MERCHANT_ALIAS, alias,
        )

        assert label == 'PAYU*NETFLIX'


@pytest.mark.django_db
class TestMissingRecordIds:
    """The lookup behind the bulk endpoints' 409."""

    def test_reports_only_the_ids_with_no_row(self, superuser):
        income = accounting_service.create_record(
            EntityType.INCOME, valid_serializer(income_payload()), superuser,
        )

        missing = accounting_service.missing_record_ids(
            EntityType.INCOME, [income.pk, 999998, 999999],
        )

        assert missing == [999998, 999999]

    def test_says_nothing_is_missing_when_every_id_resolves(self, superuser):
        income = accounting_service.create_record(
            EntityType.INCOME, valid_serializer(income_payload()), superuser,
        )

        assert accounting_service.missing_record_ids(
            EntityType.INCOME, [income.pk],
        ) == []

    def test_bulk_assign_client_itself_stays_lenient(
        self, superuser, make_client_profile,
    ):
        # The strictness lives in the view. This service is also called by
        # collection_account_create_service with a pk it already fetched and
        # locked, so raising here would break a caller that never asked for it.
        income = accounting_service.create_record(
            EntityType.INCOME, valid_serializer(income_payload()), superuser,
        )

        updated = accounting_service.bulk_assign_client(
            EntityType.INCOME, [income.pk, 999999], make_client_profile(), superuser,
        )

        assert [record.pk for record in updated] == [income.pk]
