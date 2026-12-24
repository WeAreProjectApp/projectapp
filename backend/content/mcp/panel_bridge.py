import json
import re
from copy import deepcopy
from urllib.parse import urlencode
from uuid import UUID

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.http import HttpResponseBase, StreamingHttpResponse
from django.urls import resolve, reverse
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory, force_authenticate

from content.mcp.actor import mcp_actor
from content.mcp.context import current_mcp_context
from content.mcp.errors import normalize_error
from content.mcp.protocol import ToolError
from content.mcp.schema_policy import ASKED_KEY
from content.mcp.upload_tools import consume_upload, store_artifact
from content.models import McpUpload
from content.services.uploaded_pdf_service import pdf_bridge_artifacts

factory = APIRequestFactory()


def _json_safe(value):
    return json.loads(json.dumps(value, ensure_ascii=False, default=str))


def _error_message(payload, status_code):
    return normalize_error(payload, status_code)


def _response_filename(response, fallback):
    disposition = response.headers.get('Content-Disposition', '')
    match = re.search(r'filename\*?=(?:UTF-8\'\')?["\']?([^"\';]+)', disposition)
    return match.group(1) if match else fallback


def _artifact_payload(response, operation, route_kwargs=None):
    context = current_mcp_context()
    if context is None or context.credential is None:
        raise ToolError('No existe contexto para conservar el artefacto.', code='FORBIDDEN')
    if isinstance(response, StreamingHttpResponse):
        content = b''.join(response.streaming_content)
    else:
        content = response.content
    content_type = response.headers.get('Content-Type', 'application/octet-stream')
    extension = {
        'application/pdf': 'pdf',
        'text/csv': 'csv',
        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': 'xlsx',
    }.get(content_type.split(';', 1)[0], 'bin')
    filename = _response_filename(response, f'{operation["name"]}.{extension}')
    try:
        document_id = None
        if operation['name'] == 'render_document_pdf':
            if route_kwargs is None or 'document_id' not in route_kwargs:
                raise ToolError('La referencia al PDF requiere el ID del documento.')
            document_id = int(route_kwargs['document_id'])
        artifact = store_artifact(
            connector=context.connector,
            credential=context.credential,
            filename=filename,
            content_type=content_type,
            content=content,
            request=context.request,
        )
        if document_id is not None:
            from content.mcp.document_pdf_tools import pdf_download_reference

            artifact['download_ref'] = pdf_download_reference(
                context, document_id, artifact['asset_id'],
            )
        return artifact
    finally:
        # This internal response doesn't finish the outer MCP request. Calling
        # close() would emit request_finished and close its DB transaction too.
        for closer in response._resource_closers:
            try:
                closer()
            except Exception:
                pass
        response._resource_closers.clear()
        response.closed = True


def _impact_for(operation, arguments):
    data = arguments.get('data')
    values = {**(data if isinstance(data, dict) else {}), **arguments}
    shown = {'action', 'mode', *_never_assumed(operation['payload_schema'] or {})}
    identifiers = {
        key: value for key, value in values.items()
        if key.endswith(('_id', '_ids')) or key in shown
    }
    return {
        'summary': operation['confirmation_message'],
        'operation': operation['name'],
        'resources': identifiers,
    }


_PATH_DESCRIPTIONS = {
    'document_id': 'Id positivo del documento que se consulta o modifica.',
    'folder_id': 'Id positivo de la carpeta documental que se consulta o modifica.',
    'project_id': 'Id positivo del proyecto que se consulta o modifica.',
    'tag_id': 'Id positivo de la etiqueta documental.',
    'state_id': 'Id positivo del estado del catálogo documental o de proyectos.',
    'group_id': 'Id positivo del grupo del catálogo de estados.',
    'episode_id': 'Id positivo del episodio de estado del documento.',
    'note_id': 'Id positivo de la observación del documento.',
    'idea_id': 'Id positivo de la idea dentro del proyecto.',
    'collection_id': 'Id positivo de la recopilación de ideas del proyecto.',
    'phase_id': 'Id positivo de la fase comercial del proyecto.',
    'operation_id': 'Id positivo del traslado auditado de datos conservados.',
    'context_id': 'Id positivo del contexto de datos conservados del proyecto eliminado.',
    'asset_id': 'Id positivo del archivo de marca dentro del proyecto.',
}


def _is_uuid(schemas, name):
    return (schemas or {}).get(name, {}).get('format') == 'uuid'


def _path_properties(path_params, *, explicit=False, schemas=None):
    properties = {}
    for name in path_params:
        if name.endswith('_id') and not _is_uuid(schemas, name):
            properties[name] = (
                {'type': 'integer', 'minimum': 1}
                if explicit else {'type': ['integer', 'string']}
            )
        else:
            properties[name] = {'type': 'string'}
        if explicit:
            properties[name]['description'] = _PATH_DESCRIPTIONS.get(
                name,
                'Id del recurso que se consulta o modifica; entero positivo.'
                if name.endswith('_id') else f'Valor de {name} en la ruta del Panel, como texto.',
            )
            properties[name].update((schemas or {}).get(name, {}))
    return properties


def _validation_error(errors, *, message=None):
    if message is not None:
        errors = {**errors, 'detail': message}
    detail, code, fields = normalize_error(errors)
    raise ToolError(detail, code=code, details=fields)


def _field_error(field, message, *, code='invalid'):
    _validation_error({field: [serializers.ErrorDetail(message, code=code)]}, message=message)


def _refuse_unknown_fields(names):
    if names:
        _validation_error({
            name: [serializers.ErrorDetail('Campo desconocido o de solo lectura.', code='unknown_field')]
            for name in sorted(names)
        })


def _check_unknown_fields(values, properties):
    _refuse_unknown_fields(set(values) - set(properties))


def _require(names, values):
    missing = [name for name in names if name not in values]
    if missing:
        _validation_error({
            name: [serializers.ErrorDetail(f'{name} es obligatorio.', code='required')]
            for name in missing
        }, message=f'{missing[0]} es obligatorio.' if len(missing) == 1 else None)


def _unknown_inside(value, schema, path=''):
    """Where a closed object, also inside a list, gets a field that it does not publish: ``buttons.0.url``."""
    if isinstance(value, list):
        for index, item in enumerate(value):
            yield from _unknown_inside(item, schema.get('items', {}), f'{path}{index}.')
        return
    closed = [option['properties'] for option in (schema, *schema.get('oneOf', ()))
              if option.get('additionalProperties') is False and 'properties' in option]
    if not isinstance(value, dict) or len(closed) != 1:
        return
    for name, item in value.items():
        if name in closed[0]:
            yield from _unknown_inside(item, closed[0][name], f'{path}{name}.')
        else:
            yield f'{path}{name}'


def _merge_alias(values, arguments, alias):
    conflicts = sorted(key for key in arguments if key in values and arguments[key] != values[key])
    if conflicts:
        message = f'Campos contradictorios entre {alias} y argumentos.'
        _validation_error({
            name: [serializers.ErrorDetail(message, code='invalid')]
            for name in conflicts
        }, message=message)
    values.update(arguments)


def _allows_null(schema):
    field_type = schema.get('type', ())
    return (
        field_type == 'null'
        or isinstance(field_type, list) and 'null' in field_type
        or schema.get('nullable') is True
        or any(_allows_null(option) for key in ('anyOf', 'oneOf') for option in schema.get(key, []))
    )


def _never_assumed(schema):
    """The required fields that a view takes for an order when they are missing: for none, as a client, or for its default."""
    fields = {name: schema.get('properties', {}).get(name, {}) for name in schema.get('required', [])}
    return [name for name, field in fields.items() if field.get(ASKED_KEY) or _allows_null(field)]


def _check_payload(operation, arguments):
    """Refuse what a Panel view would not: a field that it drops inside a list, or a missing one that it fills in by itself."""
    schema = operation['payload_schema']
    values = arguments.get('data') or {}
    if not isinstance(values, dict):
        _field_error('data', 'query y data deben ser objetos JSON.')
    values = {**values, **{name: arguments[name] for name in schema['properties'] if name in arguments}}
    _refuse_unknown_fields(set(_unknown_inside(values, schema)))
    _require(_never_assumed(schema), values)
    return arguments


def encode_query_value(value, *, encoding='csv', field='query'):
    """Encode JSON query values consistently for GET and body-bearing requests."""
    if value is None:
        return None
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, (int, float, str)):
        return str(value)
    if isinstance(value, list):
        if any(isinstance(item, (dict, list)) for item in value):
            _field_error(field, 'La lista de consulta debe contener valores simples.')
        items = [encode_query_value(item, field=field) for item in value if item is not None]
        if encoding == 'repeat':
            return items
        if encoding == 'csv':
            return ','.join(items)
        _field_error(field, 'La codificación de consulta no es válida.')
    _field_error(field, 'El valor de consulta debe ser un valor simple o una lista.')


def _encode_query(query, schema):
    properties = schema.get('properties', {}) if schema is not None else {}
    default_encoding = 'repeat' if schema is None else 'csv'
    encoded = {}
    for name, value in query.items():
        field_schema = properties.get(name, {})
        if value is None and name in properties and not _allows_null(field_schema):
            _field_error(name, 'Este campo no puede ser nulo.', code='null')
        item = encode_query_value(value, encoding=field_schema.get('x-query-encoding', default_encoding), field=name)
        if item is not None:
            encoded[name] = item
    return encoded


def _request_for(method, url, *, query, data, files, if_match):
    headers = {'HTTP_IF_MATCH': if_match} if if_match else {}
    context = current_mcp_context()
    source_request = context.request if context is not None else None
    if source_request is not None:
        headers['HTTP_HOST'] = source_request.get_host()
    secure = bool(source_request and source_request.is_secure())
    method = method.lower()
    if method == 'get':
        return factory.get(url, data=query, secure=secure, **headers)
    if query:
        url = f'{url}?{urlencode(query, doseq=True)}'
    # Multipart cannot encode nested objects; the Panel parsers accept JSON strings.
    encoded = {key: json.dumps(value) if isinstance(value, (dict, list)) else ('' if value is None else value)
               for key, value in data.items()} if files else data
    payload = {**encoded, **files}
    request_factory = getattr(factory, method)
    return request_factory(
        url,
        data=payload,
        format='multipart' if files else 'json',
        secure=secure,
        **headers,
    )


def _mark_uploads(uploads, status):
    for upload in uploads:
        upload.status = status
        upload.consumed_at = timezone.now() if status == McpUpload.STATUS_CONSUMED else None
        upload.save(update_fields=['status', 'consumed_at', 'updated_at'])


def _read_uploads(operation, args):
    """Lock the files a tool names and hand them over as the Panel receives them."""
    files = {}
    uploads = []
    for argument_name, config in operation['asset_fields'].items():
        asset_id = args.pop(argument_name, None)
        if not asset_id:
            continue
        asset_ids = asset_id if config.get('many') else [asset_id]
        if not isinstance(asset_ids, list) or not asset_ids or any(not isinstance(item, str) for item in asset_ids):
            _field_error(argument_name, f'{argument_name} debe contener identificadores de archivo.')
        if len(set(asset_ids)) != len(asset_ids):
            _field_error(argument_name, 'No repitas archivos adjuntos.', code='duplicate')
        attachments = []
        for selected_asset_id in asset_ids:
            upload = consume_upload(
                selected_asset_id,
                allowed_content_types=set(config.get('content_types') or []),
            )
            with upload.file.open('rb') as source:
                attachments.append(SimpleUploadedFile(
                    upload.filename, source.read(), content_type=upload.content_type,
                ))
            uploads.append(upload)
        files[config['field']] = attachments if config.get('many') else attachments[0]
    return files, uploads


def _call_panel(operation, arguments, *, spent=None):
    """Run the Panel endpoint behind a tool; the caller owns the transaction.

    A durable caller has none and passes ``spent``, a list that receives the
    files taken before the endpoint runs.
    """
    if operation['name'] == 'update_pdf_document':
        from content.models import Document
        if not Document.objects.filter(pk=arguments.get('document_id'), content_format='pdf').exists():
            raise ToolError('El documento no es un PDF subido.', code='NOT_FOUND')
    args = deepcopy(arguments)
    envelope_aliases = operation.get('envelope_aliases', True)
    if not envelope_aliases:
        _check_unknown_fields({name: args[name] for name in ('data', 'query') if name in args}, ())
    payload_schema = operation.get('payload_schema')
    query_schema = operation.get('query_schema')
    explicit = payload_schema is not None or query_schema is not None
    is_get = operation['method'] == 'GET'
    if explicit:
        permitted = (set(operation['path_params']) | set(operation['asset_fields'])
                     | {'if_match'})
        if envelope_aliases and not is_get and payload_schema is not None:
            permitted.add('data')
        if payload_schema is not None:
            permitted.update(payload_schema.get('properties', {}))
        if query_schema is not None:
            permitted.update(query_schema.get('properties', {}))
            if envelope_aliases:
                permitted.add('query')
        if envelope_aliases:
            permitted.update({'data', 'query'})
        _check_unknown_fields(args, permitted)
    route_kwargs = {}
    for name in operation['path_params']:
        value = args.pop(name, None)
        if value in (None, ''):
            _field_error(name, f'{name} es obligatorio.', code='required')
        if _is_uuid(operation.get('path_schemas'), name):
            try:
                value = UUID(str(value))
            except ValueError:
                _field_error(name, f'{name} debe ser un UUID válido.')
        elif explicit and name.endswith('_id'):
            if isinstance(value, str) and re.fullmatch(r'[0-9]+', value):
                try:
                    value = int(value)
                except ValueError:
                    _field_error(name, f'{name} debe ser un identificador positivo.')
            if type(value) is not int or value < 1:
                _field_error(name, f'{name} debe ser un identificador positivo.')
        route_kwargs[name] = value
    query = args.pop('query', {})
    data = args.pop('data', {})
    query = {} if query is None and query_schema is None else query
    data = {} if data is None else data
    if not isinstance(query, dict):
        _field_error('query', 'query y data deben ser objetos JSON.')
    if not isinstance(data, dict):
        _field_error('data', 'query y data deben ser objetos JSON.')
    if query_schema is not None:
        query_fields = query_schema.get('properties', {})
        _check_unknown_fields(query, query_fields)
        declared = {name: args.pop(name) for name in query_fields if name in args}
        _merge_alias(query, declared, 'query')
        _require(query_schema.get('required', []), query)
    if_match = args.pop('if_match', '') or ''
    if spent is None:
        files, uploads = _read_uploads(operation, args)
    else:
        # The row locks end with this block, so the files are spent at once: no
        # other confirmation may send them while this one is on its way.
        with transaction.atomic():
            files, uploads = _read_uploads(operation, args)
            _mark_uploads(uploads, McpUpload.STATUS_CONSUMED)
        spent.extend(uploads)
    if is_get:
        query.update(args)
    else:
        if payload_schema is not None:
            _check_unknown_fields(data, payload_schema.get('properties', {}))
            _merge_alias(data, args, 'data')
            if envelope_aliases and query_schema is not None:
                # Documents and projects still leave the inside of an object to their serializers.
                _check_payload(operation, arguments)
        else:
            data.update(args)
    query = _encode_query(query, query_schema)
    url = reverse(operation['route_name'], kwargs=route_kwargs)
    request = _request_for(
        operation['method'],
        url,
        query=query,
        data=data,
        files=files,
        if_match=if_match,
    )
    force_authenticate(request, user=mcp_actor())
    match = resolve(url)
    response = match.func(request, *match.args, **match.kwargs)
    if not isinstance(response, Response):
        if isinstance(response, HttpResponseBase) and response.status_code < 400:
            return _artifact_payload(response, operation, route_kwargs)
        raise ToolError('La operación devolvió una respuesta no compatible.')
    if response.status_code >= 400:
        message, code, details = _error_message(response.data, response.status_code)
        raise ToolError(message, code=code, details=details)
    payload = _json_safe(response.data)
    if spent is None:
        _mark_uploads(uploads, McpUpload.STATUS_CONSUMED)
    return payload


@pdf_bridge_artifacts
@transaction.atomic
def _execute(operation, arguments):
    return _call_panel(operation, arguments)


def _execute_durably(operation, arguments):
    """Run a durable tool; a rejection means that nothing left, so its files are available again."""
    spent = []
    try:
        return _call_panel(operation, arguments, spent=spent)
    except ToolError:
        _mark_uploads(spent, McpUpload.STATUS_COMPLETE)
        raise


def panel_operation(
    name,
    description,
    route_name,
    *,
    method='GET',
    path_params=(),
    risk='read',
    requires_confirmation=False,
    confirmation_message='',
    asset_fields=None,
    payload_schema=None,
    query_schema=None,
    envelope_aliases=True,
    durable=False,
    path_schemas=None,
):
    # A durable tool spends its confirmation and its files first and then runs
    # outside any transaction, for endpoints that save before they send something out.
    if durable and not requires_confirmation:
        raise ValueError('Durable operations need a confirmation.')
    if len(description.strip()) < 40:
        description = (
            f'{description.rstrip(".")} usando las validaciones vigentes del Panel.'
        )
    operation = {
        'name': name,
        'route_name': route_name,
        'method': method.upper(),
        'path_params': tuple(path_params),
        'risk': risk,
        'requires_confirmation': requires_confirmation,
        'confirmation_message': confirmation_message or description,
        'asset_fields': asset_fields or {},
        'payload_schema': payload_schema,
        'query_schema': query_schema,
        'path_schemas': path_schemas or {},
        'envelope_aliases': envelope_aliases,
    }
    properties = {
        **_path_properties(path_params),
        'query': {
            'type': 'object',
            'description': 'Parámetros de consulta del endpoint del Panel.',
            'additionalProperties': True,
        },
        'data': {
            'type': 'object',
            'description': 'Payload validado por el serializer del Panel.',
            'additionalProperties': True,
        },
        'if_match': {
            'type': 'string',
            'description': 'ETag leído previamente, cuando el recurso lo ofrece.',
        },
    }
    explicit = payload_schema is not None or query_schema is not None
    # These tools publish their fields one by one, each with what it is for.
    flat = not envelope_aliases or query_schema is not None
    if explicit and flat:
        properties = {
            **(payload_schema.get('properties', {}) if payload_schema is not None else {}),
            **(query_schema.get('properties', {}) if query_schema is not None else {}),
            **_path_properties(path_params, explicit=True, schemas=path_schemas),
            'if_match': properties['if_match'],
        }
    elif payload_schema is not None:
        # Keep existing published envelopes for connectors that retain aliases.
        properties = {**_path_properties(path_params), **payload_schema['properties'],
                      'data': payload_schema, 'if_match': properties['if_match']}
    if not envelope_aliases:
        properties.pop('data', None)
        properties.pop('query', None)
    for argument_name, config in operation['asset_fields'].items():
        asset_schema = {'type': 'string', 'format': 'uuid'}
        if flat:
            asset_schema['description'] = 'UUID del asset temporal subido; aporta su archivo validado al Panel.'
        properties[argument_name] = (
            {'type': 'array', 'items': asset_schema, 'minItems': 1, 'uniqueItems': True,
             **({'description': 'UUIDs de los assets temporales subidos; al menos uno y sin repetir.'}
                if flat else {})}
            if config.get('many') else asset_schema
        )
    tool = {
        'name': name,
        'description': description,
        'risk': risk,
        'requires_confirmation': requires_confirmation,
        'confirmation_message': operation['confirmation_message'],
        'input_schema': {
            'type': 'object',
            'properties': properties,
            'required': (list(path_params) if envelope_aliases and query_schema is None else
                         list(dict.fromkeys([
                             *path_params,
                             *(payload_schema.get('required', []) if payload_schema is not None else []),
                             *(query_schema.get('required', []) if query_schema is not None else []),
                         ]))),
            'additionalProperties': not explicit,
        },
        'handler': lambda arguments: _execute(operation, arguments),
        '_panel_operation': operation,
    }
    if explicit and envelope_aliases:
        accepted_properties = deepcopy(properties)
        if operation['method'] != 'GET' and payload_schema is not None:
            accepted_properties['data'] = deepcopy(payload_schema)
        if query_schema is not None:
            accepted_properties['query'] = deepcopy(query_schema)
        tool['accepted_arguments_schema'] = {
            'type': 'object',
            'properties': accepted_properties,
            'required': list(dict.fromkeys(path_params)),
            'additionalProperties': False,
        }
    if requires_confirmation:
        tool['impact_builder'] = lambda arguments: _impact_for(operation, arguments)
        if envelope_aliases and query_schema is not None and payload_schema is not None:
            # Nobody is asked to confirm what would be refused afterwards.
            tool['prepare_arguments'] = lambda arguments: _check_payload(operation, arguments)
    if durable:
        tool['handler'] = lambda arguments: _execute_durably(operation, arguments)
        tool['durable_execution'] = True
    return tool
