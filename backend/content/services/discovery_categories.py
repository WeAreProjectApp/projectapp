"""Category lines of a document and the signature that closes its texts. Neither belongs to a contract digest."""
from collections import defaultdict
from difflib import get_close_matches

from django.db.models import Q
from rest_framework.exceptions import ValidationError

from accounts.models import ContractSignatureEvidence
from accounts.services import requirement_cases as cases
from accounts.services import requirement_categories as cat
from content.models import Document, ProposalDocument
from content.services import proposal_requirements_grammar as grammar


def refuse_if_signed(proposal):
    """A signature or a legal annex closes the texts that are not cases, such as the scope. A case closes when it is approved."""
    if locked(proposal):
        message = 'Hay un documento firmado o anexo: los textos que no son casos no se cambian. Los casos sin aprobar, sí.'
        raise ValidationError({'markdown': message, 'detail': message, 'code': 'discovery_locked'})


def locked(proposal):
    return cases.exists(proposal) and signed_since(proposal) is not None


def signed_since(proposal, *, documents=Document, evidence=ContractSignatureEvidence):
    """When the first signature or legal annex of a proposal closed its texts, or None. A conversion gives its own tables."""
    return min((signed_at for _, signed_at in signatures(proposal, documents=documents, evidence=evidence)), default=None)


def signatures(proposal, *, documents=Document, evidence=ContractSignatureEvidence):
    """Every signature or legal annex, as (when it was registered here, when it was signed)."""
    annex = {'document_type': ProposalDocument.DOC_TYPE_LEGAL_ANNEX}
    return [
        *proposal.proposal_documents.filter(**annex).values_list('created_at', 'created_at'),
        *proposal.approval_files.filter(**annex).values_list('created_at', 'created_at'),
        *documents.objects.filter(Q(source_proposal=proposal) | Q(proposal_binding__proposal=proposal),
                                  signed_at__isnull=False).values_list('signed_at', 'signed_at'),
        *evidence.objects.filter(
            Q(contract__proposal_document__proposal=proposal) | Q(amendment__proposal_document__proposal=proposal)
            | Q(contract__approval_file__proposal=proposal) | Q(amendment__approval_file__proposal=proposal)
            | Q(contract__document__source_proposal=proposal) | Q(amendment__document__source_proposal=proposal)
        ).values_list('created_at', 'signed_at'),
    ]


def resolve(options, token, issue, aliases):
    matches = cat.matches(options, token)
    if len(matches) != 1:
        names = [entry['name'] for entry in options if not entry['archived']]
        issue('category_ambiguous' if matches else 'category_unknown', token,
              get_close_matches(token, names, cutoff=0.2) or names[:3])
        return
    selected = matches[0]
    if cat.normalized(token) not in {cat.normalized(selected[k]) for k in ('name', 'key')}:
        aliases.append({'alias': token, 'resolved': selected['name'], 'key': selected['key']})
    return selected


def extract(markdown, config, catalog, report, proposal):
    items = cat.axes(catalog)
    current = cat.tags(items, case__proposal=proposal)
    annotations, changes, aliases = set(), [], []
    # IDs can repeat in an invalid draft. Only the affected heading changes status.
    invalid_headings = set()
    for row in grammar.interpreted(markdown, config):
        fields = row['annotations']
        if not fields:
            continue
        keys, cleared = set(), False
        previous = cat.pairs(current[row['id']])
        for index, (number, raw, values) in enumerate(fields):
            annotations.add(number)

            def issue(rule, token, suggestions=None):
                invalid_headings.add(row['line'])
                report['diagnostics'].append({
                    'requirement_id': row['id'], 'line': number, 'found': grammar.quoted(raw), 'rule': rule,
                    'message': f'Revisa la clasificación «{token}» en el catálogo.',
                    'example': '**Categorías:** Roles › Docente', 'suggestions': suggestions or [],
                })

            if not values and (index + 1 == len(fields) or fields[index + 1][0] != number + 1):
                issue('category_format', raw)
            for value in values:
                if value.strip() == '—' and not keys:
                    cleared = True
                    continue
                path = [token.strip() for token in value.replace('>', '›').split('›')]
                if cleared or len(path) != 2 or not all(path):
                    issue('category_format', value)
                    continue
                axis = resolve(items, path[0], issue, aliases)
                if not axis:
                    continue
                sub = resolve(axis['subcategories'], path[1], issue, aliases)
                if not sub:
                    continue
                pair = axis['key'], sub['key']
                if pair not in previous and (axis['archived'] or sub['archived']):
                    issue('category_archived', value)
                if axis['selection'] == 'single' and any(a == pair[0] and b != pair[1] for a, b in keys):
                    issue('category_single', value)
                keys.add(pair)
        changes.append({'req_id': row['id'], 'mode': 'replace', 'categories': cat.as_pairs(keys)})
    for item in report['requirements']:
        if item['valid'] and item['line'] in invalid_headings:
            item['valid'] = False
            report['invalid_count'] += 1
            report['valid_count'] -= 1
    report['valid'] = not report['diagnostics']
    report['aliases'] = aliases
    clean = ''.join(
        grammar.without_categories(line, config) if n in annotations else line
        for n, line in enumerate(markdown.splitlines(keepends=True), 1)
    )
    return clean, changes


def names(proposal, items):
    """The categories of each case the way a document writes them."""
    labels = {(axis['key'], sub['key']): f"{axis['name']} › {sub['name']}" for axis in items for sub in axis['subcategories']}
    result = defaultdict(list)
    for code, tags in cat.tags(items, case__proposal=proposal).items():
        result[code] = [labels[tag['category'], tag['subcategory']] for tag in tags]
    return result
