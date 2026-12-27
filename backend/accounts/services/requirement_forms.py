"""The two forms of a discovery, and which of them changed since both said the same.

Going back to the previous version and forward again leaves both in the database: the form that version reads,
which is a text with its data and its labels, and the cases. Whatever leaves them saying the same notes a mark
of each one. Later the marks say which form moved, so nobody steps on something that only exists in the other.

The labels are rows that both versions share: whoever deletes one deletes it for both. So only the ones that a
single version wrote count for its form. What a conversion never touches, such as the internal notes of a case or
the data that it points to, does not count either.

A text or a datum may hold a password, so a mark is keyed with the secret of the server and nobody can guess one
from the history.
"""
import json
from dataclasses import dataclass
from types import SimpleNamespace

from django.conf import settings
from django.db import connection
from django.db.models import Exists, OuterRef, Q
from django.utils.crypto import constant_time_compare, salted_hmac

from content.services import discovery_document as document
from content.services import proposal_requirements_grammar as grammar

STATE = 'requirement_cases'
CONVERTED, RESTORED = 'converted', 'restored'
LEVELS = {'catalog': 'catalog', 'category': 'category__catalog', 'subcategory': 'subcategory__category__catalog'}
DATUM = ('group', 'label', 'value', 'password_encrypted')
_SALT = 'requirement-forms'
_TABLES = {
    'accounts': ('ContractSignatureEvidence', 'RequirementAssignment', 'RequirementCase', 'RequirementCaseVersion',
                 'RequirementCatalog', 'RequirementCategoryEvent', 'RequirementDatum', 'RequirementSection',
                 'RequirementSignedCopy', 'RequirementTestData'),
    'content': ('BusinessProposal', 'Document', 'ProposalChangeLog'),
}


def tables(registry=None, *, ready=None):
    """The models of a migration, or the ones in use. ``ready``: whether the tables of the cases exist already."""
    if registry is None:
        from django.apps import apps as registry
    found = SimpleNamespace(**{name: registry.get_model(app, name) for app, names in _TABLES.items() for name in names})
    found.ready = found.RequirementCase._meta.db_table in connection.introspection.table_names() if ready is None else ready
    return found


def text_of(proposal):
    content = proposal.requirements_discovery or {}
    return content.get('schema_version', grammar.SCHEMA_VERSION), content.get('markdown', '')


def facts(entries):
    return [[entry['group'], entry['label'], entry['value'], entry.get('password_encrypted', '')] for entry in entries]


def saved(t, proposal):
    """What the tables say of a proposal, read without any of the services."""
    newer = t.RequirementCaseVersion.objects.filter(case=OuterRef('case'), number__gt=OuterRef('number'))
    versions = t.RequirementCaseVersion.objects.filter(~Exists(newer), case__proposal=proposal, case__withdrawn_at=None)
    fields = ('case__code', 'case__position', *document.CONTENT, *(f'case__{name}' for name in (*document.TEAM, 'internal_notes')))
    data = {}
    for version, *row in t.RequirementDatum.objects.filter(case_version__in=versions).order_by('position', 'pk').values_list('case_version', *DATUM):
        data.setdefault(version, []).append(dict(zip(DATUM, row)))
    cases = [{**{name.removeprefix('case__'): row[name] for name in fields}, 'test_data': data.get(row['pk'], [])}
             for row in versions.order_by('case__position').values('pk', *fields)]
    return document.placed({'cases': cases, 'sections': list(t.RequirementSection.objects.filter(proposal=proposal).order_by(
        'position').values('position', 'level', 'title', 'body'))})


def mark(form):
    """A fingerprint that only this server can repeat. A form that does not exist has none."""
    return None if form is None else _keyed(form, settings.SECRET_KEY)


def _keyed(form, secret):
    return salted_hmac(_SALT, json.dumps(form, sort_keys=True, ensure_ascii=False, default=str), secret=secret, algorithm='sha256').hexdigest()


def _same(kept, form):
    if kept is None or form is None:
        return kept is form
    return any(constant_time_compare(kept, _keyed(form, secret)) for secret in (settings.SECRET_KEY, *settings.SECRET_KEY_FALLBACKS))


@dataclass
class Discovery:
    """The discovery of one proposal, in both forms."""

    t: object
    proposal: object
    option = 'proposal'

    @property
    def pk(self):
        return self.proposal.pk

    @property
    def name(self):
        return f'Propuesta {self.pk}'

    def lock(self):
        """Read the proposal again after taking its turn: the previous version could be writing on it."""
        self.proposal = self.t.BusinessProposal.objects.select_for_update().get(pk=self.pk)

    def previous(self):
        version, markdown = text_of(self.proposal)
        data = [[code, facts(entries)] for code, entries in self.t.RequirementTestData.objects.filter(
            proposal=self.proposal).order_by('req_id').values_list('req_id', 'entries')]
        # A label whose case is not in the text any more classifies nothing, and moving it is not writing.
        codes = [code for code, _ in grammar.requirement_rows(markdown)]
        labels = self._labels(self.only_previous().filter(req_id__in=codes), 'req_id')
        return [version, markdown, data, labels] if markdown or data else None

    def cases(self):
        if not self.t.ready:
            return None
        parts, labels = saved(self.t, self.proposal), self._labels(self.only_cases(), 'case__code')
        rows = [[row['code'], *(row[name] for name in (*document.CONTENT, *document.TEAM)), facts(row['test_data'])] if 'code' in row
                else [row['level'], row['title'], row['body']] for row in document.ordered(parts)]
        return [rows, labels] if rows or labels else None

    def only_previous(self):
        """The labels that the previous version wrote and no case has yet."""
        rows = self.t.RequirementAssignment.objects.filter(proposal=self.proposal)
        return rows.filter(case=None) if self.t.ready else rows

    def only_cases(self):
        """The labels that somebody gave to a case and the previous version does not see."""
        return self.t.RequirementAssignment.objects.filter(case__proposal=self.proposal, proposal=None)

    @staticmethod
    def _labels(rows, code):
        return [list(row) for row in rows.order_by(code, 'subcategory').values_list(code, 'subcategory')]

    def last(self):
        return self.t.ProposalChangeLog.objects.filter(proposal=self.proposal, field_name=STATE).order_by('-pk').first()

    def marks(self):
        last = self.last()
        return json.loads(last.old_value) if last else {}

    def note(self, state, description):
        self.t.ProposalChangeLog.objects.create(
            proposal=self.proposal, change_type='updated', actor_type='system', field_name=STATE, new_value=state,
            old_value=json.dumps({'previous': mark(self.previous()), 'cases': mark(self.cases())}), description=description)


@dataclass
class Levels:
    """The test data that the cases of a catalog share, in both forms."""

    t: object
    catalog: object
    option = 'catalog'

    @property
    def pk(self):
        return self.catalog.pk

    @property
    def name(self):
        return f'Catálogo {self.pk}'

    def lock(self):
        self.catalog = self.t.RequirementCatalog.objects.select_for_update().get(pk=self.pk)

    def by_owner(self, side):
        """The data of each level that has any, by the key that names its owner."""
        found = {}
        for name, path in LEVELS.items():
            if side == 'previous':
                rows = self.t.RequirementTestData.objects.filter(**{path: self.catalog}).values_list(f'{name}_id', 'entries')
                found.update({(f'{name}_id', pk): entries for pk, entries in rows if entries})
            else:
                for row in self.t.RequirementDatum.objects.filter(**{path: self.catalog}).order_by('position', 'pk').values('pk', f'{name}_id', *DATUM):
                    found.setdefault((f'{name}_id', row.pop(f'{name}_id')), []).append(row)
        return found

    def _form(self, side):
        return [[*owner, facts(entries)] for owner, entries in sorted(self.by_owner(side).items())] or None

    def previous(self):
        return self._form('previous')

    def cases(self):
        return self._form('cases') if self.t.ready else None

    def last(self):
        """Its own notes. A catalog that joined another one gave it its history, with notes that are not of this one."""
        return self.t.RequirementCategoryEvent.objects.filter(
            catalog=self.catalog, action__in=(CONVERTED, RESTORED), detail__catalog=self.pk).order_by('-pk').first()

    def marks(self):
        last = self.last()
        return last.detail if last else {}

    def note(self, state, description=''):
        self.t.RequirementCategoryEvent.objects.create(catalog=self.catalog, action=state, detail={
            'catalog': self.pk, 'previous': mark(self.previous()), 'cases': mark(self.cases())})


def moved(subject):
    """Which forms changed since both said the same, as (previous, cases). What never became cases counts from nothing."""
    marks = subject.marks()
    if _same(marks.get('previous'), subject.previous()):
        # Most of the time nobody wrote with the previous version, and the cases do not have to be read.
        return False, None
    return True, not _same(marks.get('cases'), subject.cases())


def cases_moved(subject):
    return not _same(subject.marks().get('cases'), subject.cases())


def discoveries(t):
    """Every proposal with a discovery in some form."""
    query = ~Q(requirements_discovery={})
    if t.ready:
        query |= Q(pk__in=t.RequirementCase.objects.values('proposal'))
    return [Discovery(t, proposal) for proposal in t.BusinessProposal.objects.filter(query).order_by('pk')]


def subjects(t):
    return [*discoveries(t), *(Levels(t, catalog) for catalog in t.RequirementCatalog.objects.order_by('pk'))]
