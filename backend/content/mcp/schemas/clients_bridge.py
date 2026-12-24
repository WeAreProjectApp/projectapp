"""What each client tool takes: the fields that its Panel view reads, and no others."""
from content.mcp.schema_policy import closed_object
from content.mcp.schemas.panel_inputs import choice, number, reads, text, writes
from content.models import EmailLog

_CLIENT_ID = {'description': 'Id del perfil del cliente, de list_clients.'}
_LOG_ID = {'description': 'Id del correo, de list_client_emails.'}

CLIENTS_BRIDGE_SCHEMAS = {
    'get_client_status_counts': reads({
        'search': text('Cuenta sólo los clientes que tienen este texto en el nombre, la empresa o el correo.'),
    }),
    'preview_client_archive': reads(client_id=_CLIENT_ID),
    'archive_client': writes({
        'transitions': {
            'type': 'array',
            'items': closed_object({
                'project_id': number('Id del proyecto que se suspende.'),
                'impact_token': text('El impact_token de ese proyecto en la vista previa.', minLength=1),
            }, ('project_id', 'impact_token')),
            'description': (
                'Todos los proyectos que devuelve preview_client_archive en projects. Si el cliente no tiene ninguno, no hace falta. '
                'Si esa lista cambió desde la vista previa, no se archiva nada.'
            ),
        },
    }, client_id=_CLIENT_ID),
    'unarchive_client': writes(client_id={
        'description': 'Id del perfil de un cliente archivado, de list_clients. Sus proyectos siguen suspendidos.',
    }),
    'list_client_emails': reads({
        'audience': choice(
            'client trae lo que se le mandó al cliente; internal, los avisos internos sobre lo suyo; security, los de acceso. '
            'Omitido, todo.',
            *EmailLog.Audience.values,
        ),
        'page': number('Página desde 1, con 20 correos cada una.', default=1),
    }, client_id=_CLIENT_ID),
    'read_client_email_body': reads(client_id=_CLIENT_ID, log_id=_LOG_ID),
    'retry_client_email': writes(client_id=_CLIENT_ID, log_id={
        'description': 'Id de un correo que falló, de list_client_emails, con is_retryable en true.',
    }),
}
