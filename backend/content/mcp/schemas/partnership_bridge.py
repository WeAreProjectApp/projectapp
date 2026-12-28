"""What each tool of the Partnership Program takes: the fields that its Panel view reads, and no others."""
from content.mcp.schema_policy import closed_object
from content.mcp.schemas.panel_inputs import asked, choice, day, money, number, reads, text, writes
from content.models import FinancingAgreement

_AGREEMENT_ID = {'description': 'Id del acuerdo, de list_partnership_agreements.'}
_LANGUAGE = {'lang': choice('Idioma del programa.', 'es', 'en', default='es')}

# The view refuses a policy without one of them; here they are asked for so that whoever confirms sees the whole policy.
_POLICY = {name: asked(schema) for name, schema in {
    'minimum_project_value_cop': money('Valor mínimo del proyecto en COP, mayor que cero.', minimum=0.01),
    'maximum_project_value_cop': money('Valor máximo del proyecto en COP, mayor que el mínimo.', minimum=0.01),
    'financing_months': number('Meses en los que se paga lo financiado, con una cuota cada uno.', maximum=36),
    'maximum_financed_percent': money(
        'Porcentaje del valor que se puede financiar, como máximo. El resto es el aporte inicial.', minimum=1, maximum=99,
    ),
    'late_hosting_increase_percent': money(
        'Porcentaje que sube el hosting por cada cuota que no se paga a tiempo; se acumula y no baja.', minimum=0, maximum=100,
    ),
    'installment_due_day_start': number('Primer día del mes en que puede vencer una cuota.', maximum=28),
    'installment_due_day_end': number(
        'Último día del mes en que puede vencer una cuota, desde installment_due_day_start.', maximum=28,
    ),
}.items()}

_AGREEMENT = {
    'client_id': number('Id del perfil del cliente, de list_clients.'),
    'source_proposal_id': number(
        'Id de la propuesta de la que sale, del mismo cliente; null lo deja sin propuesta.', type=['integer', 'null'],
    ),
    'source_project_id': number(
        'Id del proyecto del que sale, del mismo cliente; null lo deja sin proyecto.', type=['integer', 'null'],
    ),
    'template_id': number(
        'Id de la plantilla, de list_partnership_templates. Omitida al crear, la predeterminada. Cambiarla reemplaza el texto del '
        'acuerdo, si no va contract_markdown.',
    ),
    'client_full_name': text(
        'Nombre del cliente en el acuerdo. Omitido al crear o al cambiar de cliente, el de su ficha, como los otros 5 datos suyos.',
        maxLength=311,
    ),
    'client_company': text('Empresa del cliente en el acuerdo.', maxLength=200),
    'client_id_type': text('Tipo de documento del cliente; por ejemplo, NIT o C.C.', maxLength=20),
    'client_id_number': text('Número de ese documento.', maxLength=32),
    'client_email': text('Correo del cliente en el acuerdo.', format='email'),
    'client_phone': text('Teléfono del cliente en el acuerdo.', maxLength=30),
    'original_contract_reference': text('Referencia del contrato original.', minLength=1, maxLength=255),
    'original_contract_date': day('Fecha del contrato original.'),
    'project_name': text('Proyecto o producto que se financia.', minLength=1, maxLength=255),
    'financed_scope': text('Alcance que se financia.'),
    'modality': choice(
        'Duración de la alianza: de ella sale la fecha final. Un segundo ciclo es siempre five_year.',
        *FinancingAgreement.Modality.values,
    ),
    'partnership_start_date': day('Inicio de la alianza.'),
    'currency': choice('Moneda del acuerdo. Omitida al crear, COP.', 'COP', 'USD'),
    'total_value': money('Valor total, entre los límites de la política.', minimum=0),
    'initial_payment': money('Aporte inicial. Lo que falta hasta total_value es lo que se financia.', minimum=0),
    'hosting_value': money('Costo vigente del hosting en cada período, mayor que cero.', minimum=0),
    'hosting_period': choice(
        'Cada cuánto se paga el hosting. Omitido al crear, monthly.', *FinancingAgreement.HostingPeriod.values,
    ),
    'first_installment_date': day(
        'Vencimiento de la primera cuota, en los días que permite la política: de él salen las demás. Omitido al crear, el mes que '
        'viene. Con installment_schedule no cuenta.',
    ),
    'installment_schedule': {
        'type': 'array',
        'items': closed_object({
            'number': number('Como viene de get_partnership_agreement. No cambia nada: se numeran por su lugar en la lista.'),
            'due_date': day('Vencimiento de la cuota.'),
            'amount': money('Valor de la cuota.', minimum=0.01),
        }, ('due_date', 'amount')),
        'description': (
            'Todas las cuotas, cuando no son iguales: una por mes de la política, en orden, y que sumen lo financiado. Si va '
            'alguno de total_value, initial_payment o currency, aunque no cambie, y no van las cuotas, se rehacen iguales.'
        ),
    },
    'contract_markdown': text(
        'Texto del acuerdo en Markdown, con los marcadores de list_partnership_templates. Omitido al crear, el de la plantilla.',
    ),
}

PARTNERSHIP_BRIDGE_SCHEMAS = {
    'get_financing_program': reads(_LANGUAGE),
    'render_financing_program_pdf': reads(_LANGUAGE),
    'get_partnership_settings': reads(),
    'publish_partnership_policy': writes(_POLICY, tuple(_POLICY)),
    'list_partnership_agreements': reads({
        'archived': choice('true trae sólo los archivados y all, todos.', 'false', 'true', 'all', default='false'),
        'q': text('Texto a buscar en el número, el cliente, la empresa, el proyecto o la referencia del contrato.'),
        'status': choice('Sólo los que están en ese estado.', *FinancingAgreement.Status.values),
        'modality': choice('Sólo los de esa duración.', *FinancingAgreement.Modality.values),
        'cycle': number('Sólo los de ese ciclo.', enum=[1, 2]),
        'limit': number('Cuántos trae.', maximum=100, default=25),
        'offset': number('Cuántos se saltea antes.', minimum=0, default=0),
    }),
    'create_partnership_agreement': writes(_AGREEMENT, (
        'client_id', 'original_contract_reference', 'original_contract_date', 'project_name', 'financed_scope', 'modality',
        'partnership_start_date', 'total_value', 'initial_payment', 'hosting_value',
    )),
    'get_partnership_agreement': reads(agreement_id=_AGREEMENT_ID),
    'update_partnership_agreement': writes(_AGREEMENT, agreement_id={
        'description': 'Id de un acuerdo en borrador y sin archivar, de list_partnership_agreements.',
    }),
    'list_partnership_templates': reads(),
    'get_partnership_client_context': reads(
        {'client_id': number('Id del perfil de un cliente sin archivar, de list_clients.')}, ('client_id',),
    ),
    'render_partnership_agreement_pdf': reads(agreement_id=_AGREEMENT_ID),
    'download_partnership_signed_pdf': reads(agreement_id=_AGREEMENT_ID),
    'transition_partnership_agreement': writes({
        'completion_note': text('Con complete, y ahí es obligatoria: la constancia de que se pagó todo.'),
        'cancellation_reason': text('Con cancel, y ahí es obligatorio: por qué se cancela.'),
    }, agreement_id=_AGREEMENT_ID, action={
        'enum': [
            'mark-ready', 'reopen', 'complete', 'cancel', 'archive', 'restore', 'create-second-cycle', 'apply-current-policy',
        ],
        'description': (
            'mark-ready deja un borrador listo para firmar y reopen lo vuelve a borrador; complete cierra uno activo; cancel cancela '
            'uno que no terminó; archive guarda uno completado o cancelado y restore lo trae de vuelta; create-second-cycle abre el '
            'segundo ciclo de uno de 5 años completado; apply-current-policy le pone a un borrador la política vigente.'
        ),
    }),
    'upload_partnership_signed_pdf': writes(required=('asset_id',), agreement_id={
        'description': 'Id de un acuerdo listo para firmar, de list_partnership_agreements. Con el PDF firmado queda activo.',
    }, action={'enum': ['upload-signed'], 'description': 'Siempre upload-signed.'}),
}
