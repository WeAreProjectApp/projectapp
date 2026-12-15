"""
Blog Publisher MCP: public JSON-RPC endpoint (token-authenticated) and
the panel management endpoints backing /panel/mcps.
"""
import logging
import time
import uuid
from urllib.parse import urlparse

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Max, Prefetch, Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone as tz
from django.utils.dateparse import parse_datetime
from rest_framework import exceptions, serializers, status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
    throttle_classes,
)
from rest_framework.negotiation import DefaultContentNegotiation
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from content.mcp.migration import catalog_retired_at
from content.mcp.confirmation import requires_durable_confirmation
from content.mcp.connectors import CONNECTORS, TOOLS_BY_SLUG, tools_for_credential  # noqa: F401
from content.mcp.context import McpExecutionContext, use_mcp_context
from content.mcp.principal import service_actor_for_connector
from content.mcp.errors import transport_exception_handler
from content.mcp.protocol import (
    DEFAULT_PROTOCOL_VERSION,
    LEGACY_PROTOCOL_VERSIONS,
    LIST_CACHE_TTL_MS,
    MODERN_PROTOCOL_VERSION,
    SUPPORTED_PROTOCOL_VERSIONS,
    handle_message,
)
from content.mcp.registry import infer_risk
from content.mcp.secure_link_tools import SECURE_LINK_TOOLS
from content.mcp.platform_secure_link_tools import PLATFORM_SECURE_LINK_TOOLS
from content.models import (
    McpActionIntent,
    McpConnector,
    McpCredential,
    McpRequestLog,
)
from content.permissions import IsSuperUser
from content.services.diagnostic_privacy import safe_mcp_error_code

logger = logging.getLogger(__name__)

LAST_USED_TOUCH_SECONDS = 60
MAX_MCP_RECENT_EVENTS = 10


class McpEndpointThrottle(AnonRateThrottle):
    scope = 'mcp'

    def get_cache_key(self, request, view):
        """Rate-limit each registered connector independently per client IP.

        Codex initializes every configured connector concurrently. Sharing one
        IP-only bucket made five legitimate connectors consume each other's
        allowance. Unknown slugs deliberately share one bucket so callers
        cannot evade the throttle by inventing paths.
        """
        slug = getattr(view, 'kwargs', {}).get('slug', '')
        connector_scope = slug if slug in CONNECTORS else 'unknown'
        ident = self.get_ident(request)
        return self.cache_format % {
            'scope': f'{self.scope}:{connector_scope}',
            'ident': ident,
        }


class McpContentNegotiation(DefaultContentNegotiation):
    """
    MCP clients probe with Accept: text/event-stream (SSE detection). DRF's
    default negotiation raises 406 before the view runs, but the Streamable
    HTTP spec requires a plain 405 for that probe. Fall back to the first
    renderer (JSON) instead of erroring so the view controls the response.
    """

    def select_renderer(self, request, renderers, format_suffix=None):
        try:
            return super().select_renderer(request, renderers, format_suffix)
        except exceptions.NotAcceptable:
            return (renderers[0], renderers[0].media_type)


def _origin_is_foreign(request):
    """
    Streamable HTTP spec: servers MUST validate the Origin header (DNS
    rebinding defense). claude.ai's MCP client DOES send
    Origin: https://claude.ai, so known MCP client origins are allowed
    alongside our own host; anything else is rejected.
    """
    origin = request.headers.get('Origin')
    if not origin:
        return False
    if origin in getattr(settings, 'MCP_ALLOWED_ORIGINS', []):
        return False
    if urlparse(origin).netloc != request.get_host():
        logger.warning('[MCP] origin_rejected code=FORBIDDEN')
        return True
    return False


def _touch_last_used(connector, credential=None):
    now = tz.now()
    connector_is_stale = (
        connector.last_used_at is None
        or (now - connector.last_used_at).total_seconds() >= LAST_USED_TOUCH_SECONDS
    )
    credential_is_stale = (
        credential is not None
        and (
            credential.last_used_at is None
            or (now - credential.last_used_at).total_seconds() >= LAST_USED_TOUCH_SECONDS
        )
    )
    if connector_is_stale:
        McpConnector.objects.filter(pk=connector.pk).update(last_used_at=now)
    if credential_is_stale:
        McpCredential.objects.filter(pk=credential.pk).update(last_used_at=now)


def _record_event(connector, event, ok=True, detail='', **metadata):
    """Best-effort activity logging — must never break the MCP response."""
    if connector is None:
        return
    try:
        McpRequestLog.record(
            connector, event, ok=ok, detail=detail, **metadata,
        )
    except Exception:
        logger.error(
            '[MCP] activity audit unavailable code=MCP_AUDIT_UNAVAILABLE '
            'event=%s connector=%s requestId=%s',
            event, connector.slug, metadata.get('request_id', ''),
        )


def _canonical_reference_uuid(value):
    if not isinstance(value, str) or len(value) != 36:
        return None
    try:
        parsed = uuid.UUID(value)
    except ValueError:
        return None
    return value if str(parsed) == value else None


def _reference_value(value, schema):
    if not isinstance(schema, dict):
        return None
    declared_types = schema.get('type', ())
    if isinstance(declared_types, str):
        declared_types = (declared_types,)
    if not isinstance(declared_types, (list, tuple)):
        return None
    if 'integer' in declared_types and type(value) is int and value > 0:
        return value
    if 'string' in declared_types and schema.get('format') == 'uuid':
        return _canonical_reference_uuid(value)
    return None


def _argument_object_refs(
    arguments, *, schema=None, prefix='', limit=25, reference_fields=(),
):
    """Read only named, typed paths in the selected tool's trusted schema."""
    refs = []
    if not isinstance(arguments, dict) or not isinstance(schema, dict) or limit < 1:
        return refs
    properties = schema.get('properties')
    if not isinstance(properties, dict):
        return refs
    for key, field_schema in properties.items():
        if not isinstance(field_schema, dict):
            continue
        if key not in arguments or key in {'request_id', 'requestId'}:
            continue
        value = arguments[key]
        field = f'{prefix}.{key}' if prefix else key
        if key.endswith(('_id', '_ids')) or key in reference_fields:
            safe_value = _reference_value(value, field_schema)
            if field_schema.get('type') == 'array' and isinstance(value, list):
                item_schema = field_schema.get('items', {})
                safe_value = [
                    reference for item in value[:20]
                    if (reference := _reference_value(item, item_schema)) is not None
                ] or None
            if safe_value is not None:
                refs.append({'field': field, 'value': safe_value})
        elif field_schema.get('type') == 'object' and isinstance(value, dict):
            refs.extend(
                _argument_object_refs(
                    value,
                    schema=field_schema,
                    prefix=field,
                    limit=limit - len(refs),
                    reference_fields=reference_fields,
                )
            )
        if len(refs) >= limit:
            break
    return refs[:limit]


def _registered_audit_tool(connector, tool_name, credential=None):
    return next(
        (tool for tool in tools_for_credential(connector.slug, credential)
         if tool['name'] == tool_name),
        None,
    )


def _tool_argument_refs(tool, arguments, *, limit=25):
    secure_link_tool_names = {
        tool['name'] for tool in SECURE_LINK_TOOLS + PLATFORM_SECURE_LINK_TOOLS
    }
    return _argument_object_refs(
        arguments, schema=tool.get('input_schema'), limit=limit,
        reference_fields=(
            ('replaces',) if tool['name'] in secure_link_tool_names else ()
        ),
    )


def _tool_call_object_refs(connector, credential, tool_name, params):
    if not isinstance(params, dict):
        return []
    tool = _registered_audit_tool(connector, tool_name, credential)
    if tool is None:
        return []
    arguments = params.get('arguments') or {}
    if not isinstance(arguments, dict):
        return []
    refs = []
    if tool_name not in {'confirm_action', 'cancel_action'}:
        return _tool_argument_refs(tool, arguments)
    confirmation_id = _canonical_reference_uuid(arguments.get('confirmation_id'))
    if not confirmation_id:
        return refs
    try:
        intent = McpActionIntent.objects.filter(
            pk=confirmation_id,
            connector=connector,
            credential=credential,
        ).only('tool_name', 'arguments').first()
    except (DjangoValidationError, TypeError, ValueError):
        intent = None
    if intent is None:
        return refs
    confirmed_tool = _registered_audit_tool(connector, intent.tool_name, credential)
    if confirmed_tool is None:
        return refs
    refs.append({'field': 'confirmed_tool', 'value': confirmed_tool['name']})
    refs.extend(_tool_argument_refs(confirmed_tool, intent.arguments, limit=24))
    return refs[:25]


def _record_tools_call(
    connector, credential, request_id, message, payload, duration_ms,
):
    params = message.get('params') or {}
    tool_name = params.get('name', '?') if isinstance(params, dict) else '?'
    result = (payload or {}).get('result') or {}
    error = (payload or {}).get('error')
    tool = _registered_audit_tool(connector, tool_name, credential) or {}
    tool_name = tool.get('name', 'unknown_tool')
    structured = result.get('structuredContent')
    structured_error = (
        structured.get('error') if isinstance(structured, dict) else None
    )
    metadata = {
        'credential': credential,
        'request_id': request_id,
        'tool_name': tool_name,
        'risk_level': tool.get('risk', ''),
        'duration_ms': duration_ms,
        'object_refs': _tool_call_object_refs(
            connector, credential, tool_name, params,
        ),
    }
    if error:
        error_code = safe_mcp_error_code(
            error.get('code') if isinstance(error, dict) else None,
        )
        _record_event(
            connector,
            'tool_call',
            ok=False,
            detail=f'{tool_name}: {error_code}',
            error_code=error_code,
            **metadata,
        )
    elif result.get('isError'):
        error_code = safe_mcp_error_code(
            structured_error.get('code')
            if isinstance(structured_error, dict) else None,
        )
        _record_event(
            connector,
            'tool_call',
            ok=False,
            detail=f'{tool_name}: {error_code}',
            error_code=error_code,
            **metadata,
        )
    else:
        _record_event(connector, 'tool_call', detail=tool_name, **metadata)


def _request_token(request, path_token):
    authorization = request.headers.get('Authorization', '')
    bearer = (
        authorization[7:].strip()
        if authorization.lower().startswith('bearer ') else ''
    )
    if bearer and path_token and bearer != path_token:
        return ''
    return bearer or path_token or ''


HEADER_MISMATCH = -32020
UNSUPPORTED_PROTOCOL_VERSION = -32022


def _jsonrpc_error(message, code, detail, *, data=None):
    msg_id = message.get('id') if isinstance(message, dict) else None
    error = {'code': code, 'message': detail}
    if data:
        error['data'] = data
    return {'jsonrpc': '2.0', 'id': msg_id, 'error': error}


def _message_meta(message):
    if not isinstance(message, dict):
        return {}
    params = message.get('params')
    if not isinstance(params, dict):
        return {}
    meta = params.get('_meta')
    return meta if isinstance(meta, dict) else {}


def _is_modern_request(request, message):
    return (
        request.headers.get('MCP-Protocol-Version', '').strip()
        == MODERN_PROTOCOL_VERSION
        or _message_meta(message).get('io.modelcontextprotocol/protocolVersion')
        == MODERN_PROTOCOL_VERSION
    )


def _request_protocol(request, message):
    """Validate the self-contained envelope for the modern MCP era."""
    header_version = request.headers.get('MCP-Protocol-Version', '').strip()
    meta = _message_meta(message)
    meta_version = str(
        meta.get('io.modelcontextprotocol/protocolVersion') or ''
    ).strip()
    for version in (header_version, meta_version):
        if version and version not in SUPPORTED_PROTOCOL_VERSIONS:
            return '', False, _jsonrpc_error(
                message,
                UNSUPPORTED_PROTOCOL_VERSION,
                f'Versión MCP no soportada: {version}.',
                data={'supportedVersions': list(SUPPORTED_PROTOCOL_VERSIONS)},
            )

    modern = (
        header_version == MODERN_PROTOCOL_VERSION
        or meta_version == MODERN_PROTOCOL_VERSION
    )
    if not modern:
        version = header_version or meta_version or DEFAULT_PROTOCOL_VERSION
        if version not in LEGACY_PROTOCOL_VERSIONS:
            version = DEFAULT_PROTOCOL_VERSION
        return version, False, None

    body_method = message.get('method', '') if isinstance(message, dict) else ''
    header_method = request.headers.get('Mcp-Method', '').strip()
    if (
        header_version != MODERN_PROTOCOL_VERSION
        or meta_version != MODERN_PROTOCOL_VERSION
        or not body_method
        or header_method != body_method
    ):
        return MODERN_PROTOCOL_VERSION, True, _jsonrpc_error(
            message,
            HEADER_MISMATCH,
            'Los headers MCP no coinciden con el cuerpo de la petición.',
        )

    client_capabilities = meta.get(
        'io.modelcontextprotocol/clientCapabilities'
    )
    if not isinstance(client_capabilities, dict):
        return MODERN_PROTOCOL_VERSION, True, _jsonrpc_error(
            message,
            -32602,
            'params._meta debe incluir clientCapabilities como objeto.',
        )
    client_info = meta.get('io.modelcontextprotocol/clientInfo')
    if client_info is not None and not isinstance(client_info, dict):
        return MODERN_PROTOCOL_VERSION, True, _jsonrpc_error(
            message,
            -32602,
            'clientInfo debe ser un objeto cuando se envía.',
        )

    if body_method == 'tools/call':
        params = message.get('params') or {}
        body_name = params.get('name', '') if isinstance(params, dict) else ''
        if request.headers.get('Mcp-Name', '').strip() != body_name:
            return MODERN_PROTOCOL_VERSION, True, _jsonrpc_error(
                message,
                HEADER_MISMATCH,
                'Mcp-Name no coincide con params.name.',
            )
    return MODERN_PROTOCOL_VERSION, True, None


def _decorate_modern_result(payload, spec, method):
    if not isinstance(payload, dict) or not isinstance(payload.get('result'), dict):
        return
    result = payload['result']
    result.setdefault('resultType', 'complete')
    meta = result.setdefault('_meta', {})
    if not isinstance(meta, dict):
        meta = {}
        result['_meta'] = meta
    meta.setdefault(
        'io.modelcontextprotocol/serverInfo',
        spec.server_info,
    )
    if method in {'server/discover', 'tools/list'}:
        result.setdefault('ttlMs', LIST_CACHE_TTL_MS)
        result.setdefault('cacheScope', 'private')


def _credential_for_request(connector, token):
    credential = connector.credential_for_token(token)
    if credential is not None:
        return credential
    # Expand/contract fallback for the brief deploy window before the data
    # migration has copied an old connector token into McpCredential.
    if connector.credentials.exists() or not connector.check_token(token):
        return None
    credential, _ = McpCredential.objects.get_or_create(
        connector=connector,
        label='Default',
        defaults={
            'token_hash': connector.token_hash,
            'token_prefix': connector.token_prefix,
            'catalog': 'legacy',
        },
    )
    return credential


def _record_usage_or_error(connector, credential, message, *, legacy):
    from content.mcp.migration import invalidate_observation, record_usage
    try:
        record_usage(connector, credential, message, legacy=legacy)
    except Exception as exc:
        if getattr(exc, 'code', None) == 'CONNECTOR_RETIRED':
            return Response(_jsonrpc_error(message, 'CONNECTOR_RETIRED', str(exc)), status=410)
        try:
            invalidate_observation()
        except Exception:
            logger.error('[MCP] observation invalidation unavailable code=MCP_AUDIT_UNAVAILABLE')
        logger.error('[MCP] usage evidence unavailable code=MCP_AUDIT_UNAVAILABLE')
        return Response(_jsonrpc_error(message, 'MCP_AUDIT_UNAVAILABLE',
                        'No se pudo registrar la operación. Intenta de nuevo.'), status=503)
    return None


@transaction.non_atomic_requests
@api_view(['POST'])
@authentication_classes([])  # token in URL is the credential; no session ⇒ no CSRF
@permission_classes([AllowAny])
@throttle_classes([McpEndpointThrottle])
def mcp_endpoint(request, slug, token=None):
    """
    MCP Streamable HTTP endpoint for a connector (e.g. blog).
    Plain-JSON responses only (no SSE) — WSGI-compatible by design. DRF
    answers GET (SSE probe) and DELETE (session termination) with the
    spec-mandated 405; McpContentNegotiation keeps an SSE-only Accept
    header from short-circuiting into a 406.
    """
    connector_for_log = McpConnector.objects.filter(slug=slug).first()

    if _origin_is_foreign(request):
        _record_event(
            connector_for_log, 'origin_rejected', ok=False,
            detail='origin_rejected',
        )
        return Response(
            _jsonrpc_error(None, 'FORBIDDEN', 'El origen de la solicitud no está permitido.'),
            status=403,
        )

    spec = CONNECTORS.get(slug)
    tools = TOOLS_BY_SLUG[spec.slug] if spec is not None else None
    connector = connector_for_log if (
        connector_for_log and (connector_for_log.is_active or connector_for_log.retired_at or connector_for_log.aliases_retired_at)
    ) else None
    request_token = _request_token(request, token)
    credential = (
        _credential_for_request(connector, request_token)
        if connector is not None and tools is not None else None
    )
    if tools is None or connector is None or credential is None:
        if connector_for_log and not connector_for_log.is_active:
            detail = 'Conector inactivo — actívalo en el panel'
        else:
            detail = 'Token inválido (¿fue regenerado?)'
        _record_event(connector_for_log, 'auth_error', ok=False, detail=detail)
        raise Http404

    legacy_catalog = spec.compatibility or credential.catalog != 'canonical'
    if connector.retired_at or (credential.catalog != 'canonical' and catalog_retired_at(connector, credential)):
        return Response(_jsonrpc_error(None, 'CONNECTOR_RETIRED',
                        ('Este acceso está retirado. Usa commercial, offerings o programs según la función.'
                         if slug == 'commercial' else
                         f'Este acceso está retirado. Usa {spec.canonical_area} con una credencial nueva.')), status=410)
    tools = tools_for_credential(slug, credential)
    if not connector.is_active:
        raise Http404

    try:
        raw_message = request.data
    except exceptions.ParseError:
        usage_error = _record_usage_or_error(connector, credential, {}, legacy=legacy_catalog)
        if usage_error is not None:
            return usage_error
        raise
    modern_hint = _is_modern_request(request, raw_message)
    message = raw_message
    header_method = request.headers.get('Mcp-Method')
    if (
        not modern_hint
        and header_method
        and (not isinstance(message, dict) or not message.get('method'))
    ):
        params = {}
        if header_method == 'tools/call':
            params = {
                'name': request.headers.get('Mcp-Name', ''),
                'arguments': message if isinstance(message, dict) else {},
            }
        message = {
            'jsonrpc': '2.0',
            'id': request.headers.get('Mcp-Request-Id', str(uuid.uuid4())),
            'method': header_method,
            'params': params,
        }
    call_params = message.get('params') if isinstance(message, dict) else None
    call_name = call_params.get('name') if isinstance(call_params, dict) else None
    hidden_call = any(tool['name'] == call_name and tool.get('_hidden') for tool in tools)
    if connector.aliases_retired_at and credential.catalog != 'pre_split':
        from content.mcp.connectors import LEGACY_TOOLS_BY_SLUG
        retired_names = {tool['name'] for tool in LEGACY_TOOLS_BY_SLUG[slug]} - {tool['name'] for tool in TOOLS_BY_SLUG[slug]}
        hidden_call = hidden_call or (isinstance(call_name, str) and call_name in retired_names)
    usage_error = _record_usage_or_error(
        connector, credential, message, legacy=legacy_catalog or hidden_call,
    )
    if usage_error is not None:
        return usage_error

    protocol_version, is_modern, protocol_error = _request_protocol(
        request, message,
    )
    request_id = str(uuid.uuid4())
    if protocol_error:
        response = Response(protocol_error, status=status.HTTP_400_BAD_REQUEST)
        response['Mcp-Protocol-Version'] = (
            protocol_version or MODERN_PROTOCOL_VERSION
        )
        response['Mcp-Request-Id'] = request_id
        return response

    actor = credential.actor or service_actor_for_connector(connector)
    if credential.actor_id != actor.id:
        credential.actor = actor
        credential.save(update_fields=['actor', 'updated_at'])
    context = McpExecutionContext(
        connector=connector,
        credential=credential,
        request_id=request_id,
        actor=actor,
        request=request,
        protocol_version=protocol_version,
    )
    started = time.monotonic()
    params = message.get('params', {}) if isinstance(message, dict) else {}
    durable_confirmation = (
        isinstance(message, dict) and message.get('method') == 'tools/call'
        and isinstance(params, dict) and params.get('name') == 'confirm_action'
        and requires_durable_confirmation(params.get('arguments'), tools, context)
    )
    # Ordinary tools keep one atomic history operation. Only a confirmed durable
    # delivery manages its own transactions, so SMTP cannot roll back its claim.
    with use_mcp_context(context, atomic_history=not durable_confirmation):
        http_status, payload = handle_message(
            message,
            tools,
            context=context,
            connector=spec,
        )
    method = message.get('method') if isinstance(message, dict) else ''
    if isinstance(payload, dict) and isinstance(payload.get('result'), dict) and (legacy_catalog or hidden_call):
        payload['result'].setdefault('_meta', {})['deprecation'] = {
            'replacement': spec.canonical_area,
            **({'replacements': ['commercial', 'offerings', 'programs']} if slug == 'commercial' else
               {'replacements': ['projects', 'data-integrity'],
                'tool_replacement': 'data-integrity' if isinstance(params, dict) and params.get('name') in {
                    'describe_integrity_rules', 'list_integrity_findings', 'preview_integrity_fixes',
                    'apply_integrity_fixes', 'list_integrity_operations', 'preview_integrity_operation_undo',
                    'undo_integrity_operation'} else 'projects'} if slug == 'projects' else {}),
            'message': 'Este acceso está en retirada; migra al catálogo canónico con una credencial nueva.',
            'minimum_compatibility_days': 30,
        }
    if is_modern:
        _decorate_modern_result(payload, spec, method)
    duration_ms = max(0, round((time.monotonic() - started) * 1000))

    if isinstance(message, dict):
        if method in ('initialize', 'server/discover'):
            _record_event(
                connector,
                'handshake' if method == 'initialize' else 'discovery',
                detail=f'{method} OK',
                credential=credential,
                request_id=request_id,
                duration_ms=duration_ms,
            )
        elif method == 'tools/call':
            _touch_last_used(connector, credential)
            _record_tools_call(
                connector, credential, request_id, message, payload, duration_ms,
            )

    if payload is None:
        response = Response(status=http_status)
        response['Mcp-Protocol-Version'] = protocol_version
        response['Mcp-Request-Id'] = request_id
        return response
    response = Response(payload, status=http_status)
    if http_status == 200:
        response['X-Accel-Buffering'] = 'no'
    response['Cache-Control'] = 'no-store, max-age=0'
    response['Pragma'] = 'no-cache'
    if method == 'initialize' and isinstance(payload, dict):
        protocol_version = (
            payload.get('result', {}).get('protocolVersion')
            or protocol_version
        )
    response['Mcp-Protocol-Version'] = protocol_version
    response['Mcp-Request-Id'] = request_id
    return response


# api_view exposes the wrapped APIView class as .cls; override negotiation so
# an SSE-only Accept header reaches the view instead of 406ing in initial().
mcp_endpoint.cls.content_negotiation_class = McpContentNegotiation
mcp_endpoint.cls.get_exception_handler = lambda self: transport_exception_handler


# ---------------------------------------------------------------------------
# Panel management endpoints (/panel/mcps) — session + CSRF, superuser only
# ---------------------------------------------------------------------------

def _connector_payload(connector):
    from content.mcp.presentation import connector_capabilities, connector_description, connector_name, section_note

    spec = CONNECTORS.get(connector.slug)
    tools = TOOLS_BY_SLUG.get(connector.slug, [])
    if hasattr(connector, '_panel_recent_events'):
        recent_events = connector._panel_recent_events
    else:
        recent_events = connector.request_logs.select_related('credential')[:MAX_MCP_RECENT_EVENTS]
    if hasattr(connector, '_panel_credentials'):
        connector_credentials = connector._panel_credentials
    else:
        connector_credentials = connector.credentials.select_related('actor').all()
    recent = [
        {
            'event': e.event,
            'ok': e.ok,
            'detail': e.detail,
            'request_id': e.request_id,
            'tool_name': e.tool_name,
            'risk': e.risk_level,
            'error_code': e.error_code,
            'duration_ms': e.duration_ms,
            'object_refs': e.object_refs,
            'credential_prefix': (
                e.credential.token_prefix if e.credential_id else ''
            ),
            'created_at': e.created_at.isoformat(),
        }
        for e in recent_events
    ]
    if not recent:
        connection_status = 'none'
    elif recent[0]['ok']:
        connection_status = 'connected'
    else:
        connection_status = 'error'
    risk_counts = {'read': 0, 'write': 0, 'sensitive': 0}
    for tool in tools:
        risk_counts[tool.get('risk', infer_risk(tool['name']))] += 1
    credentials = [
        {
            'id': credential.id,
            'label': credential.label,
            'catalog': credential.catalog,
            'income_kinds': credential.income_kinds,
            'is_retired': bool(connector.retired_at or (credential.catalog != 'canonical' and catalog_retired_at(connector, credential))),
            'migrated_at': credential.migrated_at,
            'token_prefix': credential.token_prefix,
            'allowed_tools': credential.allowed_tools,
            'actor': credential.actor.username if credential.actor_id else None,
            'is_usable': credential.is_usable,
            'expires_at': (
                credential.expires_at.isoformat() if credential.expires_at else None
            ),
            'revoked_at': (
                credential.revoked_at.isoformat() if credential.revoked_at else None
            ),
            'last_used_at': (
                credential.last_used_at.isoformat()
                if credential.last_used_at else None
            ),
        }
        for credential in connector_credentials
    ]
    from content.mcp.connectors import LEGACY_TOOLS_BY_SLUG
    from content.mcp.connectors import PRE_SPLIT_TOOLS_BY_SLUG
    legacy_tools = LEGACY_TOOLS_BY_SLUG.get(connector.slug, [])
    return {
        'pre_split_tools': [
            {'name': tool['name'], 'description': tool['description'], 'risk': tool['risk'],
             'requires_confirmation': bool(tool.get('requires_confirmation'))}
            for tool in PRE_SPLIT_TOOLS_BY_SLUG.get(connector.slug, [])
        ] if any(item['catalog'] == 'pre_split' for item in credentials) else [],
        'legacy_tools': [
            {'name': tool['name'], 'description': tool['description'], 'risk': tool['risk'],
             'requires_confirmation': bool(tool.get('requires_confirmation'))}
            for tool in legacy_tools
        ] if any(item['catalog'] == 'legacy' for item in credentials) else [],
        'slug': connector.slug,
        'module_id': spec.module_id if spec else None,
        'lifecycle': 'retired' if connector.retired_at else 'deprecated' if spec and spec.compatibility else 'canonical',
        'replacement': spec.canonical_area if spec else None,
        'replacement_name': connector_name(spec.canonical_area) if spec else None,
        'migration_started_at': connector.migration_started_at,
        'consumers_verified_at': connector.consumers_verified_at,
        'aliases_retired_at': connector.aliases_retired_at,
        'pre_split_started_at': connector.pre_split_started_at,
        'pre_split_retired_at': connector.pre_split_retired_at,
        'last_legacy_use_at': getattr(connector, '_panel_last_legacy_use', None),
        'version': spec.version if spec is not None else None,
        'name': connector_name(connector.slug, connector.name),
        'description': connector_description(connector.slug, connector.description),
        'capabilities': connector_capabilities(connector.slug, tools),
        'section_note': section_note(connector.slug),
        'is_active': connector.is_active and connector.retired_at is None,
        'has_token': bool(connector.token_hash),
        'token_prefix': connector.token_prefix,
        'last_used_at': connector.last_used_at.isoformat() if connector.last_used_at else None,
        'connection_status': connection_status,
        'tool_count': len(tools),
        'risk_counts': risk_counts,
        'is_legacy': bool(spec and spec.compatibility),
        'credentials': credentials,
        'recent_events': recent,
        'tools': [
            {
                'name': tool['name'],
                'title': tool.get('title'),
                'description': tool['description'],
                'risk': tool.get('risk'),
                'requires_confirmation': bool(tool.get('requires_confirmation')),
                'annotations': tool.get('annotations', {}),
            }
            for tool in tools
        ],
    }


@api_view(['GET'])
@permission_classes([IsSuperUser])
def list_mcp_connectors(request):
    """List MCP connectors for /panel/mcps."""
    connectors = (
        McpConnector.objects
        .annotate(_panel_last_legacy_use=Max(
            'mcpusagedaily__last_used_at', filter=Q(mcpusagedaily__legacy=True),
        ))
        .prefetch_related(
            Prefetch(
                'request_logs',
                queryset=McpRequestLog.objects.select_related('credential')
                .order_by('-created_at', '-id')[:MAX_MCP_RECENT_EVENTS],
                to_attr='_panel_recent_events',
            ),
            Prefetch(
                'credentials',
                queryset=McpCredential.objects.select_related('actor'),
                to_attr='_panel_credentials',
            ),
        )
        .filter(retired_at__isnull=True)
        .order_by('slug')
    )
    return Response([_connector_payload(c) for c in connectors if c.slug in CONNECTORS], status=status.HTTP_200_OK)


@api_view(['POST'])
@permission_classes([IsSuperUser])
def generate_mcp_connector_token(request, slug):
    """Create/rotate the connector token. The full URL is returned ONCE."""
    connector = get_object_or_404(McpConnector, slug=slug)
    if connector.retired_at or connector.aliases_retired_at:
        return Response({'code': 'CONNECTOR_RETIRED', 'detail': 'Crea una credencial del catálogo canónico.'}, status=409)
    token = connector.generate_token()
    credential = connector.credentials.get(label='Default')
    credential.actor = service_actor_for_connector(connector)
    credential.save(update_fields=['actor', 'updated_at'])
    logger.info('[MCP] token rotated for connector %s by %s', slug, request.user.username)
    # Build from the request host so staging/local instances hand out URLs
    # that actually point at themselves (the token only exists in their DB).
    connector_url = request.build_absolute_uri(f'/api/mcp/{connector.slug}/{token}/')
    return Response({
        'connector_url': connector_url,
        'bearer_endpoint': request.build_absolute_uri(f'/api/mcp/{connector.slug}/'),
        'credential': token,
        'token_prefix': connector.token_prefix,
    }, status=status.HTTP_200_OK)


def _credential_expiry(raw_value):
    if raw_value in (None, ''):
        return None
    value = parse_datetime(str(raw_value))
    if value is not None and tz.is_naive(value):
        value = tz.make_aware(value, tz.get_current_timezone())
    if value is None or value <= tz.now():
        raise serializers.ValidationError('expires_at debe ser una fecha futura ISO 8601.')
    return value


def _allowed_tools(connector, raw_tools, credential=None):
    if raw_tools in (None, []):
        return []
    if not isinstance(raw_tools, list) or not all(isinstance(item, str) for item in raw_tools):
        raise serializers.ValidationError('allowed_tools debe ser una lista de nombres.')
    if credential is not None and credential.catalog != 'canonical':
        from content.mcp.consumer_migration import source_tools
        catalog = source_tools(credential)
    else:
        catalog = TOOLS_BY_SLUG.get(connector.slug, [])
    available = {tool['name'] for tool in catalog}
    unknown = sorted(set(raw_tools) - available)
    if unknown:
        raise serializers.ValidationError(
            f'Herramientas desconocidas: {", ".join(unknown)}.'
        )
    return sorted(set(raw_tools))


@api_view(['POST'])
@permission_classes([IsSuperUser])
def create_mcp_credential(request, slug):
    connector = get_object_or_404(McpConnector, slug=slug)
    spec = CONNECTORS.get(slug)
    if spec is None or spec.compatibility or connector.retired_at:
        return Response({'code': 'CONNECTOR_DEPRECATED', 'detail': 'Crea la credencial en el conector canónico.',
                         'replacement': spec.canonical_area if spec else None}, status=409)
    label = str(request.data.get('label') or '').strip()
    if not label:
        return Response({'label': 'La etiqueta es obligatoria.'}, status=400)
    if len(label) > McpCredential._meta.get_field('label').max_length:
        return Response(
            {'label': 'La etiqueta no puede superar 100 caracteres.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    try:
        allowed_tools = _allowed_tools(connector, request.data.get('allowed_tools'))
        expires_at = _credential_expiry(request.data.get('expires_at'))
    except serializers.ValidationError as exc:
        return Response({'detail': exc.detail}, status=400)
    source = None
    if request.data.get('migrate_from_credential_id') is not None:
        from content.mcp.consumer_migration import translated_grants
        from content.mcp.protocol import ToolError
        source = get_object_or_404(McpCredential, pk=request.data['migrate_from_credential_id'])
        if not source.is_usable:
            return Response({'code': 'FORBIDDEN', 'detail': 'La credencial de origen está revocada o vencida.'}, status=409)
        try:
            allowed_tools, income_kinds = translated_grants(source, connector.slug)
        except ToolError as exc:
            return Response({'code': exc.code, 'detail': str(exc)}, status=409)
        if source.expires_at and (expires_at is None or expires_at > source.expires_at):
            expires_at = source.expires_at
    else:
        income_kinds = []
    if source is not None and source.actor_id is None:
        source.actor = service_actor_for_connector(source.connector)
        source.save(update_fields=['actor', 'updated_at'])
    credential = McpCredential(
        connector=connector,
        income_kinds=income_kinds,
        label=label,
        token_hash='pending',
        actor=source.actor if source else service_actor_for_connector(connector),
        allowed_tools=allowed_tools,
        expires_at=expires_at,
    )
    try:
        with transaction.atomic():
            token = credential.generate_token()
    except IntegrityError:
        return Response(
            {'label': 'Ya existe una credencial con esa etiqueta.'},
            status=status.HTTP_409_CONFLICT,
        )
    return Response({
        'id': credential.id,
        'label': credential.label,
        'credential': token,
        'token_prefix': credential.token_prefix,
        'bearer_endpoint': request.build_absolute_uri(f'/api/mcp/{connector.slug}/'),
        'connector_url': request.build_absolute_uri(
            f'/api/mcp/{connector.slug}/{token}/'
        ),
        'allowed_tools': credential.allowed_tools,
        'expires_at': credential.expires_at.isoformat() if credential.expires_at else None,
    }, status=status.HTTP_201_CREATED)


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsSuperUser])
def mcp_credential_detail(request, slug, credential_id):
    connector = get_object_or_404(McpConnector, slug=slug)
    credential = get_object_or_404(
        McpCredential, pk=credential_id, connector=connector,
    )
    if request.method == 'DELETE':
        credential.revoked_at = tz.now()
        credential.save(update_fields=['revoked_at', 'updated_at'])
        if credential.label == 'Default':
            connector.token_hash = ''
            connector.token_prefix = ''
            connector.save(update_fields=['token_hash', 'token_prefix', 'updated_at'])
        return Response(status=status.HTTP_204_NO_CONTENT)
    if connector.retired_at or (credential.catalog != 'canonical' and catalog_retired_at(connector, credential)):
        return Response({'code': 'CONNECTOR_RETIRED', 'detail': 'Este acceso está retirado; puedes revocarlo.'}, status=409)
    try:
        if 'allowed_tools' in request.data:
            credential.allowed_tools = _allowed_tools(
                connector, request.data.get('allowed_tools'), credential,
            )
        if 'expires_at' in request.data:
            credential.expires_at = _credential_expiry(request.data.get('expires_at'))
    except serializers.ValidationError as exc:
        return Response({'detail': exc.detail}, status=400)
    credential.save(update_fields=['allowed_tools', 'expires_at', 'updated_at'])
    return Response(_connector_payload(connector), status=status.HTTP_200_OK)


@api_view(['POST'])
@permission_classes([IsSuperUser])
def rotate_mcp_credential(request, slug, credential_id):
    """Rotate one credential and reveal the replacement secret exactly once."""
    connector = get_object_or_404(McpConnector, slug=slug)
    credential = get_object_or_404(
        McpCredential, pk=credential_id, connector=connector,
    )
    if connector.retired_at or (credential.catalog != 'canonical' and catalog_retired_at(connector, credential)):
        return Response({'code': 'CONNECTOR_RETIRED', 'detail': 'Crea una credencial del catálogo canónico.'}, status=409)
    token = credential.generate_token()
    if credential.label == 'Default':
        connector.token_hash = credential.token_hash
        connector.token_prefix = credential.token_prefix
        connector.save(update_fields=['token_hash', 'token_prefix', 'updated_at'])
    logger.info(
        '[MCP] credential %s rotated for connector %s by %s',
        credential.id, slug, request.user.username,
    )
    return Response({
        'id': credential.id,
        'label': credential.label,
        'credential': token,
        'token_prefix': credential.token_prefix,
        'bearer_endpoint': request.build_absolute_uri(f'/api/mcp/{connector.slug}/'),
        'connector_url': request.build_absolute_uri(
            f'/api/mcp/{connector.slug}/{token}/'
        ),
        'allowed_tools': credential.allowed_tools,
        'expires_at': credential.expires_at.isoformat() if credential.expires_at else None,
    }, status=status.HTTP_200_OK)


@api_view(['PATCH'])
@permission_classes([IsSuperUser])
def update_mcp_connector(request, slug):
    """Toggle is_active."""
    connector = get_object_or_404(McpConnector, slug=slug)
    if connector.retired_at:
        return Response({'code': 'CONNECTOR_RETIRED', 'detail': 'El conector está retirado.'}, status=409)
    if 'is_active' in request.data:
        try:
            is_active = serializers.BooleanField().to_internal_value(request.data['is_active'])
        except serializers.ValidationError:
            return Response(
                {'is_active': 'Valor booleano inválido.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        connector.is_active = is_active
        connector.save(update_fields=['is_active', 'updated_at'])
        logger.info(
            '[MCP] connector %s %s by %s',
            slug, 'activated' if connector.is_active else 'deactivated',
            request.user.username,
        )
    return Response(_connector_payload(connector), status=status.HTTP_200_OK)
