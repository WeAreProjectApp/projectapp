"""Another version of a case that the client already approved: the only way in which its content changes.

The approved one stays with its text, its data and its answer. The new one starts as a copy, says internally why
it exists and takes the case back to review in the same write, so nobody ever reads «approved» over a text that
was not. The note is only for the team: it is never next to what a client, a notice or a document receives.
"""
from copy import deepcopy
from datetime import datetime

from django.db import transaction

from accounts.models import (
    DeliveryPublication, DeliveryWorkspace, RequirementCase as Case, RequirementCategoryRequest as Operation,
    RequirementReview,
)
from accounts.models_delivery_email import DeliveryEvidenceEmailAttempt
from accounts.services import delivery_cases as deliveries
from accounts.services import requirement_cases as cases
from accounts.services import requirement_categories as cat
from accounts.services import requirement_test_data as test_data
from accounts.services.delivery_access import DeliveryConflict, fail, require_admin
from accounts.services.delivery_documents import artifact_scope
from content.services import discovery_document as document
from content.services.proposal_audit import log_proposal_change
from content.utils import format_bogota_date, format_bogota_datetime

MAX_NOTE = 5000
FIELDS = {'request_id', 'code', 'if_match', 'change_note', 'content', 'test_data', 'confirm', 'preview_hash'}


def _case(proposal, code):
    case = Case.objects.filter(proposal=proposal, code=code, withdrawn_at=None).first() if isinstance(code, str) else None
    if case is None:
        fail('El caso no está en el levantamiento.', 'case_target')
    return case


def _approved_place(case):
    """The place of an approved case, or why another version cannot be written now."""
    place = getattr(case, 'delivery', None)
    if place is None or place.approved_version is None:
        fail(f'{case.code} no está aprobado: cámbialo directamente, no hace falta otra versión.', 'case_not_approved')
    if place.review_status != deliveries.APPROVED:
        newest = case.versions.latest('number')
        raise DeliveryConflict({
            'detail': f'Ya se creó la versión {newest.number} ({format_bogota_datetime(newest.created_at)}). '
                      'Mientras el cliente la revisa, cámbiala como cualquier otro caso.', 'code': 'version_exists', 'case': case.code})
    return place


def _own_data(changes, saved):
    """Apply the changes of its own data over the ones of the approved version."""
    if not isinstance(changes, list) or len(changes) > test_data.MAX_CHANGES:
        fail(f'Usa una lista de hasta {test_data.MAX_CHANGES} cambios en test_data.', 'test_data_format')
    entries = list(saved)
    for change in changes:
        if (not isinstance(change, dict) or set(change) - {'mode', 'entries', 'ids'}
                or change.get('mode') not in ('add', 'update', 'remove', 'replace')):
            fail('En test_data usa mode add, update, remove o replace, con entries o ids.', 'test_data_format')
        entries = test_data.arranged(change, entries)
    return entries


def create(actor, data, proposal):
    """Replace an approved case with what somebody writes, after showing him what is going to happen."""
    require_admin(actor)
    # Another round keeps its own copy of the documents: if something fails, their files go too.
    with artifact_scope(), transaction.atomic():
        return _create(actor, data, proposal)


def _create(actor, data, proposal):
    scope = cat.owner(proposal, lock=True)
    cat.catalog_for(scope, lock=True)
    if set(data) - FIELDS:
        fail(f"Usa {', '.join(sorted(FIELDS))}.", 'case_format')
    mark = cases.request_mark('requirement-version', scope, proposal.pk, data)
    if previous := cases.replayed(actor, data, mark):
        return previous.result
    case = _case(proposal, data.get('code'))
    place = _approved_place(case)
    current = cases.of(proposal)
    saved = next(row for row in current['cases'] if row['code'] == case.code)
    if data.get('if_match') != cases.etag(saved):
        raise DeliveryConflict({'detail': f'Otra persona cambió {case.code}. Revisa cómo quedó antes de guardar.', 'code': 'stale_case', 'case': case.code})
    note = cases.note_of(data.get('change_note'), MAX_NOTE)
    content = {**{name: saved[name] for name in document.CONTENT}, **cases.content_of(data.get('content', {}))}
    levels = test_data.load(cat.Catalog(), [proposal])
    own = test_data.own(proposal, levels, case.code)
    entries = _own_data(data.get('test_data', []), own)
    parts = document.changed_parts(saved, content)
    moved = test_data.difference(own, entries)
    if not parts and not any(moved.values()):
        fail('Cambia el texto o los datos del caso para crear otra versión.', 'version_without_changes')
    incoming = deepcopy(current)
    next(row for row in incoming['cases'] if row['code'] == case.code).update(content)
    cases.check_limits(incoming)
    cases.check_reading(proposal, incoming, {case.code})
    if lacking := cases.missing(content):
        fail('El cliente lo va a revisar enseguida: escribe ' + ', '.join(document.PARTS[name] for name in lacking) + '.', 'case_incomplete')
    preview = _preview(case, place, content, parts, moved)
    if data.get('confirm') is not True or data.get('preview_hash') != cat.digest(preview):
        raise cases.ConfirmationRequired(preview, _said(preview))
    return _write(actor, data, mark, proposal, case, place, current, incoming, content, entries, note)


def _preview(case, place, content, parts, moved):
    stage = place.stage
    review = RequirementReview.objects.filter(requirement=place, decision=deliveries.APPROVED).select_related('actor').order_by('created_at', 'pk').last()
    approved = deliveries.answer(review) if review else {}
    return {
        'req_id': case.code, 'title': content['title'], 'version': place.version + 1, 'parts': parts, 'test_data': moved,
        'approved_by': approved.get('by'), 'approved_at': approved.get('at'),
        'stage': {'id': stage.pk, 'title': stage.title, 'reopens': deliveries.closed(stage)},
        'closure_email_sent': DeliveryEvidenceEmailAttempt.objects.filter(email__stage=stage, status='sent').exists(),
    }


def _said(preview):
    """What is about to happen, in words. It never carries the note nor the values of the data."""
    parts = [*preview['parts'], *(['test_data'] if any(preview['test_data'].values()) else [])]
    said = [f"{preview['req_id']} vuelve a «En revisión» y el cliente recibe un aviso para revisarlo otra vez. Leerá que {deliveries.changed(parts)}."]
    if preview['approved_at']:
        said.insert(0, f"Lo aprobó {preview['approved_by']} ({format_bogota_date(datetime.fromisoformat(preview['approved_at']))}).")
    if preview['stage']['reopens']:
        said.append(f"La etapa «{preview['stage']['title']}» está cerrada y se vuelve a abrir.")
    if preview['closure_email_sent']:
        said.append('El correo de cierre que ya se envió no cambia.')
    return ' '.join([*said, 'La versión aprobada se conserva. No se puede deshacer: volver al texto anterior es crear otra versión.'])


def _write(actor, data, mark, proposal, case, place, current, incoming, content, entries, note):
    from accounts.services.delivery_notifications import NEW_VERSION, record_case_notice
    from accounts.services.delivery_workflow import open_round
    cases.keep_signed_copy(proposal, current)
    version = cases.add_version(case, content, note=note, actor=actor)
    test_data.store({'case_version_id': version.pk}, entries)
    version.refresh_from_db()
    # The three move together, in one sentence to the database: it refuses any other combination.
    place.version, place.review_status = version.number, deliveries.IN_REVIEW
    place.save(update_fields=['version', 'review_status', 'updated_at'])
    stage = place.stage
    stage.version += 1
    stage.save(update_fields=['version', 'updated_at'])
    project = stage.project
    previous = DeliveryPublication.objects.filter(stage=stage).order_by('-round').first()
    rows = [row for row in previous.payload['requirements'] if row['id'] != place.pk]
    # Only this case has another round. The others keep the text and the state they had.
    open_round(project, stage, actor, sorted([*rows, deliveries.payload(place, version)], key=lambda row: (row['order'], row['id'])))
    workspace, _ = DeliveryWorkspace.objects.select_for_update().get_or_create(project=project)
    workspace.version += 1
    workspace.save(update_fields=['version'])
    log_proposal_change(
        proposal, 'updated', actor_type='seller', field_name='requirements_discovery',
        old_value=document.revision(current), new_value=document.revision(incoming),
        description=f'{actor.get_username()} creó la versión {version.number} de {case.code}.')
    # The place, what happened and a fixed text: the note never travels with them.
    record_case_notice(project, actor, 'new_version', [(place, 'new_version', NEW_VERSION, actor.get_full_name() or actor.email)],
                       key=f"version:{data['request_id']}")
    result = {'req_id': case.code, 'version': version.number, 'status': place.review_status,
              'requirement_id': place.pk, 'stage_id': stage.pk, 'revision': document.revision(cases.of(proposal))}
    Operation.objects.create(actor=actor, request_id=data['request_id'], digest=mark, result=result)
    return result


def history(actor, proposal, code):
    """Every version of a case, with its note and who approved it. Only for the team: nothing here goes to a client."""
    require_admin(actor)
    case = _case(proposal, code)
    place = getattr(case, 'delivery', None)
    answers = {}
    if place:
        for review in RequirementReview.objects.filter(requirement=place).select_related('actor').order_by('created_at', 'pk'):
            answers.setdefault(review.requirement_version, []).append(deliveries.answer(review))
    rows = list(case.versions.select_related('created_by').order_by('number'))
    said, before = deliveries.data_of([row.pk for row in rows]), dict(zip((row.number for row in rows[1:]), rows))
    return {'req_id': case.code, 'in_force': place.version if place else 1, 'versions': [{
        'number': version.number, **{name: getattr(version, name) for name in document.CONTENT},
        # What is not the same in the one before it. The first one has none.
        'parts': deliveries.parts_between(before[version.number], version, said) if version.number in before else [],
        'change_note': version.change_note, 'created_by': version.created_by.get_full_name() or version.created_by.email if version.created_by else None,
        'created_at': version.created_at.isoformat(), 'changed_at': version.changed_at.isoformat(),
        'approved': bool(place and place.approved_version and version.number <= place.approved_version),
        'answers': answers.get(version.number, []), 'test_data': test_data.public(test_data.of_version(version.pk)),
    } for version in reversed(rows)]}
