"""Collect evidence from actual changes to the three proposal documents."""

import json
import re
from functools import wraps
from hashlib import sha256

from django.db import transaction

from content.models import BusinessProposal, ProposalSection
from content.services import proposal_requirements_discovery as discovery

REVIEW_INSTRUCTIONS = (
    'Ante una escritura efectiva de la propuesta comercial, del detalle técnico o del '
    'levantamiento, usa document_review para revisar el impacto en los otros dos. '
    'Identifica cambios, inconsistencias, omisiones y referencias desactualizadas. '
    'Informa cuándo basta la revisión y cuándo hace falta sincronizar. Aplica sólo '
    'los cambios autorizados con las herramientas y confirmaciones vigentes. Vuelve '
    'a consultar los documentos afectados y verifica su coherencia después de corregirlos.'
)

_CREATED_PROPOSAL = {'create_proposal', 'duplicate_proposal'}
_SECTION_WRITE = {'update_proposal_section', 'delete_proposal_section', 'apply_proposal_section_sync'}
_PROPOSAL_WRITE = {
    'set_requirement_discovery_categories', 'manage_proposal_requirement_catalog',
    'update_proposal', 'update_proposal_from_json', 'update_proposal_settings',
    'create_proposal_section', 'reorder_proposal_sections', 'update_proposal_status',
    'create_proposal_requirements_discovery', 'update_proposal_requirements_discovery', 'set_requirement_discovery_cases',
    'create_requirement_discovery_version',
    'save_proposal_contract_negotiation', 'review_proposal_approval', 'reassign_proposal_project',
}
_COMMERCIAL_FIELDS = (
    'title', 'client_name', 'language', 'currency', 'nationality',
    'total_investment', 'discount_percent', 'hosting_percent', 'hosting_discount_nine_month',
    'hosting_discount_semiannual', 'hosting_discount_quarterly', 'selected_modules',
    'project_type', 'project_type_custom', 'market_type', 'market_type_custom', 'text_formats',
)
_DOCUMENTS = ('commercial', 'technical', 'requirements_discovery')
_DISCOVERY_ITEM = re.compile(r'(?<![\w-])item-[a-z0-9_-]+', re.IGNORECASE)


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def _content(section):
    value = section.get('content_json') if section else None
    return value if isinstance(value, dict) else {}


def _list(value):
    return value if isinstance(value, list) else []


def _commercial_item_ids(sections):
    functional = _content(next((row for row in sections if row['section_type'] == 'functional_requirements'), None))
    groups = _list(functional.get('groups'))
    modules = _list(functional.get('additionalModules'))
    return {
        item['id'] for group in [*groups, *modules] if isinstance(group, dict)
        for item in _list(group.get('items')) if isinstance(item, dict) and isinstance(item.get('id'), str)
    }


def _technical_item_ids(section):
    epics = _list(_content(section).get('epics'))
    return {
        item_id for epic in epics if isinstance(epic, dict)
        for requirement in _list(epic.get('requirements')) if isinstance(requirement, dict)
        for item_id in _list(requirement.get('linked_item_ids')) if isinstance(item_id, str)
    }


def _snapshot(proposal):
    sections = list(proposal.sections.order_by('order', 'pk').values(
        'section_type', 'title', 'order', 'is_enabled', 'content_json', 'text_formats',
    ))
    commercial = [section for section in sections if section['section_type'] != 'technical_document']
    technical = next((section for section in sections if section['section_type'] == 'technical_document'), None)
    requirements = discovery.document(proposal)
    commercial_ids = _commercial_item_ids(commercial)
    metadata = {field: getattr(proposal, field) for field in _COMMERCIAL_FIELDS}
    return {
        'categories_etag': discovery.cat.etag(discovery.cat.catalog_for(discovery.cat.owner(proposal))),
        'revisions': {
            'commercial': _digest({
                'proposal': metadata,
                'sections': commercial,
            }),
            'technical': _digest(technical) if technical else None,
            'requirements_discovery': requirements['revision'] if requirements else None,
        },
        'components': {
            'commercial': {
                **{field: _digest(value) for field, value in metadata.items()},
                **{section['section_type']: _digest(section) for section in commercial},
            },
            'technical': {
                key: _digest(value) for key, value in _content(technical).items()
            },
            'requirements_discovery': discovery.requirement_revisions(proposal) if requirements else {},
        },
        'unresolved_commercial_items': {
            'technical': sorted(_technical_item_ids(technical) - commercial_ids),
            'requirements_discovery': sorted(
                set(_DISCOVERY_ITEM.findall(requirements['markdown'])) - commercial_ids,
            ) if requirements else [],
        },
    }


def _impact(proposal_id, before, after):
    revisions = after['revisions']
    changes = []
    for name in _DOCUMENTS:
        previous = before['revisions'].get(name)
        if previous == revisions[name]:
            continue
        old_parts = before['components'].get(name, {})
        new_parts = after['components'][name]
        components = sorted(key for key in old_parts.keys() | new_parts.keys() if old_parts.get(key) != new_parts.get(key))
        changes.append({
            'document': name,
            'changed_components': components,
            'previous_revision': previous,
            'revision': revisions[name],
            'review': [
                {'document': sibling, 'revision': revisions[sibling], 'present': revisions[sibling] is not None}
                for sibling in _DOCUMENTS if sibling != name
            ],
        })
    metadata = before.get('categories_etag') and before['categories_etag'] != after['categories_etag']
    if metadata:
        changes.append({'document': 'requirements_discovery', 'type': 'metadata',
                        'changed_components': ['categories'], 'review': [], 'categories_etag': after['categories_etag']})
    if not changes:
        return None
    return {
        'proposal_id': proposal_id,
        'changes': changes,
        'unresolved_commercial_items': after['unresolved_commercial_items'],
        'semantic_review_required': any(c.get('type') != 'metadata' for c in changes),
    }


def _pk(value):
    if type(value) is int:
        return value if value > 0 else None
    if isinstance(value, str) and value.isascii() and value.isdecimal() and len(value) <= 19:
        return int(value) or None
    return None


def with_document_review(tool):
    name = tool['name']
    if name not in (_CREATED_PROPOSAL | _SECTION_WRITE | _PROPOSAL_WRITE):
        return tool

    # A durable tool saves its change before the email leaves, so nothing here
    # may hold a transaction around it, nor the row lock that needs one.
    durable = tool.get('durable_execution', False)

    @wraps(tool['handler'])
    def reviewed(arguments):
        proposal_id = _pk(arguments.get('proposal_id'))
        if name in _SECTION_WRITE and (section_id := _pk(arguments.get('section_id'))) is not None:
            proposal_id = ProposalSection.objects.filter(pk=section_id).values_list('proposal_id', flat=True).first()
        previous = {'revisions': {}, 'components': {}}
        if proposal_id and name not in _CREATED_PROPOSAL:
            proposal = (BusinessProposal.objects.filter(pk=proposal_id).first() if durable
                        else discovery.cat.take_turn(proposal_id))
            if proposal is not None:
                previous = _snapshot(proposal)
        response = tool['handler'](arguments)
        if response is not None and not isinstance(response, dict):
            return response
        if name in _CREATED_PROPOSAL:
            proposal_id = (response or {}).get('id')
        if proposal_id:
            proposal = BusinessProposal.objects.filter(pk=proposal_id).first()
            if proposal is not None:
                if report := _impact(proposal_id, previous, _snapshot(proposal)):
                    return {**(response or {}), 'document_review': report}
        return response

    return {
        **tool,
        'description': tool['description'] + ' Cuando cambie un documento, revisa el resultado document_review.',
        'handler': reviewed if durable else transaction.atomic(reviewed),
    }
