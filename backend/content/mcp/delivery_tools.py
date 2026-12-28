"""Administrative delivery tools over the same services as Platform.

The connector never acts as the client. Contract attestations and historical
approvals explicitly record external evidence; ordinary client decisions stay
on the authenticated client API. Sensitive writes use the existing owned MCP
confirmation, including a workspace-version check at confirmation time.
"""
from copy import deepcopy
from uuid import UUID

from accounts.serializers_delivery import NODE_SERIALIZERS
from accounts.services import delivery_authoring as authoring
from accounts.services import delivery_closure_email as closure_email
from accounts.services import delivery_workflow as delivery
from accounts.services._platform_authority import mcp_delivery_actor_is_bound
from content.mcp import requirement_category_schemas as category_schemas
from accounts.services.delivery_access import is_admin
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import APIException

from content.mcp.actor import mcp_actor
from content.mcp.context import current_mcp_context
from content.mcp.errors import normalize_error
from content.mcp.protocol import ToolError
from content.mcp.public_delivery_confirmation import (
    DELIVERY_PUBLIC_TOOLS,
    configure_public_tool,
)
from content.mcp.upload_tools import consume_upload, store_artifact
from content.models import McpUpload

ID = {'type': 'integer', 'minimum': 1}
NULLABLE_ID = {'type': ['integer', 'null'], 'minimum': 1}
TEXT = {'type': 'string'}
CONTEXT_ID = {'type': 'string', 'format': 'uuid', 'minLength': 1}
CITATION_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'properties': {
        'source_key': {**TEXT, 'minLength': 1, 'maxLength': 100},
        'locator': {**TEXT, 'minLength': 1, 'maxLength': 2048},
        'quote': {**TEXT, 'minLength': 1, 'maxLength': 20000},
    },
    'required': ['source_key', 'locator', 'quote'],
}
SOURCE_REFERENCES = {'type': 'array', 'items': CITATION_SCHEMA, 'maxItems': 100}
CLASSIFICATIONS = {
    'type': 'array', 'minItems': 1, 'maxItems': 100,
    'items': {
        'type': 'object', 'additionalProperties': False,
        'properties': {
            'request': {**TEXT, 'minLength': 1, 'maxLength': 5000},
            'classification': {'type': 'string', 'enum': [
                'inside_scope', 'outside_scope', 'indeterminate',
            ]},
            'rationale': {**TEXT, 'minLength': 1, 'maxLength': 10000},
            'citations': SOURCE_REFERENCES,
        },
        'required': ['request', 'classification', 'rationale'],
    },
}
VERSION = {
    'type': 'integer', 'minimum': 0,
    'description': 'Versión del espacio obtenida con get_delivery_overview.',
}
REQUEST_ID = {
    'type': 'string', 'minLength': 1, 'maxLength': 100,
    'description': 'Identificador estable de la operación; reutilizarlo al reintentar.',
}
LEVELS = ('project', 'contract', 'amendment', 'scope', 'phase', 'stage', 'requirement')
NODE_NAMES = {
    'contracts': 'contract', 'amendments': 'amendment', 'scopes': 'scope',
    'phases': 'phase', 'stages': 'stage', 'requirements': 'requirement',
}
GUIDE_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'properties': {
        'role': {**TEXT, 'maxLength': 300},
        'environment': {**TEXT, 'maxLength': 500},
        **{name: {**TEXT, 'maxLength': 20000} for name in (
            'access', 'allowed_actions', 'blocked_actions', 'blocked_result',
            'dependencies', 'preparation', 'data', 'expected_result', 'failure_signals',
        )},
        **{name: {'type': 'array', 'items': {**TEXT, 'minLength': 1, 'maxLength': 3000},
                  'maxItems': 100} for name in ('steps', 'blocked_steps')},
    },
}
DESCRIPTION = {**TEXT, 'maxLength': 20000}
COMMON_FIELDS = {
    'key': {**TEXT, 'minLength': 1, 'maxLength': 100, 'pattern': '^[-a-zA-Z0-9_]+$'},
    'title': {**TEXT, 'minLength': 1, 'maxLength': 300},
}
NODE_FIELDS = {
    'contracts': {
        **COMMON_FIELDS, 'document_id': NULLABLE_ID,
        'proposal_document_id': NULLABLE_ID, 'approval_file_id': NULLABLE_ID, 'client_visible': {'type': 'boolean'},
    },
    'amendments': {
        **COMMON_FIELDS, 'contract_id': ID, 'document_id': NULLABLE_ID,
        'proposal_document_id': NULLABLE_ID, 'approval_file_id': NULLABLE_ID, 'client_visible': {'type': 'boolean'},
    },
    'scopes': {
        **COMMON_FIELDS, 'description': DESCRIPTION, 'contract_id': ID,
        'amendment_id': NULLABLE_ID, 'is_current': {'type': 'boolean'},
    },
    'phases': {
        **COMMON_FIELDS, 'description': DESCRIPTION, 'scope_id': ID,
        'commercial_phase_id': NULLABLE_ID, 'order': {'type': 'integer', 'minimum': 0},
    },
    'stages': {
        **COMMON_FIELDS, 'description': DESCRIPTION, 'phase_id': ID,
        'order': {'type': 'integer', 'minimum': 0},
    },
    'requirements': {
        **COMMON_FIELDS, 'description': DESCRIPTION, 'stage_id': ID,
        'guide': GUIDE_SCHEMA, 'order': {'type': 'integer', 'minimum': 0},
        'context_id': {**CONTEXT_ID, 'type': ['string', 'null']},
        'source_references': SOURCE_REFERENCES,
        'categories': category_schemas.many('Subcategorías del catálogo del proyecto.', category_schemas.PAIR),
        'categories_etag': category_schemas.string('ETag de clasificación obtenido en get_delivery_overview.'),
        'discovery_ref': category_schemas.obj({
            'proposal_id': category_schemas.number('Propuesta de la fase comercial.'),
            'req_id': category_schemas.string('Identificador REQ del levantamiento.'),
        }, 'proposal_id', 'req_id'),
    },
}
ARGUMENT_DESCRIPTIONS = {
    'discovery_ref': 'Propuesta y REQ del levantamiento de la fase comercial.',
    'project_id': 'Identificador positivo del proyecto autorizado de Platform.',
    'node_id': 'Identificador positivo del elemento de entrega dentro del proyecto.',
    'key': 'Clave del elemento: letras, números, guiones o guiones bajos; máximo 100 caracteres.',
    'title': 'Título del elemento de entrega; máximo 300 caracteres.',
    'description': 'Descripción del elemento de entrega; máximo 20000 caracteres; puede quedar vacía.',
    'document_id': 'Identificador positivo del documento del mismo cliente y proyecto.',
    'proposal_document_id': 'Identificador positivo de la fuente de propuesta del proyecto; null retira la fuente.',
    'approval_file_id': 'Identificador positivo del archivo confirmado del proyecto; null retira la fuente.',
    'client_visible': 'Indica si el cliente puede consultar el contrato u otrosí; un borrador nuevo es privado por defecto.',
    'contract_id': 'Identificador positivo del contrato del proyecto seleccionado explícitamente.',
    'amendment_id': 'Identificador positivo del otrosí que sustenta el alcance; null indica el contrato original.',
    'is_current': 'Indica si este alcance es el vigente; al activarlo se desactivan los demás del contrato.',
    'scope_id': 'Identificador positivo del alcance seleccionado dentro del proyecto.',
    'commercial_phase_id': 'Identificador positivo de la fase comercial del proyecto; null elimina la asociación.',
    'phase_id': 'Identificador positivo de la fase de entrega que contiene la etapa.',
    'stage_id': 'Identificador positivo de la etapa de entrega dentro del proyecto.',
    'order': 'Posición entera desde cero dentro del nivel de entrega.',
    'guide': 'Guía de validación estructurada; admite borradores incompletos y exige los datos de publicación al publicar.',
    'context_id': 'UUID de la captura de autoría conservada dentro del proyecto.',
    'source_references': 'Citas de las fuentes capturadas: clave, localizador y fragmento literal verificable.',
    'preparation_id': 'UUID del correo de cierre preparado por esta credencial en el proyecto.',
    'file_id': 'Identificador positivo de un adjunto conservado del correo preparado.',
    'message': 'Texto del mensaje o nota; máximo 20000 caracteres.',
    'include_record_pdf': 'Incluye el PDF del acta de validación en el correo preparado; false por defecto.',
    'document_snapshot_ids': 'Identificadores positivos de copias públicas conservadas para adjuntar; máximo 20.',
    'preview_sha256': 'Huella SHA-256 de 64 caracteres de la vista previa revisada; debe coincidir al confirmar.',
    'human_reviewed': 'Indica que una persona revisó el contenido exacto; debe ser true para enviarlo o compartir un borrador citado.',
    'amendment_ids': 'Identificadores positivos de los otrosíes elegidos; máximo 30; lista vacía por defecto.',
    'sources': 'Fuentes documentales elegidas con rol y nota de aplicabilidad; máximo 30; lista vacía por defecto.',
    'missing_sources': 'Fuentes que faltan: hasta 30 textos de máximo 1000 caracteres; lista vacía por defecto.',
    'uncertainties': 'Dudas de autoría: hasta 30 textos de máximo 2000 caracteres; lista vacía por defecto.',
    'instructions': 'Instrucciones adicionales de autoría; máximo 10000 caracteres; texto vacío por defecto.',
    'source_key': 'Clave no vacía de una fuente conservada dentro de la captura seleccionada.',
    'decisions': 'Aprobaciones históricas explícitas: requerimiento, versión y decisión approved; al menos una.',
    'evidence_message': 'Transcripción de la aprobación explícita del cliente; máximo 20000 caracteres.',
    'evidence_document_ids': 'Identificadores positivos de documentos que respaldan la aprobación externa; máximo 20.',
    'document_ids': 'Identificadores positivos de documentos del mismo cliente y proyecto asociados al mensaje; máximo 20.',
    'client_statement': 'Debe ser true para declarar que la aprobación procede explícitamente del cliente.',
    'original_reviewer': 'Nombre de quien aprobó externamente; máximo 300 caracteres; obligatorio sin mensaje entrante.',
    'occurred_at': 'Fecha y hora ISO 8601 de la aprobación externa; obligatoria sin mensaje entrante.',
    'evidence_channel': 'Canal de la aprobación externa: email, whatsapp o document; obligatorio sin mensaje entrante.',
    'level': 'Nivel de entrega seleccionado: project, contract, amendment, scope, phase, stage o requirement.',
    'target_id': 'Identificador positivo del destino dentro del nivel seleccionado; requiere level.',
    'requirement_ids': 'Identificadores positivos de requerimientos del nivel seleccionado; máximo 100.',
    'is_internal': 'Indica si el mensaje es privado para el equipo; false por defecto.',
    'classifications': 'Clasificación contractual de las solicitudes con fundamento y citas verificables.',
    'link_id': 'Identificador positivo de la asociación documental; para descargar, omite review_id y evidence_id.',
    'review_id': 'Identificador positivo de la revisión; requiere evidence_id y excluye link_id al descargar.',
    'evidence_id': 'Identificador positivo del respaldo documental congelado de review_id; excluye link_id.',
    'kind': 'Tipo de fuente contractual: contracts para contrato o amendments para otrosí.',
    'signer_name': 'Nombre del firmante externo; máximo 255 caracteres.',
    'signed_at': 'Fecha y hora ISO 8601 de la firma externa.',
    'attestation': 'Declaración administrativa sobre la firma externa; máximo 20000 caracteres.',
}


def _actor(*, tool_name=''):
    context = current_mcp_context()
    actor = context.actor if context is not None else mcp_actor()
    if not mcp_delivery_actor_is_bound(actor, context):
        message = ('La descarga requiere una credencial MCP.' if tool_name.startswith('download_')
                   else 'La operación requiere una credencial MCP válida.')
        raise ToolError(message, code='FORBIDDEN')
    if not is_admin(actor) and not (tool_name == 'query_delivery_requirements' and context is not None):
        raise ToolError('Solo los administradores pueden gestionar entregas.', code='FORBIDDEN')
    return actor


def _call(function, *args, **kwargs):
    try:
        return _public_result(function(*args, **kwargs))
    except APIException as exc:
        message, code, details = normalize_error(exc.detail, exc.status_code)
        raise ToolError(message, code=code, details=details) from exc


def _public_result(value):
    """Keep internal portal-signature network evidence off the MCP surface."""
    if isinstance(value, dict):
        result = {name: _public_result(item) for name, item in value.items()}
        for evidence in result.get('signature_evidence', []):
            evidence.pop('source_snapshot', None)
        return result
    if isinstance(value, list):
        return [_public_result(item) for item in value]
    return value


def _validate(arguments, schema):
    """Check the transport envelope; domain payload validation stays shared."""
    unknown = set(arguments) - set(schema['properties'])
    if unknown:
        raise ToolError('Argumentos desconocidos.', details={'fields': sorted(unknown)})
    missing = [name for name in schema.get('required', ()) if name not in arguments]
    if missing:
        raise ToolError('Faltan argumentos obligatorios.', details={'fields': missing})
    for name, value in arguments.items():
        field = schema['properties'][name]
        field_type = field.get('type')
        if field_type == 'object' and not isinstance(value, dict):
            raise ToolError(f'{name} debe ser un objeto JSON.')
        if field_type == 'array' and not isinstance(value, list):
            raise ToolError(f'{name} debe ser una lista JSON.')
        if field_type == 'boolean' and not isinstance(value, bool):
            raise ToolError(f'{name} debe ser verdadero o falso.')
        if field_type == 'integer' and (
            isinstance(value, bool) or not isinstance(value, int)
            or value < field.get('minimum', 0)
        ):
            raise ToolError(f'{name} debe ser un entero válido.')
        if field_type == 'string' and (
            not isinstance(value, str) or len(value) < field.get('minLength', 0)
        ):
            raise ToolError(f'{name} debe ser un texto válido.')
        if 'enum' in field and value not in field['enum']:
            raise ToolError(f'{name} no es una opción válida.')


def _overview(arguments, actor):
    return _call(delivery.overview, arguments['project_id'], actor)


def _nodes(value, kind):
    """Traverse only the delivery hierarchy returned by the shared service."""
    for name in NODE_NAMES:
        for row in value.get(name, []):
            if name == kind:
                yield row
            yield from _nodes(row, kind)


def _read_node(arguments, actor, kind):
    overview = _overview(arguments, actor)
    for node in _nodes(overview, kind):
        if node['id'] == arguments['node_id']:
            if kind == 'requirements' and 'categories_etag' in overview:
                return {'node': node, 'categories_etag': overview['categories_etag']}
            return {'node': node}
    raise ToolError('El elemento no pertenece a este proyecto.', code='NOT_FOUND')


def _mutate_node(arguments, actor, kind, *, delete=False):
    data = {name: deepcopy(arguments[name]) for name in NODE_FIELDS[kind]
            if name in arguments and not delete}
    data['expected_version'] = arguments['expected_version']
    if 'request_id' in arguments:
        data['request_id'] = arguments['request_id']
    return _call(
        delivery.mutate_node, arguments['project_id'], actor, kind, data,
        node_id=arguments.get('node_id'), delete=delete,
    )


def _one_or_several(arguments):
    if len({'node_id', 'requirement_ids'} & arguments.keys()) != 1:
        raise ToolError('Usa node_id para uno o requirement_ids para varios, no los dos.')


def _removal_impact(arguments):
    """Which requirements leave their draft. What the call cannot do is said here, not when somebody confirms it."""
    _one_or_several(arguments)
    ids = arguments.get('requirement_ids') or [arguments['node_id']]
    named = _call(delivery.removable_requirements, arguments['project_id'], _actor(), ids)
    return {'summary': 'Quita del borrador: ' + ', '.join(f"{row['key']} · {row['title']}" for row in named) + '.', 'operation': 'delete_delivery_requirement',
            'project_id': arguments['project_id'], 'expected_version': arguments['expected_version'], 'requirements': named}


def _remove_requirements(arguments, actor):
    """One by its identifier, or several cases of a draft at once."""
    _one_or_several(arguments)
    if 'node_id' in arguments:
        return _mutate_node(arguments, actor, 'requirements', delete=True)
    return _call(delivery.remove_requirements, arguments['project_id'], actor, {
        name: arguments[name] for name in ('requirement_ids', 'expected_version', 'request_id') if name in arguments})


def _prepare(arguments, actor):
    return _call(delivery.prepare_from_discovery, arguments['project_id'], actor, _lifecycle_data(arguments))


def _publish_impact(arguments):
    """What the client is about to receive, counted before anybody confirms it."""
    reach = _call(delivery.publication_reach, arguments['project_id'], _actor(), arguments['stage_id'])
    summary = 'Publica la etapa para el cliente y conserva lo que ya aprobó.'
    if 'test_data' in reach:
        from content.mcp.requirement_test_data_tools import LIVE
        summary += f" Casos: {reach['requirements']}. Datos de prueba: {reach['test_data']}. {LIVE}"
    return {'summary': summary, 'operation': 'publish_delivery_stage',
            'project_id': arguments['project_id'], 'stage_id': arguments['stage_id'],
            'expected_version': arguments['expected_version'], **reach}


def _publish_etags(arguments):
    """Shared test data may change without a new workspace version. Bind the preview to this phase's reading."""
    from accounts.models import ProjectPhase
    from accounts.services import requirement_categories, requirement_outline
    from accounts.services.archive import OWN_CLIENT_PHASE
    etags = _workspace_etag(arguments)
    phases = ProjectPhase.objects.filter(
        OWN_CLIENT_PHASE, project_id=arguments['project_id'],
        business_proposal__requirement_cases__delivery__stage_id=arguments['stage_id'],
    ).select_related('business_proposal', 'project').distinct()
    for phase in phases:
        reading = _call(requirement_outline.for_proposal, phase.business_proposal, client_preview=True)
        etags[f'discovery:{phase.business_proposal_id}'] = requirement_categories.digest([phase.project.client_id, reading])
    return etags


def _import(arguments, actor, *, apply):
    return _call(
        delivery.import_payload, arguments['project_id'], actor,
        arguments['payload'], arguments['expected_version'], apply=apply,
        request_id=arguments.get('request_id'),
    )


def _create_prompt(arguments, actor, mode):
    data = {name: deepcopy(value) for name, value in arguments.items()
            if name != 'project_id'}
    data['mode'] = mode
    return _call(authoring.create_prompt_context, arguments['project_id'], actor, data)


def _prompt_source(arguments, actor):
    body, filename, content_type = _call(
        authoring.prompt_source_file, arguments['project_id'], actor,
        arguments['context_id'], arguments['source_key'],
    )
    return _artifact(body, filename, filename, content_type=content_type)


def _publish(arguments, actor):
    return _call(delivery.publish_stage, arguments['project_id'], actor,
                 arguments['stage_id'], _lifecycle_data(arguments))


def _lifecycle_data(arguments):
    return {name: deepcopy(value) for name, value in arguments.items()
            if name not in {'project_id', 'stage_id', 'asset_id', 'kind', 'node_id'}}


def _historical_approval(arguments, actor):
    return _call(
        delivery.review_stage, arguments['project_id'], actor,
        arguments['stage_id'], _lifecycle_data(arguments), historical=True,
    )


def _message(arguments, actor):
    return _call(delivery.add_message, arguments['project_id'], actor,
                 _lifecycle_data(arguments))


def _link(arguments, actor):
    return _call(delivery.link_document, arguments['project_id'], actor,
                 _lifecycle_data(arguments))


def _unlink(arguments, actor):
    data = {'expected_version': arguments['expected_version']}
    if 'request_id' in arguments:
        data['request_id'] = arguments['request_id']
    return _call(delivery.unlink_document, arguments['project_id'], actor,
                 arguments['link_id'], data)


def _documents(arguments, actor):
    if 'target_id' in arguments and 'level' not in arguments:
        raise ToolError('Indica level junto con target_id.')
    return _call(delivery.list_documents, arguments['project_id'], actor,
                 level=arguments.get('level'), target_id=arguments.get('target_id'))


def _read_document(arguments, actor):
    for document in _documents({'project_id': arguments['project_id']}, actor)['documents']:
        if document['id'] == arguments['link_id']:
            return {'document': document}
    raise ToolError('Documento no disponible en este proyecto.', code='NOT_FOUND')


def _artifact(body, title, filename, *, content_type='application/pdf'):
    context = current_mcp_context()
    if context is None or context.credential is None:
        raise ToolError('La descarga requiere una credencial MCP.', code='FORBIDDEN')
    return {
        'title': title,
        **store_artifact(
            connector=context.connector, credential=context.credential,
            filename=filename, content_type=content_type, content=body,
            request=context.request,
        ),
    }


def _document_pdf(arguments, actor):
    linked = 'link_id' in arguments
    evidence = 'review_id' in arguments or 'evidence_id' in arguments
    if linked and not evidence:
        body, title = _call(delivery.document_pdf, arguments['project_id'], actor,
                            arguments['link_id'])
        filename = f'entrega-{arguments["link_id"]}.pdf'
    elif not linked and 'review_id' in arguments and 'evidence_id' in arguments:
        from accounts.services.delivery_review_evidence import review_evidence_pdf
        body, title = _call(review_evidence_pdf, arguments['project_id'], actor,
                            arguments['review_id'], arguments['evidence_id'])
        filename = f'revision-{arguments["review_id"]}-evidencia-{arguments["evidence_id"]}.pdf'
    else:
        raise ToolError('Indica solo link_id, o review_id y evidence_id juntos.')
    return _artifact(body, title, filename)


def _contract_pdf(arguments, actor):
    body, title = _call(delivery.contract_pdf, arguments['project_id'], actor,
                        arguments['kind'], arguments['node_id'])
    return _artifact(body, title, f'contrato-{arguments["node_id"]}.pdf')


def _attest(arguments, actor):
    upload = consume_upload(arguments['asset_id'], allowed_content_types={'application/pdf'})
    if upload.received_size > 10 * 1024 * 1024:
        raise ToolError('El PDF firmado no puede superar 10 MB.')
    with upload.file.open('rb') as source:
        body = source.read(10 * 1024 * 1024 + 1)
    file = SimpleUploadedFile(upload.filename, body, content_type='application/pdf')
    result = _call(
        delivery.attest_signature, arguments['project_id'], actor,
        arguments['kind'], arguments['node_id'], _lifecycle_data(arguments), file,
    )
    upload.status = McpUpload.STATUS_CONSUMED
    upload.consumed_at = timezone.now()
    upload.save(update_fields=['status', 'consumed_at', 'updated_at'])
    return result


def _workspace_etag(arguments):
    result = _overview(arguments, _actor())
    return {f'project:{arguments["project_id"]}:delivery': str(result['version'])}


def _closure_credential():
    context = current_mcp_context()
    if context is None or context.credential is None or not context.credential.is_usable:
        raise ToolError('El correo preparado requiere una credencial MCP activa.', code='FORBIDDEN')
    return context.credential


def _closure_data(arguments):
    return {name: deepcopy(value) for name, value in arguments.items()
            if name not in {'project_id', 'stage_id', 'preparation_id', 'file_id'}}


def _closure_preparation_id(arguments):
    try:
        return UUID(str(arguments['preparation_id']))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ToolError('preparation_id debe identificar un correo preparado válido.') from exc


def _closure_prepare(arguments, actor):
    return _call(closure_email.prepare_stage_email,
                 arguments['project_id'], actor, arguments['stage_id'], _closure_data(arguments),
                 mcp_credential=_closure_credential())


def _closure_history(arguments, actor):
    return _call(closure_email.list_stage_emails,
                 arguments['project_id'], actor, arguments['stage_id'],
                 mcp_credential=_closure_credential())


def _closure_preparation(arguments, actor):
    return _call(closure_email.get_preparation,
                 arguments['project_id'], actor, _closure_preparation_id(arguments),
                 mcp_credential=_closure_credential())


def _closure_send(arguments, actor):
    return _call(closure_email.send_stage_email,
                 arguments['project_id'], actor, _closure_preparation_id(arguments), _closure_data(arguments),
                 mcp_credential=_closure_credential())


def _closure_resend_prepare(arguments, actor):
    return _call(closure_email.prepare_stage_email_resend,
                 arguments['project_id'], actor, _closure_preparation_id(arguments), _closure_data(arguments),
                 mcp_credential=_closure_credential())


def _closure_attachment(arguments, actor):
    raw, filename, content_type = _call(closure_email.download_attachment,
                                      arguments['project_id'], actor, _closure_preparation_id(arguments), arguments['file_id'],
                                      mcp_credential=_closure_credential())
    return _artifact(raw, filename, filename, content_type=content_type)


def _closure_send_impact(arguments):
    preview = _closure_preparation(arguments, _actor())
    if arguments['expected_version'] != preview['version']:
        raise ToolError('El seguimiento cambió. Actualiza antes de continuar.', code='CONFLICT')
    if arguments['preview_sha256'] != preview['manifest_sha256']:
        raise ToolError('El correo no coincide con la vista revisada.', code='CONFLICT')
    return {'summary': 'Enviar exactamente el correo de cierre revisado al cliente actual.',
            **preview}


def _tool(name, description, handler, properties=None, required=(), *, risk='read',
          durable_execution=False, impact_builder=None):
    if durable_execution and risk != 'sensitive':
        raise ValueError('Durable execution requires explicit sensitive confirmation.')
    schema = {
        'type': 'object', 'additionalProperties': False,
        'properties': deepcopy({
            'project_id': {**ID, 'description': ARGUMENT_DESCRIPTIONS['project_id']},
            **(properties or {}),
        }),
        'required': ['project_id', *required],
    }

    def execute(arguments):
        _validate(arguments, schema)
        actor = _actor(tool_name=name)
        if durable_execution:
            # External transport must retain its claim if later history fails.
            return handler(arguments, actor)
        with transaction.atomic():
            return handler(arguments, actor)

    tool = {
        'name': name, 'description': description, 'risk': risk,
        'input_schema': schema, 'handler': execute,
    }
    if risk == 'sensitive':
        def prepare(arguments):
            _validate(arguments, schema)
            _overview(arguments, _actor(tool_name=name))
            return deepcopy(arguments)

        tool.update({
            'requires_confirmation': True,
            'prepare_arguments': prepare,
            'etag_resolver': _publish_etags if name == 'publish_delivery_stage' else _workspace_etag,
            'impact_builder': lambda arguments: {
                'summary': description, 'operation': name,
                'project_id': arguments['project_id'],
                'expected_version': arguments['expected_version'],
                **{key: arguments[key] for key in ('node_id', 'stage_id', 'link_id', 'kind')
                   if key in arguments},
            },
        })
        if impact_builder is not None:
            tool['impact_builder'] = impact_builder
        if durable_execution:
            tool['durable_execution'] = True
    return tool


def _node_tools(kind, singular):
    fields = NODE_FIELDS[kind]
    create_required = tuple(name for name, field in NODE_SERIALIZERS[kind]().fields.items()
                            if field.required and name in fields)
    # Binding kind in the closure prevents generated tools from sharing the
    # final loop value and exposing a different entity than their schema.
    return [
        _tool(
            f'get_delivery_{singular}',
            f'Consulta {singular} y su evidencia dentro del proyecto autorizado de Platform.',
            lambda args, actor: _read_node(args, actor, kind),
            {'node_id': ID}, ('node_id',),
        ),
        _tool(
            f'create_delivery_{singular}',
            f'Crea {singular} en borrador con las reglas contractuales vigentes de Platform.',
            lambda args, actor: _mutate_node(args, actor, kind),
            {'expected_version': VERSION, 'request_id': REQUEST_ID, **fields},
            ('expected_version', *create_required),
            risk='write',
        ),
        _tool(
            f'update_delivery_{singular}',
            f'Edita {singular} sin modificar evidencia aprobada ni omitir las reglas de Platform.',
            lambda args, actor: _mutate_node(args, actor, kind),
            {'node_id': ID, 'expected_version': VERSION, 'request_id': REQUEST_ID, **fields},
            ('node_id', 'expected_version'), risk='write',
        ),
        _tool(
            f'delete_delivery_{singular}',
            f'Elimina {singular} permitido por Platform tras confirmación; conserva evidencia aprobada.',
            lambda args, actor: _mutate_node(args, actor, kind, delete=True),
            {'node_id': ID, 'expected_version': VERSION, 'request_id': REQUEST_ID}, ('node_id', 'expected_version'),
            risk='sensitive',
        ) if kind != 'requirements' else _tool(
            'delete_delivery_requirement',
            'Quita de su borrador un requerimiento, o varios con requirement_ids, tras confirmación. Un caso que viene del '
            'levantamiento sólo sale de la entrega: queda por entregar. Lo publicado no se quita aquí; retíralo del levantamiento.',
            _remove_requirements,
            {'node_id': {**ID, 'description': 'Un requerimiento. No se envía junto con requirement_ids.'},
             'requirement_ids': {**DOCUMENT_IDS, 'minItems': 1, 'maxItems': 200,
                                 'description': 'Varios casos del borrador, hasta 200. No se envían junto con node_id.'},
             'expected_version': VERSION, 'request_id': REQUEST_ID}, ('expected_version',), risk='sensitive', impact_builder=_removal_impact,
        ),
    ]


DECISION_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'properties': {
        'requirement_id': ID, 'version': {'type': 'integer', 'minimum': 1},
        'decision': {'type': 'string', 'enum': ['approved']},
        'message': {**TEXT, 'maxLength': 20000}, 'environment': {**TEXT, 'maxLength': 200},
    },
    'required': ['requirement_id', 'version', 'decision'],
}
CONTRACT_KIND = {'type': 'string', 'enum': ['contracts', 'amendments']}
DOCUMENT_IDS = {'type': 'array', 'items': ID, 'uniqueItems': True}
PROMPT_SELECTION = {
    'expected_version': VERSION, 'request_id': REQUEST_ID,
    'contract_id': ID, 'amendment_ids': {**DOCUMENT_IDS, 'maxItems': 30},
    'scope_id': NULLABLE_ID,
    'sources': {
        'type': 'array', 'maxItems': 30,
        'items': {
            'type': 'object', 'additionalProperties': False,
            'properties': {
                'document_id': ID, 'proposal_document_id': ID, 'discovery_proposal_id': ID,
                'role': {'type': 'string', 'enum': ['contractual_annex', 'reference']},
                'applicability_note': {**TEXT, 'minLength': 1, 'maxLength': 5000},
            },
            'required': ['role', 'applicability_note'],
            'oneOf': [
                {'required': ['document_id']}, {'required': ['proposal_document_id']},
                {'required': ['discovery_proposal_id']},
            ],
        },
    },
    'missing_sources': {'type': 'array', 'maxItems': 30,
                        'items': {**TEXT, 'maxLength': 1000}},
    'uncertainties': {'type': 'array', 'maxItems': 30,
                      'items': {**TEXT, 'maxLength': 2000}},
    'instructions': {**TEXT, 'maxLength': 10000},
}
REPLY_PAYLOAD = {
    'type': 'object', 'additionalProperties': False,
    'description': 'Respuesta JSON v2 con UUID de contexto, texto y clasificaciones citadas; no publica mensajes.',
    'properties': {
        'schema_version': {'type': 'integer', 'const': 2}, 'context_id': CONTEXT_ID,
        'response_text': {**TEXT, 'minLength': 1, 'maxLength': 20000},
        'classifications': CLASSIFICATIONS,
    },
    'required': ['schema_version', 'context_id', 'response_text', 'classifications'],
}
IMPORT_PAYLOAD = {
    'description': 'Entrega JSON v1 manual o v2 con UUID de contexto y citas; importa sólo borradores, sin firmas ni aprobaciones.',
    'oneOf': [delivery.import_schema(), authoring.guides_schema()],
}
def _categories(operation):
    def handler(arguments, actor):
        from accounts.services import requirement_categories, requirement_query
        from accounts.services.delivery_access import project_for_actor
        values = dict(arguments)
        project = _call(project_for_actor, values.pop('project_id'), actor)
        if operation != 'manage':
            values['action'] = operation
        method = requirement_categories.write if operation in ('manage', 'assign') else requirement_query.read
        return _call(method, actor, values, project=project)
    return handler


DELIVERY_TOOLS = [
    _tool('query_delivery_requirements', 'Consulta el árbol, filtros, conteos y avance según las publicaciones autorizadas.',
          _categories('query'), category_schemas.QUERY),
    _tool('get_delivery_requirement_catalog', 'Consulta el catálogo del proyecto y su historial.', _categories('catalog')),
    _tool('suggest_delivery_categories', 'Sugiere subcategorías según el rol de la guía.', _categories('suggest')),
    _tool('manage_delivery_requirement_catalog', 'Edita el catálogo. Revisa la vista previa antes de fusionar o sembrar.',
          _categories('manage'), {**category_schemas.MANAGE, 'expected_version': VERSION},
          ('action', 'expected_version', 'if_match', 'request_id'), risk='sensitive'),
    _tool('set_delivery_requirement_categories', 'Clasifica una entrega sin tocar su versión o aprobación.',
          _categories('assign'), {**category_schemas.assignment(False), 'expected_version': VERSION},
          ('assignments', 'expected_version', 'if_match', 'request_id'), risk='write'),
    _tool('prepare_delivery_stage_closure_email',
          'Prepara un correo privado de cierre sólo para una etapa completamente aprobada; conserva destinatario, cuerpo y adjuntos para revisar sin enviar.',
          _closure_prepare, {
              'stage_id': ID, 'expected_version': VERSION, 'request_id': REQUEST_ID,
              'message': {**TEXT, 'maxLength': 20000},
              'include_record_pdf': {'type': 'boolean', 'default': False},
              'document_snapshot_ids': {**DOCUMENT_IDS, 'maxItems': 20},
          }, ('stage_id', 'expected_version', 'request_id'), risk='write'),
    _tool('list_delivery_stage_closure_emails',
          'Consulta las preparaciones propias y documentos públicos exactos disponibles para el correo de cierre de una etapa.',
          _closure_history, {'stage_id': ID}, ('stage_id',)),
    _tool('get_delivery_stage_closure_email',
          'Consulta el destinatario, cuerpo, manifest, adjuntos y estado de una preparación propia de correo de cierre.',
          _closure_preparation, {'preparation_id': CONTEXT_ID}, ('preparation_id',)),
    _tool('download_delivery_stage_closure_email_attachment',
          'Descarga un adjunto privado exacto de una preparación propia como artefacto temporal autorizado de esta credencial.',
          _closure_attachment, {'preparation_id': CONTEXT_ID, 'file_id': ID},
          ('preparation_id', 'file_id')),
    _tool('send_delivery_stage_closure_email',
          'Previsualiza el correo de cierre exacto; confirm_action lo envía una sola vez después de revisar cuerpo, destinatario y adjuntos.',
          _closure_send, {
              'preparation_id': CONTEXT_ID, 'expected_version': VERSION, 'request_id': REQUEST_ID,
              'preview_sha256': {**TEXT, 'minLength': 64, 'maxLength': 64},
              'human_reviewed': {'type': 'boolean', 'enum': [True]},
          }, ('preparation_id', 'expected_version', 'request_id', 'preview_sha256', 'human_reviewed'),
          risk='sensitive', durable_execution=True, impact_builder=_closure_send_impact),
    _tool('prepare_delivery_stage_closure_email_resend',
          'Prepara un reenvío explícito con el mismo cuerpo y adjuntos conservados; requiere nueva revisión y confirmación para enviarlo.',
          _closure_resend_prepare, {
              'preparation_id': CONTEXT_ID, 'expected_version': VERSION, 'request_id': REQUEST_ID,
          }, ('preparation_id', 'expected_version', 'request_id'), risk='write'),
    _tool('get_delivery_overview',
          'Consulta contratos, otrosíes, alcances, fases, etapas, guías y versiones de Platform. En una etapa con from_discovery '
          'true los casos vienen del levantamiento y se cambian allá; moves dice qué cambió desde que se publicó. undelivered '
          'cuenta los casos que ninguna entrega tiene todavía.',
          _overview),
    _tool('prepare_delivery_from_discovery',
          'Arma o completa el borrador de una entrega con todos los casos del levantamiento de una fase que faltan por entregar. '
          'No copia textos ni datos: la entrega los lee siempre del levantamiento. No publica. Indica proposal_id o contract_id '
          'sólo si el proyecto tiene varios.',
          _prepare, {'expected_version': VERSION, 'request_id': REQUEST_ID,
                     'proposal_id': {**ID, 'description': 'Propuesta de la fase, si el proyecto tiene varias con levantamiento.'},
                     'contract_id': ID}, ('expected_version', 'request_id'), risk='write'),
    _tool('get_delivery_authoring_contract',
          'Consulta opciones y esquemas de autoría sin leer textos ni seleccionar automáticamente un contrato.',
          lambda args, actor: _call(authoring.prompt_options, args['project_id'], actor)),
    _tool('create_delivery_guide_prompt',
          'Captura las fuentes elegidas y prepara un prompt con JSON v2 citado para guías; conserva copias privadas e inmutables.',
          lambda args, actor: _create_prompt(args, actor, 'guides'),
          PROMPT_SELECTION, ('expected_version', 'request_id', 'contract_id'), risk='write'),
    _tool('create_delivery_reply_prompt',
          'Prepara un borrador de respuesta para una etapa publicada con fuentes seleccionadas y conversación pública capturada.',
          lambda args, actor: _create_prompt(args, actor, 'reply'),
          {**PROMPT_SELECTION, 'stage_id': ID},
          ('expected_version', 'request_id', 'stage_id'), risk='write'),
    _tool('list_delivery_prompt_contexts',
          'Lista hasta cincuenta capturas de autoría del proyecto con su selección y estado, sin cargar textos de fuentes.',
          lambda args, actor: _call(authoring.list_prompt_contexts, args['project_id'], actor)),
    _tool('get_delivery_prompt_context',
          'Reabre una captura inmutable con prompt, plantilla, esquema, citas y fuentes elegidas para el proyecto autorizado.',
          lambda args, actor: _call(authoring.get_prompt_context, args['project_id'], actor,
                                   args['context_id']),
          {'context_id': CONTEXT_ID}, ('context_id',)),
    _tool('download_delivery_prompt_source',
          'Descarga la copia exacta capturada de una fuente como artefacto privado temporal ligado a la credencial MCP.',
          _prompt_source, {'context_id': CONTEXT_ID, 'source_key': {**TEXT, 'minLength': 1}},
          ('context_id', 'source_key')),
    _tool('preview_delivery_reply',
          'Valida JSON v2, citas y clasificación contractual sin compartir mensajes; exige aclaración si las fuentes están incompletas.',
          lambda args, actor: _call(authoring.preview_reply, args['project_id'], actor,
                                   args['payload'], expected_version=args.get('expected_version')),
          {'payload': REPLY_PAYLOAD, 'expected_version': VERSION}, ('payload',)),
    *[tool for kind, singular in NODE_NAMES.items() for tool in _node_tools(kind, singular)],
    _tool('preview_delivery_import',
          'Valida JSON v1 manual o v2 con contexto y citas; previsualiza borradores sin guardar ni omitir su trazabilidad.',
          lambda args, actor: _import(args, actor, apply=False),
          {'payload': IMPORT_PAYLOAD, 'expected_version': VERSION},
          ('payload', 'expected_version')),
    _tool('apply_delivery_import',
          'Aplica el JSON previsualizado sobre borradores de Platform tras confirmación; no declara firmas ni aprobaciones.',
          lambda args, actor: _import(args, actor, apply=True),
          {'payload': IMPORT_PAYLOAD, 'expected_version': VERSION, 'request_id': REQUEST_ID},
          ('payload', 'expected_version', 'request_id'), risk='sensitive'),
    _tool('publish_delivery_stage',
          'Publica o republica los pendientes de una etapa firmada tras confirmación; conserva las conformidades previas. '
          'Un caso del levantamiento necesita descripción, pasos y resultado esperado, y la vista previa dice cuántos casos, '
          'datos y contraseñas de prueba verá el cliente.',
          _publish, {'stage_id': ID, 'expected_version': VERSION, 'request_id': REQUEST_ID},
          ('stage_id', 'expected_version', 'request_id'), risk='sensitive', impact_builder=_publish_impact),
    _tool('record_external_delivery_approval',
          'Registra una aprobación histórica explícita del cliente con evidencia entrante tras confirmación; no suplanta su revisión. '
          'No se registra si el caso cambió después de esa fecha.',
          _historical_approval, {
              'stage_id': ID, 'expected_version': VERSION, 'request_id': REQUEST_ID,
              'decisions': {'type': 'array', 'items': DECISION_SCHEMA, 'minItems': 1},
              'evidence_message': {**TEXT, 'maxLength': 20000},
              'evidence_document_ids': {**DOCUMENT_IDS, 'maxItems': 20},
              'message': {**TEXT, 'maxLength': 20000}, 'document_ids': {**DOCUMENT_IDS, 'maxItems': 20},
              'client_statement': {'type': 'boolean', 'enum': [True]},
              'source_message_id': {**ID, 'description': 'Mensaje entrante recibido del mismo cliente/proyecto; la cita debe pertenecer a su contenido.'},
              'original_reviewer': {**TEXT, 'minLength': 1, 'maxLength': 300},
              'occurred_at': {'type': 'string', 'format': 'date-time'},
              'evidence_channel': {'type': 'string', 'enum': ['email', 'whatsapp', 'document']},
              'external_reference': {**TEXT, 'minLength': 1, 'maxLength': 1000, 'description': 'Referencia externa explícita de máximo 1000 caracteres; sin source_message_id también se requieren revisor, fecha, canal y documento de evidencia.'},
          }, ('stage_id', 'expected_version', 'request_id', 'decisions',
              'evidence_message', 'client_statement'), risk='sensitive'),
    _tool('list_delivery_approval_evidence',
          'Consulta mensajes entrantes recibidos del cliente y proyecto para citar una aprobación externa verificable.',
          lambda args, actor: _call(delivery.evidence_options, args['project_id'], actor)),
    _tool('add_delivery_message',
          'Comparte manualmente un mensaje en Platform; un borrador citado exige contexto, clasificaciones y revisión humana explícita.',
          _message, {
              'expected_version': VERSION, 'request_id': REQUEST_ID,
              'level': {'type': 'string', 'enum': list(LEVELS)}, 'target_id': ID,
              'requirement_ids': {**DOCUMENT_IDS, 'maxItems': 100},
              'message': {**TEXT, 'minLength': 1, 'maxLength': 20000},
              'document_ids': {**DOCUMENT_IDS, 'maxItems': 20}, 'is_internal': {'type': 'boolean', 'default': False},
              'context_id': CONTEXT_ID, 'source_references': SOURCE_REFERENCES,
              'classifications': CLASSIFICATIONS, 'human_reviewed': {'type': 'boolean'},
          }, ('expected_version', 'request_id', 'level', 'target_id', 'message'), risk='write'),
    _tool('list_delivery_document_options',
          'Lista documentos del proyecto autorizados para vincular a contratos, alcances, etapas o requerimientos.',
          lambda args, actor: _call(delivery.document_options, args['project_id'], actor)),
    _tool('list_delivery_documents',
          'Lista documentos asociados a un nivel de entrega con las mismas reglas de publicación y propiedad de Platform.',
          _documents, {'level': {'type': 'string', 'enum': list(LEVELS)}, 'target_id': ID}),
    _tool('get_delivery_document',
          'Consulta la referencia y evidencia de un documento de entrega autorizado en el proyecto indicado.',
          _read_document, {'link_id': ID}, ('link_id',)),
    _tool('link_delivery_document',
          'Asocia un documento del mismo cliente y proyecto al nivel autorizado; su visibilidad hereda la publicación de Platform.',
          _link, {'expected_version': VERSION, 'request_id': REQUEST_ID,
                  'level': {'type': 'string', 'enum': list(LEVELS)},
                  'target_id': ID, 'document_id': ID},
          ('expected_version', 'level', 'target_id', 'document_id'), risk='write'),
    _tool('unlink_delivery_document',
          'Retira una asociación documental editable sin cambiar evidencia publicada o aprobada de Platform.',
          _unlink, {'expected_version': VERSION, 'request_id': REQUEST_ID, 'link_id': ID},
          ('expected_version', 'link_id'), risk='write'),
    _tool('download_delivery_document_pdf',
          'Obtiene un PDF documental o el respaldo congelado de una revisión como artefacto temporal ligado a la credencial MCP.',
          _document_pdf, {'link_id': ID, 'review_id': ID, 'evidence_id': ID}),
    _tool('download_delivery_contract_pdf',
          'Obtiene el contrato u otrosí consultable antes de publicar etapas; devuelve un PDF temporal autorizado.',
          _contract_pdf, {'kind': CONTRACT_KIND, 'node_id': ID}, ('kind', 'node_id')),
    _tool('attest_external_delivery_signature',
          'Constata la firma externa de contrato u otrosí con PDF, firmante, fecha y declaración administrativa tras confirmación.',
          _attest, {
              'kind': CONTRACT_KIND, 'node_id': ID, 'expected_version': VERSION,
              'request_id': REQUEST_ID,
              'asset_id': {'type': 'string', 'format': 'uuid',
                           'description': 'PDF completo de begin_upload/upload_asset_chunk/complete_upload; máximo 10 MB.'},
              'signer_name': {**TEXT, 'minLength': 1, 'maxLength': 255},
              'signed_at': {'type': 'string', 'format': 'date-time'},
              'attestation': {**TEXT, 'minLength': 1, 'maxLength': 20000},
          }, ('kind', 'node_id', 'expected_version', 'request_id', 'asset_id',
              'signer_name', 'signed_at', 'attestation'), risk='sensitive'),
]

for _public_tool in DELIVERY_TOOLS:
    for _argument, _field in _public_tool['input_schema']['properties'].items():
        if not _field.get('description'):
            _field['description'] = ARGUMENT_DESCRIPTIONS[_argument]
    if _public_tool['name'] in DELIVERY_PUBLIC_TOOLS:
        configure_public_tool(_public_tool, _actor)
