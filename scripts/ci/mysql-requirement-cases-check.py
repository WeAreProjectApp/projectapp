"""Turn requirement discoveries into cases, and back, on an isolated, CI-only MySQL database.

MySQL looks at every step of a deletion and locks rows for real. SQLite does neither, so what this
file proves cannot fail in the pytest suite.
"""
from importlib import import_module
import os
from pathlib import Path
import sys
import threading
import unittest
from uuid import uuid4

BACKEND = Path(__file__).resolve().parents[2] / 'backend'
DATABASE, PRINCIPAL = 'test_projectapp_requirement_cases', 'cases_fixture'
CIPHERTEXT = 'gAAAAABciphertext-preserved'


def configure_fixture():
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        raise SystemExit('Refused: this MySQL fixture only runs in GitHub Actions')
    if os.environ.get('DJANGO_ENV') == 'production' or os.environ.get('DJANGO_SETTINGS_MODULE'):
        raise SystemExit('Refused: inherited settings are not fixture configuration')
    if (BACKEND / '.env').exists():
        raise SystemExit('Refused: the CI checkout must not contain backend/.env')
    sys.path.insert(0, str(BACKEND))

    import django
    from django.conf import settings

    safe = import_module('projectapp.settings_test')
    values = {key: getattr(safe, key) for key in dir(safe) if key.isupper()}
    values['DATABASES'] = {'default': {
        'ENGINE': 'django.db.backends.mysql', 'NAME': DATABASE,
        'USER': PRINCIPAL, 'PASSWORD': os.environ['MYSQL_FIXTURE_PASSWORD'],
        'HOST': '127.0.0.1', 'PORT': '33306', 'OPTIONS': {'charset': 'utf8mb4'},
    }}
    settings.configure(**values)
    django.setup()


def verify_fixture():
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute('SELECT DATABASE(), CURRENT_USER(), VERSION()')
        database, principal, version = cursor.fetchone()
    if database != DATABASE or not principal.startswith(f'{PRINCIPAL}@') or not version.startswith('8.4.'):
        raise SystemExit('Refused: unexpected fixture database, principal or engine')


def upgrade():
    """Fill the tables of the previous version and let the migrations convert them."""
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor

    executor = MigrationExecutor(connection)
    latest = executor.loader.graph.leaf_nodes()
    previous = [('accounts', '0099_requirement_test_data'), *(node for node in latest if node[0] != 'accounts')]
    executor.migrate(previous)
    fill(executor.loader.project_state(previous).apps)
    MigrationExecutor(connection).migrate(latest)


def fill(apps):
    """Three discoveries as one text, with the same data and labels at every level that could hold them."""
    from accounts.tests.requirement_test_data_helpers import LIBRARY

    def model(name, app='accounts'):
        return apps.get_model(app, name).objects

    for title in ('Round trip', 'Deleted', 'Signed'):
        proposal = model('BusinessProposal', 'content').create(
            title=title, slug=title.lower().replace(' ', '-'), client_name='Biblioteca ficticia', status='negotiating',
            requirements_discovery={'schema_version': 1, 'markdown': LIBRARY})
        catalog = model('RequirementCatalog').create(proposal=proposal)
        category = model('RequirementCategory').create(catalog=catalog, key='roles', name='Roles')
        reader = model('RequirementSubcategory').create(category=category, key='lector', name='Lector')
        for number, owner in enumerate(({'catalog': catalog}, {'category': category}, {'subcategory': reader},
                                        {'proposal': proposal, 'req_id': 'REQ-002'})):
            model('RequirementTestData').create(entries=[
                {'id': uuid4().hex, 'group': 1, 'label': 'Cuenta', 'value': f'ñandú {number} 📚', 'password_encrypted': CIPHERTEXT},
                {'id': uuid4().hex, 'group': 2, 'label': 'Dónde', 'value': 'Catálogo\nBuscar'}], **owner)
        for code in ('REQ-001', 'REQ-002'):
            model('RequirementAssignment').create(proposal=proposal, req_id=code, subcategory=reader, source='manual')
        if title == 'Signed':
            model('ProposalDocument', 'content').create(proposal=proposal, document_type='legal_annex', title='Anexo ficticio')


def together(*jobs):
    """Run every job at once, each with its own connection, and return how each one ended."""
    from django.db import connection

    start, ended = threading.Barrier(len(jobs)), [None] * len(jobs)

    def run(index, job):
        try:
            start.wait(timeout=30)
            ended[index] = job()
        except Exception as error:  # What it raised is the result under test.
            ended[index] = error
        finally:
            connection.close()

    threads = [threading.Thread(target=run, args=pair) for pair in enumerate(jobs)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    return ended


def checks():
    from django.contrib.auth import get_user_model
    from django.db import IntegrityError, OperationalError, transaction

    from accounts.models import (
        RequirementAssignment, RequirementCase, RequirementCaseVersion, RequirementCatalog, RequirementDatum, RequirementSection,
        RequirementSignedCopy, RequirementTestData,
    )
    from accounts.services import requirement_cases as cases, requirement_conversion as conversion
    from accounts.services import requirement_test_data as test_data
    from accounts.services.delivery_access import DeliveryConflict
    from accounts.services.delivery_workflow import mutate_node
    from accounts.tests.delivery_helpers import build_delivery_context, version
    from accounts.tests.requirement_category_helpers import classify, labels
    from accounts.tests.requirement_conversion_helpers import seen_before
    from accounts.tests.requirement_test_data_helpers import LIBRARY, classified, library, roles
    from content.models import BusinessProposal
    from content.services import discovery_document as document

    actor = get_user_model().objects.create_superuser('cases-fixture', 'cases@example.test', 'fixture')

    def said(proposal):
        return {row['code']: row for row in cases.of(proposal)['cases']}

    def write(proposal, *changes, **extra):
        return cases.write(actor, {'request_id': uuid4().hex, 'changes': list(changes), **extra}, proposal)

    def update(proposal, code, **fields):
        return {'mode': 'update', 'code': code, 'if_match': cases.etag(said(proposal)[code]), **fields}

    def data(**owner):
        return list(RequirementDatum.objects.filter(**owner).values_list('group', 'label', 'value', 'password_encrypted'))

    class MySQLRequirementCasesTests(unittest.TestCase):
        maxDiff = None

        def test_migration_keeps_every_part(self):
            proposal = BusinessProposal.objects.get(title='Round trip')
            before, after = seen_before(proposal), said(proposal)
            self.assertEqual(list(after), list(before))
            for code, row in after.items():
                self.assertEqual([row[name] for name in document.CONTENT], [before[code][name] for name in document.CONTENT])
                self.assertEqual([entry[1:3] for entry in data(case_version=row['version'])],
                                 [(entry['label'], entry['value']) for entry in before[code]['test_data']])
            reader = RequirementCatalog.objects.get(proposal=proposal).categories.get().subcategories.get()
            self.assertEqual(data(subcategory=reader), [(1, 'Cuenta', 'ñandú 2 📚', CIPHERTEXT), (2, 'Dónde', 'Catálogo\nBuscar', '')])
            self.assertEqual(set(RequirementAssignment.objects.filter(proposal=proposal).values_list('case__code', flat=True)),
                             {'REQ-001', 'REQ-002'})

        def test_signed_text_keeps_its_bytes(self):
            self.assertEqual(RequirementSignedCopy.objects.get(proposal__title='Signed').markdown, LIBRARY)

        def test_edits_survive_going_back_and_forward(self):
            proposal = classified(actor, library())
            write(proposal, update(proposal, 'REQ-002', expected_result='Queda en la fila tres días 📚', internal_notes='Acta del 12'))
            account = test_data.write(actor, {
                'if_match': test_data.current_etag(proposal), 'request_id': uuid4().hex,
                'changes': [{'category': 'roles', 'subcategory': 'lector', 'mode': 'add', 'entries': [{'label': 'Cuenta', 'value': 'ana'}]}],
            }, proposal) and RequirementDatum.objects.get(subcategory__category__catalog__proposal=proposal)
            test_data.write(actor, {'if_match': test_data.current_etag(proposal), 'request_id': uuid4().hex,
                                    'changes': [{'req_id': 'REQ-002', 'mode': 'point', 'ids': [str(account.pk)]}]}, proposal)
            before, rows = said(proposal), data(case_version=said(proposal)['REQ-001']['version'])

            conversion.restore()
            self.assertEqual(seen_before(proposal)['REQ-002']['expected_result'], 'Queda en la fila tres días 📚')
            self.assertEqual([entry['value'] for entry in RequirementTestData.objects.get(
                subcategory__category__catalog__proposal=proposal).entries], ['ana'])
            conversion.convert()

            self.assertEqual(said(proposal), before)
            self.assertEqual(data(case_version=before['REQ-001']['version']), rows)
            self.assertEqual(list(RequirementCase.objects.get(proposal=proposal, code='REQ-002').pointed_data.all()), [account])

        def test_a_converted_proposal_can_be_deleted(self):
            proposal = BusinessProposal.objects.get(title='Deleted')
            pk = proposal.pk
            proposal.delete()
            for model in (RequirementCase, RequirementSection, RequirementCatalog, RequirementTestData):
                self.assertFalse(model.objects.filter(proposal=pk).exists(), model.__name__)

        def test_a_guide_with_categories_can_be_deleted(self):
            with transaction.atomic():
                context = build_delivery_context()
            roles(context.admin, {'project': context.project})
            classify(context.admin, {'project': context.project}, context.second.pk, labels(('roles', 'lector')))
            mutate_node(context.project.pk, context.admin, 'requirements', {'expected_version': version(context)},
                        context.second.pk, delete=True)
            self.assertFalse(type(context.second).objects.filter(pk=context.second.pk).exists())

        def test_two_people_in_one_case(self):
            proposal = library()
            first, second = (update(proposal, 'REQ-002', title=title) for title in ('Pedir un libro', 'Apartar un libro'))
            ended = together(lambda: write(proposal, first), lambda: write(proposal, second))
            refused = [end for end in ended if isinstance(end, DeliveryConflict)]
            self.assertEqual([end.detail['code'] for end in refused], ['stale_case'], ended)
            self.assertIn(said(proposal)['REQ-002']['title'], ('Pedir un libro', 'Apartar un libro'))
            self.assertEqual(said(proposal)['REQ-002']['edition'], 2)

        def test_people_in_different_cases_at_once(self):
            proposal = classified(actor, library())
            changes = [update(proposal, code, title=f'Título de {code}') for code in ('REQ-001', 'REQ-002', 'REQ-003')]
            ended = together(*(lambda change=change: write(proposal, change) for change in changes),
                             lambda: classify(actor, {'proposal': proposal}, 'REQ-003', labels(('roles', 'lector')), mode='add'))
            self.assertFalse([end for end in ended if isinstance(end, OperationalError)], ended)
            self.assertEqual([row['title'] for row in said(proposal).values()],
                             ['Título de REQ-001', 'Título de REQ-002', 'Título de REQ-003'], ended)

        def test_two_new_cases_never_share_a_code(self):
            proposal = library()
            ended = together(*(lambda title=title: write(proposal, {'mode': 'add', 'title': title}) for title in ('Uno', 'Dos')))
            self.assertEqual(sorted(end['added'][0] for end in ended), ['REQ-004', 'REQ-005'], ended)

        def test_the_database_refuses_what_makes_no_sense(self):
            proposal = library()
            version_id = said(proposal)['REQ-001']['version']
            catalog = RequirementCatalog.objects.create(proposal=proposal)
            for wrong in ({}, {'catalog': catalog, 'case_version_id': version_id}):
                with self.assertRaises((IntegrityError, OperationalError)), transaction.atomic():
                    RequirementDatum.objects.create(label='Sala', **wrong)
            with self.assertRaises((IntegrityError, OperationalError)), transaction.atomic():
                RequirementCaseVersion.objects.create(case_id=said(proposal)['REQ-001']['pk'], number=2, title='Sin nota')

    suite = unittest.defaultTestLoader.loadTestsFromTestCase(MySQLRequirementCasesTests)
    return unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful()


if __name__ == '__main__':
    configure_fixture()
    verify_fixture()
    upgrade()
    raise SystemExit(0 if checks() else 1)
