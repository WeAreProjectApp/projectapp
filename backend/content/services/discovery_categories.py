"""Lossless Markdown overlay. No category data belongs in a contract digest."""
from difflib import get_close_matches

from django.db.models import Q

from accounts.models import ContractSignatureEvidence
from accounts.services import requirement_categories as cat
from content.models import Document, ProposalDocument
from content.services import proposal_requirements_grammar as grammar


def locked(proposal):
    if not proposal.requirements_discovery:
        return False
    signed = Q(signed_at__isnull=False)
    return (
        proposal.proposal_documents.filter(document_type=ProposalDocument.DOC_TYPE_LEGAL_ANNEX).exists()
        or proposal.approval_files.filter(document_type=ProposalDocument.DOC_TYPE_LEGAL_ANNEX).exists()
        or Document.objects.filter(Q(source_proposal=proposal) | Q(proposal_binding__proposal=proposal)).filter(signed).exists()
        or ContractSignatureEvidence.objects.filter(
            Q(contract__proposal_document__proposal=proposal) | Q(amendment__proposal_document__proposal=proposal)
            | Q(contract__approval_file__proposal=proposal) | Q(amendment__approval_file__proposal=proposal)
            | Q(contract__document__source_proposal=proposal) | Q(amendment__document__source_proposal=proposal)
        ).exists()
    )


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
    current = cat.tags(items, proposal=proposal)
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


def project_text(text, rows, items):
    labels = {(a['key'], s['key']): f"{a['name']} › {s['name']}" for a in items for s in a['subcategories']}
    lines = text.splitlines(keepends=True)
    for row in reversed(rows):
        values = [labels[(x['category'], x['subcategory'])] for x in row['categories']]
        if values:
            newline = '\r\n' if lines[row['line'] - 1].endswith('\r\n') else '\n'
            lines.insert(row['line'], '**Categorías:** ' + '; '.join(values) + newline)
    return ''.join(lines)
