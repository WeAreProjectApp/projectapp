"""The cases of a discovery inside a delivery: what the client reads, how each one is doing and what closes it.

A joined requirement keeps no text. It says which version of its case the client sees and what he decided.
Whatever shows, stores or sends a case asks here for its text, so nobody can use a copy that stayed behind.
"""
from collections import defaultdict

from django.db.models import Exists, F, OuterRef, Q
from rest_framework.exceptions import ValidationError

from accounts.models import (
    DeliveryPhase, DeliveryPublication, DeliveryScope, DeliveryStage, DeliveryWorkspace, ProjectContract,
    ProjectPhase, Requirement, RequirementCase as Case, RequirementCaseVersion as Version, RequirementDatum as Datum,
    RequirementReview,
)
from accounts.services import requirement_categories as cat
from accounts.services.archive import OWN_CLIENT_PHASE
from accounts.services.delivery_access import DeliveryConflict, fail
from content.services import discovery_document as document
from content.utils import format_bogota_datetime

PENDING, IN_REVIEW, APPROVED = 'pending', 'in_review', 'approved'
# Recheck ownership at read time, even for a publication made before a handover.
OWN_CASE = Q(Exists(ProjectPhase.objects.filter(
    OWN_CLIENT_PHASE, project_id=OuterRef('stage__phase__scope__contract__project_id'),
    business_proposal_id=OuterRef('case__proposal_id'),
)))
PUBLISHED = Q(case__isnull=False) & ~Q(review_status=PENDING)
# The contract that holds it can be hidden later, and its cases with it.
VISIBLE_SCOPE = Q(stage__phase__scope__contract__client_visible=True) & (
    Q(stage__phase__scope__amendment__isnull=True) | Q(stage__phase__scope__amendment__client_visible=True))
READABLE = PUBLISHED & OWN_CASE & VISIBLE_SCOPE
# A case that was withdrawn keeps its answers, but nobody has to test it any more. What was written by hand has no case.
IN_FORCE = Q(case__withdrawn_at__isnull=True)
STATUS = {'pending': 'sin publicar', 'in_review': 'en revisión', 'approved': 'aprobado',
          'objected': 'con observaciones', 'rejected': 'rechazado'}
_PARTS = {**document.PARTS, 'test_data': 'sus datos de prueba'}
CHANGED_WHILE_READING = 'El equipo cambió este caso mientras lo leías. Vuelve a leerlo antes de responder.'


# ── What a case says ──

def versions(requirements):
    """The version in force of every joined requirement, in one query."""
    current = {version.case_id: version for version in Version.objects.current().filter(
        case__in=[requirement.case_id for requirement in requirements if requirement.case_id])}
    return {requirement.pk: current[requirement.case_id] for requirement in requirements if requirement.case_id}


def content_of(version):
    return {name: getattr(version, name) for name in document.CONTENT}


def data_of(version_ids):
    """What the own data of each version say, only to compare them. Each version keeps its own."""
    found = defaultdict(list)
    for version, *said in Datum.objects.filter(case_version__in=version_ids).order_by('position', 'pk').values_list(
            'case_version', 'group', 'label', 'value', 'password_encrypted'):
        found[version].append(said)
    return found


def parts_between(before, now, data):
    """The parts that two versions of a case do not say alike. Its own data are one of them."""
    return [*document.changed_parts(content_of(before), content_of(now)), *(['test_data'] if data[before.pk] != data[now.pk] else [])]


def guide(content):
    """A case the way reports, notices, the closure, the voice and the chat already read a guide."""
    return {'role': ', '.join(role['name'] for role in content['roles'] if role.get('name')),
            'steps': [step for flow in content['workflows'] for step in flow['steps']],
            'expected_result': content['expected_result']}


_BY_HAND = {'es': ('Empieza cuando', 'Puede hacer', 'Puede ver'), 'en': ('Starts when', 'Can do', 'Can see')}


def _guide_by_hand(content, lang):
    """A case as somebody would have written its guide: it also has a field for when it starts, and for what each role does and sees."""
    starts, does, sees = _BY_HAND.get(lang, _BY_HAND['es'])

    def said(*lines):
        return '\n'.join(f'{name}: {text}' if name else text for name, text in lines if text)

    more = {
        'preparation': [said((starts, flow.get('trigger')), ('', flow.get('note'))) for flow in content['workflows']],
        'allowed_actions': [said(('', role.get('name')), (does, role.get('actions')), (sees, role.get('visibility')))
                            for role in content['roles'] if role.get('actions') or role.get('visibility')],
    }
    return {**guide(content), **{name: '\n\n'.join(filter(None, texts)) for name, texts in more.items() if any(texts)}}


def payload(requirement, version=None):
    """One requirement with its text, by hand or from its case. A publication and an answer keep exactly this."""
    text = {'title': requirement.title, 'description': requirement.description, 'guide': requirement.guide}
    if requirement.case_id:
        content = content_of(version or versions([requirement])[requirement.pk])
        text = {'title': content['title'], 'description': content['description'], 'guide': guide(content),
                'roles': content['roles'], 'workflows': content['workflows']}
    return {'id': requirement.pk, 'key': requirement.key, **text,
            'created_at': requirement.created_at.isoformat(), 'updated_at': requirement.updated_at.isoformat(),
            'order': requirement.order, 'version': requirement.version,
            'review_status': requirement.review_status,
            'context_id': str(requirement.context_id) if requirement.context_id else None,
            'source_references': requirement.source_references,
            **({'edition': (version or versions([requirement])[requirement.pk]).edition} if requirement.case_id else {})}


def payloads(requirements):
    """The same for a list, without one query for each."""
    found = versions(requirements)
    return {requirement.pk: payload(requirement, found.get(requirement.pk)) for requirement in requirements}


def title(requirement):
    return versions([requirement])[requirement.pk].title if requirement.case_id else requirement.title


def kept(row):
    """The content of a case as a publication or an answer keeps it."""
    return {'title': row['title'], 'description': row['description'], 'roles': row.get('roles', []),
            'workflows': row.get('workflows', []), 'expected_result': row['guide'].get('expected_result', '')}


def tags(items, requirements):
    """The categories of every requirement. A joined one has those of its case: nobody classifies it twice."""
    found = cat.tags(items, delivery_requirement_id__in=[row.pk for row in requirements if not row.case_id])
    joined = [row for row in requirements if row.case_id]
    named = cat.tags(items, group_by_proposal=True, case__in=[row.case_id for row in joined])
    for row in joined:
        found[row.pk] = named[row.case.proposal_id][row.case.code]
    return found


# ── Which kind of stage it is ──

def is_joined(stage_id):
    return Requirement.objects.filter(stage_id=stage_id, case__isnull=False).exists()


def refuse_by_hand(stage):
    """A stage is of one kind: what comes from a discovery changes there, so nothing is written over it here."""
    first = stage.requirements.filter(case__isnull=False).select_related('case__proposal').first() if stage else None
    if first:
        fail(f'Los casos de «{stage.title}» vienen del levantamiento de «{first.case.proposal.title}». '
             'Añade o cambia el caso allá, con set_requirement_discovery_cases.', 'comes_from_discovery')


def refuse_joined(requirement):
    if requirement.case_id:
        fail(f'Este caso viene del levantamiento de «{requirement.case.proposal.title}» ({requirement.key}). '
             'Cámbialo allá, con set_requirement_discovery_cases.', 'comes_from_discovery')


# ── How each case is doing ──

def _last(rows):
    return rows[-1] if rows else None


def answer(review):
    return {'decision': review.decision, 'message': review.message, 'version': review.requirement_version,
            'by': review.original_reviewer or review.actor.get_full_name() or review.actor.email,
            'at': review.reviewed_at.isoformat(), 'is_external': review.is_external}


def places(requirements, *, client):
    """Where each case is, what the client answered and what moved since then, by requirement."""
    reviews = defaultdict(list)
    for review in RequirementReview.objects.filter(requirement__in=requirements).select_related('actor').order_by('created_at', 'pk'):
        reviews[review.requirement_id].append(review)
    newer = DeliveryPublication.objects.filter(stage=OuterRef('stage'), round__gt=OuterRef('round'))
    rounds = DeliveryPublication.objects.filter(~Exists(newer), stage__in={row.stage_id for row in requirements})
    published = {row['id']: row for publication in rounds for row in publication.payload.get('requirements', [])}
    current, again = versions(requirements), [row for row in requirements if row.approved_version not in (None, row.version)]
    before = {version.case_id: version for version in Version.objects.filter(
        case__in=[row.case_id for row in again], number=F('case__delivery__approved_version'))} if again else {}
    data = data_of([version.pk for version in (*before.values(), *(current[row.pk] for row in again))]) if again else {}
    since = {row.pk: parts_between(before[row.case_id], current[row.pk], data) for row in again}
    return {row.pk: _place(row, current[row.pk], reviews[row.pk], published.get(row.pk), since.get(row.pk), client=client) for row in requirements}


def answered(requirement_ids):
    """What the answers just given did, and nothing else: their receipt is kept for good."""
    rows = list(Requirement.objects.filter(pk__in=requirement_ids, case__isnull=False).select_related('stage__phase__scope__contract'))
    found = places(rows, client=True)
    return [{name: found[row.pk][name] for name in ('requirement_id', 'stage_id', 'status', 'version', 'edition', 'answer')} for row in rows]


def _place(requirement, version, reviews, published, since, *, client):
    now = content_of(version)
    mine = [review for review in reviews if review.requirement_version == requirement.version]
    # Compared with what he read when he answered. Without an answer, with what was published.
    read = mine[-1].content_snapshot if mine else published
    parts = document.changed_parts(kept(read), now) if read and requirement.review_status != APPROVED else []
    approved = _last([review for review in reviews if review.decision == APPROVED
                      and review.requirement_version == requirement.approved_version])
    place = {
        'requirement_id': requirement.pk, 'stage_id': requirement.stage_id, 'stage': requirement.stage.title,
        'status': requirement.review_status, 'version': requirement.version, 'edition': version.edition,
        'answer': answer(reviews[-1]) if reviews else None,
        'changed': {'at': version.changed_at.isoformat(), 'parts': parts} if parts else None,
    }
    if approved:
        # What he approved is only worth reading next to another text. While it is in force it is the same one.
        place['approved'] = {**answer(approved), **({'content': kept(approved.content_snapshot), 'parts': since} if since is not None else {})}
    if not client:
        place.update(project_id=requirement.stage.phase.scope.contract.project_id, locked=requirement.review_status == APPROVED)
    return place


def moves(requirements):
    """What the discovery changed, by stage, that the client has not received in a round yet."""
    in_force = [row for row in requirements if row.case.withdrawn_at is None]
    open_ones = [row for row in in_force if row.review_status not in (PENDING, APPROVED)]
    found = places(open_ones, client=True) if open_ones else {}
    result = {row.stage_id: {'new': 0, 'changed': 0, 'withdrawn': 0} for row in requirements}
    for row in requirements:
        result[row.stage_id]['new'] += row.review_status == PENDING
        result[row.stage_id]['changed'] += bool(row.pk in found and found[row.pk]['changed'])
        result[row.stage_id]['withdrawn'] += row.case.withdrawn_at is not None
    return result


def closure_emails(stages, actor):
    """How many closure emails of each stage this person can read. Each one only sees the ones that he prepared."""
    from accounts.models_delivery_email import DeliveryEvidenceEmail
    counts = dict.fromkeys(stages, 0)
    for stage_id in DeliveryEvidenceEmail.objects.filter(
        stage__in=list(stages), prepared_by=actor, mcp_credential=None).values_list('stage_id', flat=True):
        counts[stage_id] += 1
    return counts


def of_proposals(proposals, *, project=None, client=False, stage=None):
    """The same by case, the way the reading of a discovery names them. ``stage``: as if it were already published."""
    seen = READABLE if stage is None else READABLE | (Q(stage=stage) & OWN_CASE)
    rows = Requirement.objects.filter(case__proposal__in=proposals, case__withdrawn_at=None)
    if project is not None:
        rows = rows.filter(stage__phase__scope__contract__project=project)
    if client:
        rows = rows.filter(seen)
    rows = list(rows.select_related('case', 'stage__phase__scope__contract'))
    found = places(rows, client=client) if rows else {}
    return {(row.case.proposal_id, row.case.code): found[row.pk] for row in rows}


def states(proposal, codes):
    """How these cases are doing in their delivery, also the ones that were withdrawn from it."""
    return dict(Requirement.objects.filter(case__proposal=proposal, case__code__in=list(codes)).values_list('case__code', 'review_status'))


def waiting(project_id):
    """How many cases of a discovery the client can test and has not answered. What was written by hand is not counted."""
    return Requirement.objects.filter(READABLE, IN_FORCE, stage__phase__scope__contract__project_id=project_id, review_status='in_review').count()


def readership(catalog, *, visible=None):
    """Published cases per level, including the ones in other phases. Only count a case once per level."""
    levels = defaultdict(set)
    if catalog.project_id is None:
        return levels
    published = Requirement.objects.filter(READABLE, IN_FORCE, stage__phase__scope__contract__project_id=catalog.project_id)
    for pk, proposal, code in published.values_list('case_id', 'case__proposal_id', 'case__code'):
        levels['general', None].add(pk)
        levels['proposal', proposal].add(code)
    if not levels or not catalog.pk:
        return levels
    if visible is None:
        visible = cat.axes(catalog, client=True)
    categories = {axis['id'] for axis in visible}
    parents = {sub['id']: axis['id'] for axis in visible for sub in axis['subcategories']}
    cases = Case.objects.filter(pk__in=levels['general', None])
    for pk, sub in cases.values_list('pk', 'assignments__subcategory_id'):
        if sub in parents:
            levels['subcategory', sub].add(pk)
            levels['category', parents[sub]].add(pk)
    for pk, category, sub in cases.values_list('pk', 'pointed_data__category_id', 'pointed_data__subcategory_id'):
        if category in categories:
            levels['category', category].add(pk)
        if sub in parents:
            levels['subcategory', sub].add(pk)
    return levels


def readers(catalog, levels):
    if not levels:
        return 0
    audience = readership(catalog)
    return len(set().union(*(audience[level] for level in levels)))


def is_readable(project):
    """Whether the client of a project already reads some case of its discovery, and with it the data of its catalog."""
    return Requirement.objects.filter(READABLE, IN_FORCE, stage__phase__scope__contract__project=project).exists()


# ── What is closed ──

def approved(proposal):
    """The cases of a discovery whose text in force was approved, by code."""
    rows = list(Requirement.objects.filter(case__proposal=proposal, review_status=APPROVED).select_related('case', 'stage').order_by('case__position'))
    last = {review.requirement_id: review for review in RequirementReview.objects.filter(
        requirement__in=rows, decision=APPROVED).select_related('actor').order_by('created_at', 'pk')}
    return {row.case.code: {'requirement': row, **(answer(last[row.pk]) if row.pk in last else {})} for row in rows}


def refuse_approved(proposal, touched, *, closed=None):
    """Save nothing when somebody touches what the client approved. ``touched`` says which parts of each case."""
    closed = approved(proposal) if closed is None else closed
    hit = {code: parts for code, parts in touched.items() if code in closed}
    if not hit:
        return
    reasons = '; '.join(f"{code}, {'falta' if parts is None else changed(parts)}" for code, parts in hit.items())
    way_out = 'Déjalo como estaba o crea una versión nueva' if len(hit) == 1 else 'Déjalos como estaban o crea una versión nueva de cada uno'
    error = ValidationError({
        'detail': f'No se guardó nada. El cliente ya aprobó: {reasons}. {way_out}.',
        'code': 'case_approved',
    })
    error.detail['cases'] = [{'req_id': code, 'parts': parts or [], 'withdrawn': parts is None,
                              'by': closed[code].get('by'), 'at': closed[code].get('at')} for code, parts in hit.items()]
    raise error


def changed(parts):
    """«cambiaron la descripción y los pasos», the same words in every place that says it."""
    names = [_PARTS[name] for name in parts]
    many = len(names) > 1 or names[0].startswith(('los ', 'sus '))
    return f"{'cambiaron' if many else 'cambió'} {_listed(names)}"


def _listed(names):
    return ' y '.join(filter(None, [', '.join(names[:-1]), names[-1]]))


# ── What a change of the discovery does to a delivery ──

def _destination(proposal):
    """Where a new case enters by itself: the draft or, without one, the last stage that is still open."""
    stages = DeliveryStage.objects.filter(requirements__case__proposal=proposal).distinct().order_by('phase__order', 'order', 'pk')
    stages = [stage for stage in stages if not closed(stage)]
    return next((stage for stage in stages if stage.editorial_status == 'draft'), _last(stages))


def closed(stage):
    """Every case in force is approved. A withdrawn one does not hold its stage, and an empty one never closes."""
    statuses = list(stage.requirements.filter(IN_FORCE).values_list('review_status', flat=True))
    return bool(statuses) and all(status == APPROVED for status in statuses) and stage.publications.exists()


def impact(proposal, *, changed=(), withdrawn=(), added=(), returned=()):
    """Say which cases of which stages somebody is about to move, before saving. ``changed`` and ``returned`` give the parts of each.

    One that comes back has kept its place, its state and its answers, so the client reads it again as soon as it is saved.
    """
    changed, returned, stages = dict(changed), dict(returned), {}
    rows = {row.case.code: row for row in Requirement.objects.filter(case__proposal=proposal).filter(
        Q(case__code__in=[*changed, *withdrawn], case__withdrawn_at=None) | Q(case__code__in=list(returned))).select_related('case', 'stage')}
    current = versions(list(rows.values()))
    # Its delivery may be gone, for instance with its project. Then it enters like a new one.
    added = [*added, *(code for code in returned if code not in rows)]

    def note(stage, code, **detail):
        stages.setdefault(stage.pk, {'stage_id': stage.pk, 'title': stage.title, 'cases': []})['cases'].append({'req_id': code, **detail})

    for code, row in rows.items():
        what = next((name for name, group in (('changed', changed), ('returned', returned)) if code in group), 'withdrawn')
        note(row.stage, code, title=current[row.pk].title, status=row.review_status, change=what,
             parts=list(changed.get(code) or returned.get(code) or ()))
        if what == 'returned' and closed(row.stage):
            stages[row.stage_id]['reopens'] = True
    if added and (stage := _destination(proposal)):
        for code in added:
            note(stage, code, title='', status=PENDING, change='added', parts=[])
    return list(stages.values())


def reaches_client(stages):
    """Only what the client already sees needs a confirmation. The rest is just told."""
    return any(case['status'] != PENDING for stage in stages for case in stage['cases'])


def told(stages):
    """The same in a sentence or two, for whoever reads it in the panel or through the MCP."""
    sentences = []
    for stage in stages:
        seen = [case for case in stage['cases'] if case['change'] == 'changed' and case['status'] != PENDING]
        gone = [case['req_id'] for case in stage['cases'] if case['change'] == 'withdrawn']
        new = [case['req_id'] for case in stage['cases'] if case['change'] == 'added']
        back = [f"{case['req_id']}, {STATUS[case['status']]}" for case in stage['cases'] if case['change'] == 'returned']
        text = [f"Este cambio llega a la entrega «{stage['title']}»."]
        if seen:
            text.append('El cliente verá lo nuevo en ' + _listed([f"{case['req_id']}, {STATUS[case['status']]}" for case in seen]) + '.')
        if gone:
            text.append(f"{'Se retira' if len(gone) == 1 else 'Se retiran'} {_listed(gone)}.")
        if new:
            text.append(f"{'Entra' if len(new) == 1 else 'Entran'} {_listed(new)}, sin publicar.")
        if back:
            text.append(f"{'Vuelve' if len(back) == 1 else 'Vuelven'} {_listed(back)}: el cliente {'lo' if len(back) == 1 else 'los'} verá al guardar.")
        if stage.get('reopens'):
            text.append('La entrega está cerrada y se vuelve a abrir.')
        sentences.append(' '.join(text))
    return ' '.join(sentences)


def release(case_ids):
    """Take out of their drafts the cases that leave. Return the ones that stay withdrawn, with what the client answered."""
    Requirement.objects.filter(case__in=case_ids, review_status=PENDING).delete()
    return list(Requirement.objects.filter(case__in=case_ids).values_list('case_id', flat=True))


def follow(proposal, added, *, touched=True):
    """Leave the deliveries of a proposal as its discovery says, right after it was saved."""
    if added and (stage := _destination(proposal)):
        join(stage, Case.objects.filter(proposal=proposal, code__in=added, delivery__isnull=True))
    rows = list(Requirement.objects.filter(case__proposal=proposal).select_related('case'))
    moved = [row for row in rows if row.order != row.case.position]
    for row in moved:
        row.order = row.case.position
    Requirement.objects.bulk_update(moved, ['order'])
    if rows and touched:
        # Whoever has the delivery open reads it again before publishing something he did not see.
        DeliveryWorkspace.objects.filter(project__in=cat.projects_of(proposal.pk)).update(version=F('version') + 1)


def join(stage, cases):
    """Give each case its place in a stage. The database lets it have only one."""
    cases = list(cases)
    numbers = dict(Version.objects.current().filter(case__in=cases).values_list('case_id', 'number'))
    Requirement.objects.bulk_create(Requirement(
        stage=stage, case=case, key=case.code, order=case.position, version=numbers[case.pk]) for case in cases)
    return [case.code for case in cases]


def write_by_hand(**where):
    """Give these delivered cases a text of their own, with the state, the answers and the categories that they have.

    It is for a delivery that goes on without its discovery: nothing joins them again, and their cases can be delivered
    another time.
    """
    rows = list(Requirement.objects.filter(case__isnull=False, **where).select_related('case__proposal'))
    current = versions(rows)
    labels = cat.Assignment.objects.filter(case__in=[row.case_id for row in rows]).order_by('pk').values_list('case_id', 'subcategory_id', 'source')
    places = {row.case_id: row.pk for row in rows}
    cat.Assignment.objects.bulk_create(cat.Assignment(
        delivery_requirement_id=places[case], subcategory_id=subcategory, source=source) for case, subcategory, source in labels)
    for row in rows:
        content = content_of(current[row.pk])
        Requirement.objects.filter(pk=row.pk).update(
            case=None, approved_version=None, title=content['title'], description=content['description'],
            guide=_guide_by_hand(content, row.case.proposal.language))
    return len(rows)


# ── Preparing a delivery ──

def undelivered(project):
    """What is still out of every delivery, by phase. The team decides when it enters."""
    from accounts.services import requirement_cases as cases
    counts = defaultdict(int)
    for proposal in Case.objects.filter(proposal__project_phases__project=project, withdrawn_at=None, delivery__isnull=True).values_list('proposal_id', flat=True):
        counts[proposal] += 1
    return [{'proposal_id': phase.business_proposal_id, 'title': phase.business_proposal.title, 'count': counts[phase.business_proposal_id]}
            for phase in cases.phases_of(project, client=True) if counts[phase.business_proposal_id]]


def _chosen(options, wanted, *, field, code, what):
    """The only option, or the one that somebody names. It never guesses between two."""
    if wanted is not None:
        found = next((option for option in options if getattr(option, 'business_proposal_id', option.pk) == wanted), None)
        if found is None:
            fail(f'Ese dato no es de este proyecto: {field}={wanted}.', code)
        return found
    if len(options) > 1:
        names = '; '.join(f"{getattr(option, 'business_proposal_id', option.pk)} · {_name(option)}" for option in options)
        fail(f'Hay varias {what}. Indica {field}: {names}.', code)
    return options[0]


def _name(option):
    return option.business_proposal.title if isinstance(option, ProjectPhase) else option.title


def prepare(project, *, proposal_id=None, contract_id=None):
    """Leave in one draft every case of a phase that no delivery has yet. Publishing is still a decision of the team."""
    from accounts.services import requirement_cases as cases
    phases = cases.phases_of(project, client=True)
    if not phases:
        fail('Este proyecto no tiene un levantamiento con casos. Cárgalo primero en su propuesta.', 'discovery_required')
    left = {row['proposal_id'] for row in undelivered(project)}
    options = [phase for phase in phases if phase.business_proposal_id in left] or phases
    commercial = _chosen(options if proposal_id is None else phases, proposal_id, field='proposal_id',
                         code='delivery_phase_choice', what='fases con casos')
    phase = _phase(project, commercial, contract_id)
    stage = _draft(phase, commercial)
    waiting = Case.objects.filter(proposal=commercial.business_proposal, withdrawn_at=None, delivery__isnull=True)
    if stage is None and not waiting.exists():
        fail('Todos los casos de esta fase ya están en una entrega.', 'nothing_to_deliver')
    if stage is None:
        number = phase.stages.count() + 1
        name = commercial.business_proposal.title[:280]
        stage = DeliveryStage.objects.create(
            phase=phase, key=_free_key(phase.stages, 'entrega', number), order=number,
            title=name if number == 1 else f'{name} · {number}')
    added = join(stage, waiting.order_by('position'))
    return {'kind': 'stages', 'id': stage.pk, 'phase_id': phase.pk, 'proposal_id': commercial.business_proposal_id, 'added': added}


def _phase(project, commercial, contract_id):
    """The phase of the delivery that belongs to this commercial one. Whatever leaves a discovery stays tied to it."""
    existing = DeliveryPhase.objects.filter(commercial_phase=commercial).select_related('scope__contract').order_by('pk')
    if contract_id is not None:
        existing = existing.filter(scope__contract=contract_id)
    if found := existing.last():
        return found
    contracts = list(ProjectContract.objects.filter(project=project).order_by('pk'))
    if not contracts:
        fail('Registra primero el contrato: la entrega se arma dentro de él.', 'delivery_contract_required')
    contract = _chosen(contracts, contract_id, field='contract_id', code='delivery_contract_choice', what='opciones de contrato')
    scope = contract.scopes.filter(is_current=True).order_by('pk').last() or DeliveryScope.objects.create(
        contract=contract, key=_free_key(contract.scopes, 'alcance', 1), title='Alcance contratado')
    return DeliveryPhase.objects.create(
        scope=scope, commercial_phase=commercial, key=_free_key(scope.phases, 'fase', commercial.order or 1),
        title=commercial.business_proposal.title[:300], order=commercial.order)


def _draft(phase, commercial):
    """The draft of this phase that a discovery feeds, also when somebody emptied it. One written by hand is not touched."""
    drafts = phase.stages.filter(editorial_status='draft').order_by('order', 'pk')
    joined = drafts.filter(requirements__case__proposal=commercial.business_proposal).distinct()
    return next((stage for stage in joined if not closed(stage)), None) or drafts.filter(
        requirements__isnull=True, publications__isnull=True).last()


def _free_key(siblings, name, number):
    taken = set(siblings.values_list('key', flat=True))
    while f'{name}-{number}' in taken:
        number += 1
    return f'{name}-{number}'


# ── Publishing ──

def _check_client(project, requirements):
    """A draft can outlive a transfer that left its proposal with the previous client."""
    from accounts.services.project_phases import list_phases_of_own_client
    proposals = {row.case.proposal_id for row in requirements if row.case_id}
    if proposals and not proposals.issubset(list_phases_of_own_client(project).values_list('business_proposal_id', flat=True)):
        fail('El levantamiento no pertenece al cliente de este proyecto. Revisa la propuesta antes de publicar.',
             'proposal_of_another_client')


def reach(project, stage):
    """What a client will read once this stage is published. It counts, and never says a value."""
    from accounts.services import requirement_outline
    from accounts.services.requirement_cases import missing
    rows = list(stage.requirements.filter(IN_FORCE).select_related('case'))
    if not any(row.case_id for row in rows):
        return {'requirements': len(rows)}
    _check_client(project, rows)
    current = versions(rows)
    entries = {entry['id']: entry for entry in requirement_outline.every_entry(
        requirement_outline.for_delivery(project, client=True, stage=stage))}
    return {
        'requirements': len(rows), 'new': sum(row.review_status == PENDING for row in rows),
        'approved': sum(row.review_status == APPROVED for row in rows),
        'test_data': len(entries), 'passwords': sum(entry['has_password'] for entry in entries.values()),
        'incomplete': [{'req_id': row.key, 'missing': parts} for row in rows if (parts := missing(content_of(current[row.pk])))],
    }


def check_publishable(project, requirements):
    """A case needs what somebody follows to test it: its description, its steps and its expected result."""
    from accounts.services.requirement_cases import missing
    _check_client(project, requirements)
    current = versions(requirements)
    _refuse_unfinished('Completa estos casos en el levantamiento antes de publicar.', {
        row.key: parts for row in requirements if row.case_id and (parts := missing(content_of(current[row.pk])))})


def refuse_unfinished(proposal, texts):
    """A case that the client already reads never loses what he follows to test it. ``texts`` is what each one would say."""
    from accounts.services.requirement_cases import missing
    seen = {code for code, status in states(proposal, texts).items() if status != PENDING}
    _refuse_unfinished('El cliente ya ve estos casos, y no pueden quedar a medias.', {
        code: parts for code, text in texts.items() if code in seen and (parts := missing(text))})


def _refuse_unfinished(reason, lacking):
    if lacking:
        listed = '; '.join(f'{code}: {_listed([document.PARTS[name] for name in parts])}' for code, parts in lacking.items())
        error = ValidationError({'detail': f'{reason} Les falta: {listed}.', 'code': 'case_incomplete'})
        error.detail['cases'] = [{'req_id': code, 'missing': parts} for code, parts in lacking.items()]
        raise error


# ── The answer of the client ──

def check_answer(requirement, version, decision, *, reviewed_at=None):
    """Accept an answer only about the text that somebody read. ``reviewed_at``: he approved somewhere else, on that date.

    Whoever answers from the page is told what happened to the case meanwhile, in his own words.
    """
    if reviewed_at is None:
        if requirement.case.withdrawn_at:
            fail('El equipo retiró este caso mientras respondías. No tienes que hacer nada.', 'case_withdrawn')
        if requirement.review_status == APPROVED:
            fail('Ya lo habías aprobado.', 'approved_frozen')
    if requirement.review_status == PENDING or requirement.case.withdrawn_at:
        fail('Este caso no está publicado para revisión.', 'case_not_published')
    if reviewed_at is not None:
        if decision['version'] != requirement.version or reviewed_at < version.changed_at:
            fail(f'{requirement.key} cambió después de esa aprobación ({format_bogota_datetime(version.changed_at)}). '
                 'Pide al cliente que revise el texto vigente.', 'case_changed_after_approval')
    elif (decision['version'], decision.get('edition')) != (requirement.version, version.edition):
        raise DeliveryConflict({'detail': CHANGED_WHILE_READING, 'code': 'case_changed', 'requirement_id': requirement.pk})
    elif requirement.review_status != 'in_review':
        fail('Ya lo habías respondido. Ahora lo corrige el equipo.', 'review_round_closed')
