"""The invented library the way it was kept before its discovery became data."""
from hashlib import sha256
from io import StringIO
from uuid import uuid4

from django.core.management import call_command

from accounts.models import RequirementAssignment, RequirementTestData
from accounts.tests.requirement_test_data_helpers import LIBRARY
from content.models import BusinessProposal, ProposalChangeLog
from content.services import proposal_requirements_grammar as grammar
from content.services.proposal_requirements_guide import current_grammar


def revision(text):
    """The fingerprint that the history kept of a text."""
    return sha256(f'1\0{text}'.encode()).hexdigest()


def old_library(text=LIBRARY, **extra):
    """A proposal whose discovery is one text, with the note that its last change left in the history."""
    proposal = BusinessProposal.objects.create(
        title='Biblioteca del Parque', client_name='Biblioteca ficticia', status='negotiating',
        requirements_discovery={'schema_version': 1, 'markdown': text}, **extra)
    ProposalChangeLog.objects.create(proposal=proposal, change_type='updated', actor_type='seller',
                                     field_name='requirements_discovery', new_value=revision(text))
    return proposal


def entry(label, value='', group=1, password=''):
    return {'id': uuid4().hex, 'group': group, 'label': label, 'value': value,
            **({'password_encrypted': password} if password else {})}


def keep(*entries, **owner):
    """Data saved apart from the text, at one level or for one requirement."""
    return RequirementTestData.objects.create(entries=list(entries), **owner)


def label(proposal, req_id, subcategory):
    return RequirementAssignment.objects.create(proposal=proposal, req_id=req_id, subcategory=subcategory, source='manual')


# ── What the previous version does while it is installed again. It only knows its own form. ──

def old_text(proposal, before, after):
    proposal.refresh_from_db()
    text = proposal.requirements_discovery['markdown']
    assert before in text
    BusinessProposal.objects.filter(pk=proposal.pk).update(
        requirements_discovery={'schema_version': 1, 'markdown': text.replace(before, after)})
    proposal.refresh_from_db()


def old_data(*entries, **owner):
    RequirementTestData.objects.update_or_create(**owner, defaults={'entries': list(entries)})


def old_label(proposal, req_id, *, away=None, to=None):
    """It deletes the row that both versions share, and the one that it creates only names the code."""
    if away:
        RequirementAssignment.objects.get(proposal=proposal, req_id=req_id, subcategory=away).delete()
    if to:
        label(proposal, req_id, to)


def seen_before(proposal):
    """What the previous version reads: each requirement of the text, with the data that count for it."""
    proposal.refresh_from_db()
    kept = dict(RequirementTestData.objects.filter(proposal=proposal).values_list('req_id', 'entries'))
    text = (proposal.requirements_discovery or {}).get('markdown', '')
    return {row['id']: {**row, 'test_data': kept.get(row['id'], row['test_data'])} for row in grammar.cases(text, current_grammar())}


# ── Whoever looks after the server and has to choose ──

def ask(form, **options):
    """Ask for one of the two versions, and return what the command says."""
    told = StringIO()
    call_command('requirement_cases', 'keep', form=form, stdout=told, **options)
    return told.getvalue()


def seen(told):
    return told.split('--confirm ')[1].split()[0]


def decide(form, **subject):
    """Choose the way a person does: read what would be deleted, and repeat the order with the mark that came with it."""
    told = ask(form, **subject)
    ask(form, confirm=seen(told), **subject)
    return told
