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


def disposable_key():
    """Some of the test data are passwords. Their key is made here, for this process alone, and nothing stores it."""
    from cryptography.fernet import Fernet

    os.environ['PROJECT_ACCESS_CIPHER_KEY'] = Fernet.generate_key().decode()


def configure_fixture():
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        raise SystemExit('Refused: this MySQL fixture only runs in GitHub Actions')
    if os.environ.get('DJANGO_ENV') == 'production' or os.environ.get('DJANGO_SETTINGS_MODULE'):
        raise SystemExit('Refused: inherited settings are not fixture configuration')
    if (BACKEND / '.env').exists():
        raise SystemExit('Refused: the CI checkout must not contain backend/.env')
    sys.path.insert(0, str(BACKEND))
    disposable_key()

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
    from contextlib import redirect_stderr
    from io import StringIO

    from django.contrib.auth import get_user_model
    from django.core.management import call_command
    from django.db import IntegrityError, OperationalError, transaction

    from accounts.models import (
        Requirement, RequirementAssignment, RequirementCase, RequirementCaseVersion, RequirementCatalog, RequirementDatum,
        RequirementSection, RequirementSignedCopy, RequirementTestData,
    )
    from accounts.services import requirement_cases as cases, requirement_conversion as conversion
    from accounts.services import requirement_test_data as test_data, requirement_versions as versions
    from accounts.services.delivery_access import DeliveryConflict
    from accounts.services.delivery_workflow import mutate_node
    from accounts.tests.delivery_helpers import build_delivery_context, version
    from accounts.tests.requirement_category_helpers import classify, labels
    from accounts.tests.requirement_conversion_helpers import entry, keep, label, old_data, old_label, old_library, old_text, seen_before
    from accounts.tests.requirement_delivery_helpers import (
        answer, approved, client_reading, library_project, place, prepare, published, version_data,
    )
    from accounts.tests.requirement_test_data_helpers import LIBRARY, case, classified, library, roles
    from content.models import BusinessProposal
    from content.services import discovery_document as document

    actor = get_user_model().objects.create_superuser('cases-fixture', 'cases@example.test', 'fixture')

    def said(proposal):
        return {row['code']: row for row in cases.of(proposal)['cases']}

    def write(proposal, *changes, **extra):
        return cases.write(actor, {'request_id': uuid4().hex, 'changes': list(changes), **extra}, proposal)

    def update(proposal, code, **fields):
        return {'mode': 'update', 'code': code, 'if_match': cases.etag(said(proposal)[code]), **fields}

    def own(build):
        """A project with people of its own: this database keeps whatever each check leaves."""
        with transaction.atomic():
            context = build()
            for person in (context.admin, context.client):
                person.username = person.email = f'{uuid4().hex}@example.test'
                person.save(update_fields=['username', 'email'])
        return context

    def asked(write):
        """The mark that the first call leaves for whoever confirms it. Nothing is saved until then."""
        try:
            write()
        except cases.ConfirmationRequired as question:
            return {'confirm': True, 'preview_hash': str(question.detail['preview_hash'])}
        raise AssertionError('It was saved without asking')

    def why(end):
        """The code of a refusal, or None. A deadlock has none, so it shows itself."""
        return getattr(end, 'detail', {'code': repr(end)})['code'] if isinstance(end, Exception) else None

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

        def converted(self):
            """A discovery that became cases with everything that a deployment can find: data and labels at every level."""
            proposal = old_library()
            roles(actor, {'proposal': proposal})
            groups = {row.key: row for row in RequirementCatalog.objects.get(proposal=proposal).categories.get(key='roles').subcategories.all()}
            keep(entry('Cuenta', 'ana 📚', password=CIPHERTEXT), subcategory=groups['lector'])
            label(proposal, 'REQ-002', groups['lector'])
            conversion.convert()
            return proposal, groups

        def deploy(self):
            told = StringIO()
            with redirect_stderr(told):
                call_command('migrate', verbosity=0, interactive=False)
            return told.getvalue()

        def test_what_the_previous_version_wrote_arrives_once(self):
            proposal, groups = self.converted()
            old_text(proposal, 'Queda en la fila.', 'Queda en la fila dos días 📚')
            old_data(entry('Cuenta', 'leo ñ', password=CIPHERTEXT), subcategory=groups['lector'])
            old_label(proposal, 'REQ-002', away=groups['lector'], to=groups['bibliotecario'])

            seen = []
            for _ in range(3):
                self.assertEqual(self.deploy(), '')
                seen.append((said(proposal), data(subcategory=groups['lector']), proposal.change_logs.count()))

            self.assertEqual(seen[0], seen[2])
            self.assertEqual(seen[0][0]['REQ-002']['expected_result'], 'Queda en la fila dos días 📚')
            self.assertEqual(seen[0][1], [(1, 'Cuenta', 'leo ñ', CIPHERTEXT)])
            self.assertEqual(list(RequirementAssignment.objects.filter(proposal=proposal).values_list('case__code', 'subcategory__key')),
                             [('REQ-002', 'bibliotecario')])

        def test_going_back_on_purpose_and_forward(self):
            proposal, _ = self.converted()
            write(proposal, update(proposal, 'REQ-001', title='Encontrar un libro'))
            conversion.restore()
            old_text(proposal, 'Queda en la fila.', 'Queda en la fila dos días')
            self.assertEqual(self.deploy(), '')
            write(proposal, update(proposal, 'REQ-002', expected_result='Queda en la fila cinco días'))

            conversion.convert()

            self.assertEqual((said(proposal)['REQ-001']['title'], said(proposal)['REQ-002']['expected_result']),
                             ('Encontrar un libro', 'Queda en la fila cinco días'))

        def test_nothing_is_written_when_both_versions_wrote(self):
            proposal, _ = self.converted()
            old_text(proposal, 'Queda en la fila.', 'Queda en la fila dos días')
            write(proposal, update(proposal, 'REQ-001', title='Encontrar un libro'))
            before = said(proposal), seen_before(proposal)

            told = self.deploy()

            self.assertIn(f'Propuesta {proposal.pk}: ', told)
            self.assertIn('REQ-001, REQ-002', told)
            self.assertEqual((said(proposal), seen_before(proposal)), before)
            shown = StringIO()
            call_command('requirement_cases', 'keep', proposal=proposal.pk, form='previous', stdout=shown)
            self.assertEqual((said(proposal), seen_before(proposal)), before)
            mark = shown.getvalue().split('--confirm ')[1].strip()
            call_command('requirement_cases', 'keep', proposal=proposal.pk, form='previous', confirm=mark, stdout=StringIO())
            self.assertEqual((said(proposal)['REQ-001']['title'], said(proposal)['REQ-002']['expected_result']),
                             ('Buscar un libro', 'Queda en la fila dos días'))
            self.assertEqual(self.deploy(), '')

        def test_a_converted_proposal_can_be_deleted(self):
            proposal = BusinessProposal.objects.get(title='Deleted')
            pk = proposal.pk
            proposal.delete()
            for model in (RequirementCase, RequirementSection, RequirementCatalog, RequirementTestData):
                self.assertFalse(model.objects.filter(proposal=pk).exists(), model.__name__)

        def test_a_guide_with_categories_can_be_deleted(self):
            context = own(build_delivery_context)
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

        def test_an_approval_and_a_change_at_once(self):
            """Nobody approves a text that he did not read, nor changes one that was approved. Whoever arrives second is told."""
            for _ in range(5):
                context = published(own(library_project))
                seen = case(client_reading(context), 'REQ-002')['delivery']
                wanted = update(context.proposal, 'REQ-002', expected_result='Queda en la fila dos días 📚')
                confirmed = asked(lambda: write(context.proposal, wanted))
                ended = together(lambda: answer(context, read=seen), lambda: write(context.proposal, wanted, **confirmed))
                self.assertIn((*map(why, ended), place(context).review_status, said(context.proposal)['REQ-002']['expected_result']), [
                    (None, 'case_approved', 'approved', 'Queda en la fila tres días.'),
                    ('case_changed', None, 'in_review', 'Queda en la fila dos días 📚')], ended)

        def test_two_people_writing_another_version(self):
            context = approved(own(library_project))
            wanted = [version_data(context, content={'expected_result': f'Queda en la fila {days} días.'}) for days in (2, 4)]
            confirmed = [{**row, **asked(lambda row=row: versions.create(actor, row, context.proposal))} for row in wanted]
            ended = together(*(lambda row=row: versions.create(actor, row, context.proposal) for row in confirmed))
            self.assertEqual(sorted(map(str, map(why, ended))), ['None', 'version_exists'], ended)
            self.assertEqual((place(context).version, place(context).review_status), (2, 'in_review'))

        def test_two_people_preparing_a_delivery(self):
            context = own(library_project)
            ended = together(lambda: prepare(context), lambda: prepare(context))
            self.assertFalse([end for end in ended if isinstance(end, (OperationalError, IntegrityError))], ended)
            self.assertEqual(list(Requirement.objects.filter(case__proposal=context.proposal).order_by('order').values_list('key', flat=True)),
                             ['REQ-001', 'REQ-002', 'REQ-003'], ended)

        def test_a_delivery_goes_back_to_guides_written_by_hand(self):
            context = approved(own(library_project))
            conversion.restore()
            rows = Requirement.objects.filter(stage__phase__scope__contract__project=context.project).order_by('order')
            self.assertEqual(list(rows.values_list('key', 'title', 'review_status', 'case')), [
                ('REQ-001', 'Buscar un libro', 'in_review', None), ('REQ-002', 'Reservar un libro prestado', 'approved', None),
                ('REQ-003', 'Registrar una devolución', 'in_review', None)])
            self.assertEqual(rows.get(key='REQ-002').guide['steps'], ['Abre el libro prestado.', 'Pulsa «Reservar».'])

        def test_a_place_never_says_what_is_not_true(self):
            context = published(own(library_project))
            for wrong in ({'title': 'Un texto'}, {'review_status': 'approved'}, {'approved_version': 1}):
                with self.assertRaises((IntegrityError, OperationalError)), transaction.atomic():
                    Requirement.objects.filter(pk=place(context).pk).update(**wrong)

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
