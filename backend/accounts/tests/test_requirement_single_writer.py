"""Cases have one writer, and nobody reads how a discovery was kept before it became data."""
import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SERVICE, CONVERSION = 'accounts/services/requirement_cases.py', 'accounts/services/requirement_conversion.py'
MARKS = 'accounts/services/requirement_forms.py'  # The part of the conversion that tells which form changed.
MODELS = {'RequirementCase', 'RequirementCaseVersion'}
RELATIONS = {'requirement_cases', 'case_version'}  # From a proposal and from a datum.
WRITES = {'create', 'bulk_create', 'update', 'bulk_update', 'delete', 'get_or_create', 'update_or_create', 'save'}


def sources():
    """The code that runs in the application, with the tree of each file."""
    for path in sorted(ROOT.rglob('*.py')):
        name = path.relative_to(ROOT).as_posix()
        if not {'tests', 'migrations', 'venv', 'node_modules'} & set(path.parts):
            yield name, ast.parse(path.read_text(encoding='utf-8'))


def chain(node):
    """Every name of an expression such as ``Case.objects.filter(...).delete``."""
    while isinstance(node, (ast.Attribute, ast.Call, ast.Subscript)):
        if isinstance(node, ast.Attribute):
            yield node.attr
        node = node.func if isinstance(node, ast.Call) else node.value
    if isinstance(node, ast.Name):
        yield node.id


def writes_cases(tree):
    known = MODELS | {alias.asname for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
                      for alias in node.names if alias.name in MODELS and alias.asname}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            names = list(chain(node.func))
            built = names[0] in known if names else False
            written = names and names[0] in WRITES and (known | RELATIONS) & {*names[1:]} and 'through' not in names
            asked = names and names[0] == 'get_model' and any(isinstance(arg, ast.Constant) and str(arg.value).split('.')[-1] in MODELS for arg in node.args)
            if built or written or asked:
                yield node.lineno
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and 'accounts_requirementcase' in node.value:
            yield node.lineno


def reads_the_old_form(tree):
    for node in ast.walk(tree):
        if (isinstance(node, ast.Attribute) and node.attr in {'requirements_discovery', 'RequirementTestData'}
                or isinstance(node, ast.keyword) and node.arg == 'requirements_discovery'
                or isinstance(node, ast.Name) and node.id == 'RequirementTestData'):
            yield getattr(node, 'lineno', None)


# Con un solo sitio que escribe, lo firmado y lo aprobado se cuidan en un solo sitio.
def test_only_the_service_and_the_conversion_write_cases():
    writers = {name for name, tree in sources() if any(writes_cases(tree))}

    assert writers == {SERVICE, CONVERSION, 'accounts/models_requirement_cases.py'}


# El recorrido reconoce cada forma de escribir por fuera: con el modelo, con otro nombre, por la relación, pedido por su nombre o con SQL.
@pytest.mark.parametrize('code', [
    'from accounts.models import RequirementCase as Case\nCase.objects.filter(pk=1).update(code="x")',
    'from accounts import models\nmodels.RequirementCaseVersion(case=1).save()', 'proposal.requirement_cases.all().delete()',
    'apps.get_model("accounts", "RequirementCase").objects.create()', 'cursor.execute("UPDATE accounts_requirementcaseversion SET title = 1")',
], ids=['alias', 'module', 'relation', 'by name', 'sql'])
def test_every_way_of_writing_a_case_is_noticed(code):
    assert list(writes_cases(ast.parse(code)))


# La forma anterior se queda quieta: si alguien la leyera vería el levantamiento viejo.
def test_only_the_conversion_reads_the_old_form():
    readers = {name for name, tree in sources() if any(reads_the_old_form(tree))}

    assert readers == {CONVERSION, MARKS}
