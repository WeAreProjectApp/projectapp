"""The functional requirements of a proposal as one document: written from its cases and read into them."""

import re

from django.db import transaction
from django.db.models import Q

from accounts.services import requirement_cases as cases
from accounts.services import requirement_categories as cat
from accounts.services import requirement_test_data as data
from content.services import discovery_categories as overlay
from rest_framework.exceptions import APIException, NotFound, ValidationError

from content.models import BusinessProposal
from content.services import discovery_document as parts
from content.services import proposal_requirements_grammar as grammar
from content.services import proposal_requirements_guide as guide

JSON_KEY = 'requirementsDiscovery'
SCHEMA_VERSION = grammar.SCHEMA_VERSION
REVISION = re.compile(r'^[0-9a-f]{64}$')

class RequirementsDiscoveryConflict(APIException):
    status_code = 409
    default_detail = {
        'detail': 'El levantamiento cambió. Consulta la versión actual y revisa tus cambios.',
        'code': 'stale_requirements_discovery',
    }


def panel_availability(proposal):
    status = BusinessProposal.Status
    if proposal.status in (status.NEGOTIATING, status.ACCEPTED, status.FINISHED):
        return True, 'active_negotiation_or_later'
    if proposal.status in (status.REJECTED, status.EXPIRED) and proposal.change_logs.filter(
        field_name='status',
    ).filter(Q(old_value=status.NEGOTIATING) | Q(new_value=status.NEGOTIATING)).exists():
        return True, 'previous_negotiation'
    return False, 'negotiation_required_for_panel'


def available(proposal):
    return panel_availability(proposal)[0]


def requirement_revisions(proposal):
    """Fingerprint of each case, to tell which ones a document changed."""
    return {case['code']: parts.case_revision(case) for case in cases.of(proposal)['cases']}


class RequirementsMarkupError(ValidationError):
    """Keep numeric line locations alongside the Panel's Markdown error field."""

    def __init__(self, report):
        self.report = report
        messages = [
            f"{item['requirement_id']}: {item['message']}" if item['requirement_id'] else item['message']
            for item in report['diagnostics']
        ]
        super().__init__({'markdown': messages})


def _check_text(markdown):
    if not isinstance(markdown, str) or not markdown.strip():
        raise ValidationError({'markdown': 'Ingresa el Markdown del levantamiento.'})
    if '\x00' in markdown:
        raise ValidationError({'markdown': 'El Markdown contiene un carácter nulo.'})
    try:
        markdown.encode('utf-8')
    except UnicodeEncodeError as exc:
        raise ValidationError({'markdown': 'El Markdown debe poder guardarse en UTF-8.'}) from exc


def validate_markdown(markdown, proposal=None):
    _check_text(markdown)
    config = guide.current_grammar()
    report = _diagnosed(markdown, config, proposal)
    if proposal is not None:
        overlay.extract(markdown, config, cat.catalog_for(cat.owner(proposal)), report, proposal)
    return report


def _diagnosed(markdown, config, proposal):
    """Check the rules of the guide. A case that is still unfinished and comes back as it was is not an error of the document."""
    report = grammar.diagnose(markdown, grammar.category_grammar(config))
    if proposal is not None and not report['valid']:
        saved = requirement_revisions(proposal)
        received = parts.read(markdown, config)['cases']
        grammar.allow_unfinished(report, {case['code'] for case in received if parts.case_revision(case) == saved.get(case['code'])})
    return report


def validate_block(value, proposal=None):
    if not isinstance(value, dict) or value.keys() - {
        'schema_version', 'markdown', 'revision', 'categories_etag', 'confirm', 'preview_hash',
    }:
        raise ValidationError('Usa un objeto con schema_version, markdown y una revision opcional.')
    if type(value.get('schema_version')) is not int or value['schema_version'] not in (1, 2):
        raise ValidationError({'schema_version': 'Usa la versión 1 o 2.'})
    _check_text(value.get('markdown'))
    report = _diagnosed(value['markdown'], guide.current_grammar(), proposal)
    if not report['valid']:
        raise RequirementsMarkupError(report)
    revision = value.get('revision')
    if revision is not None and (not isinstance(revision, str) or not REVISION.fullmatch(revision)):
        raise ValidationError({'revision': 'Usa la revisión devuelta al consultar el levantamiento.'})
    return dict(value)


def _document(proposal, discovery, tags=None):
    return {
        'schema_version': SCHEMA_VERSION, 'markdown': cases.write_document(proposal, discovery, tags=tags),
        'revision': parts.revision(discovery),
    }


def document(proposal):
    """Write the discovery as one document. It is never stored, so it always says what the cases say."""
    discovery = cases.of(proposal)
    return _document(proposal, discovery) if discovery['cases'] else None


def payload(proposal, *, include_categories=True):
    from accounts.services.requirement_conversion import unread
    from accounts.services.requirement_query import rows_for, tree
    catalog = cat.catalog_for(cat.owner(proposal))
    items, rows = rows_for(catalog, None, proposal=proposal)
    discovery = cases.of(proposal)
    tags = overlay.names(proposal, items) if include_categories else None
    panel_enabled, reason = panel_availability(proposal)
    return {
        'proposal_id': proposal.pk,
        'available_in_panel': panel_enabled,
        'panel_availability_reason': reason,
        'document': _document(proposal, discovery, tags) if discovery['cases'] else None, 'requirements': rows,
        'categories_etag': cat.etag(catalog), 'category_tree': tree(items, rows),
        'text_locked': overlay.locked(proposal),
        'previous_version': unread(proposal, catalog),
        'signed_copies': signed_copies(proposal),
        'related_documents': {
            'commercial': {'proposal_id': proposal.pk, 'source': 'sections'},
            'technical': {'proposal_id': proposal.pk, 'source': 'sections.technicalDocument'},
        },
    }


def signed_copies(proposal):
    """What was signed, without its text. Only the team reads it: the original may carry anything."""
    return list(proposal.requirement_signed_copies.values('id', 'signed_at', 'revision'))


def signed_copy(proposal, pk):
    """The exact document that was in force when something was signed, byte by byte."""
    copy = proposal.requirement_signed_copies.filter(pk=pk).first()
    if copy is None:
        raise NotFound('No hay una copia firmada con ese identificador.')
    return {'id': copy.pk, 'signed_at': copy.signed_at, 'revision': copy.revision,
            'schema_version': copy.schema_version, 'markdown': copy.markdown}


@transaction.atomic
def save(proposal, value, *, creating_proposal=False, actor=None):
    """Turn a validated document into cases, while the proposal is locked or being created.

    The document is read once and is not kept. A case is recognized by its code, so whatever the document
    does not mention, such as its internal notes or its test data, stays as it was.
    """
    catalog = cat.catalog_for(cat.owner(proposal, lock=True), lock=True)
    current = cases.of(proposal)
    expected = None if creating_proposal else value.get('revision')
    if expected != (parts.revision(current) if current['cases'] else None):
        raise RequirementsDiscoveryConflict()
    config = guide.current_grammar()
    _check_text(value['markdown'])
    report = _diagnosed(value['markdown'], config, None if creating_proposal else proposal)
    text, assignments = overlay.extract(value['markdown'], config, catalog, report, proposal)
    if not report['valid']:
        raise RequirementsMarkupError(report)
    gone = cases.withdrawn(proposal)
    incoming = _incoming(current, gone, parts.read(text, config))
    cases.check_limits(incoming)
    difference = cases.compare(current, incoming, gone)
    if assignments or (difference['withdrawn'] and cat.tags(cat.axes(catalog), case__proposal=proposal, case__code__in=difference['withdrawn'])):
        cat.check(catalog, value.get('categories_etag'))
    own_data = data.changed_by(proposal, incoming['test_data'])
    stages = cases.settle(proposal, value, current, difference, incoming=incoming, own_data=own_data,
                          leaving=data.missing_from(proposal, incoming['test_data']))
    counts = cases.apply(proposal, current, incoming, difference, actor, catalog)
    # Only a case that was already here can have lost data on purpose. A new one brings its own.
    gained = [code for code in data.replace_from_document(proposal, incoming['test_data'], actor) if code not in difference['added']]
    if assignments:
        edits = cat.change_tags(catalog, actor, assignments, proposal=proposal, source='markdown')
        # The cases that left and those still in the document are disjoint.
        counts = {key: counts.get(key, 0) + value for key, value in edits.items()}
    return {'category_changes': counts, 'aliases': report['aliases'], 'notes_added': incoming['notes_added'],
            'notices': [*data.cut_lists(text, config), *data.brought(gained)], 'delivery': stages}


def changes(proposal, markdown):
    """What a valid document would do to the discovery if somebody sent it now. It writes nothing, and saving asks again."""
    from accounts.services import delivery_cases as deliveries
    config = guide.current_grammar()
    text, _ = overlay.extract(markdown, config, cat.catalog_for(cat.owner(proposal)), _diagnosed(markdown, config, proposal), proposal)
    current, gone = cases.of(proposal), cases.withdrawn(proposal)
    incoming = _incoming(current, gone, parts.read(text, config))
    difference, own_data = cases.compare(current, incoming, gone), data.changed_by(proposal, incoming['test_data'])
    closed = deliveries.approved(proposal)
    titles = {case['code']: case['title'] for case in (*current['cases'], *incoming['cases'])}

    def moved(code):
        return [*(difference['changed'].get(code) or difference['returned'].get(code) or []), *(['test_data'] if code in own_data else [])]

    def listed(codes):
        return [{'req_id': code, 'title': titles[code]} for code in codes]

    arriving, states = {*difference['added'], *difference['returned']}, deliveries.states(proposal, difference['returned'])
    touched = [code for code in titles if code not in arriving and (moved(code) or code in difference['internal'])]
    return {
        'added': listed(difference['added']),
        # The client had seen it before it was withdrawn, and reads it again as soon as this is saved.
        'returned': [{**row, 'parts': moved(row['req_id']), 'status': states.get(row['req_id'])} for row in listed(difference['returned'])],
        'withdrawn': [
            {**row, 'approved': row['req_id'] in closed} for row in listed(difference['withdrawn'])],
        'changed': [{**row, 'parts': moved(row['req_id']), 'approved': row['req_id'] in closed and bool(moved(row['req_id']))}
                    for row in listed(touched)],
        'moved': difference['moved'], 'texts': difference['texts'], 'signed': overlay.locked(proposal),
    }


def _incoming(current, gone, received):
    """Complete what a document says with what it never carries, and set apart what nobody recognizes."""
    known = {**gone, **{case['code']: case for case in current['cases']}}
    blocks, noted = {}, []
    for case in received['cases']:
        saved = known.get(case['code'], {}).get('internal_notes', '')
        extra = case['internal_notes']
        case['internal_notes'] = saved if not extra or extra in saved else '\n\n'.join(filter(None, (saved, extra)))
        if case['internal_notes'] != saved:
            noted.append(case['code'])
        if block := case['test_data']:
            blocks[case['code']] = block
    return {'cases': received['cases'], 'sections': received['sections'], 'test_data': blocks, 'notes_added': noted}


def template_metadata():
    return {
        'schema_version': SCHEMA_VERSION,
        'description': (
            'Bloque opcional de Markdown funcional. Usa REQ-001 por requerimiento, '
            'descripción, roles o flujos, y resultado esperado. Consulta '
            'get_requirements_discovery_guide para la gramática vigente. Para reemplazar '
            'el documento existente, conserva la revision de la exportación vigente.'
        ),
    }
