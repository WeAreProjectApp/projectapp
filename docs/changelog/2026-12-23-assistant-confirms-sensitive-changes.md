# El asistente muestra el cambio y espera la confirmación · 23 de diciembre de 2026

| Conector | Versión anterior | Versión actual |
| --- | --- | --- |
| `commercial` | 6.13.0 | 7.0.0 |
| `proposals` | 6.8.0 | 7.0.0 |
| `diagnostics` | 2.1.1 | 3.0.0 |
| `clients` | 2.0.0 | 3.0.0 |
| `communications` | 3.2.0 | 4.0.0 |
| `offerings` | 2.1.1 | 3.0.0 |
| `accounting` | 3.3.0 | 4.0.0 |
| `accounting-billing` | 4.1.0 | 5.0.0 |

Estas herramientas se aplicaban en 1 llamada. Ahora, si la llamada cambia algo de la segunda columna, devuelven `confirmation_required` con el antes y el después, y se aplican con `confirm_action`. Si no lo cambia, siguen en 1 llamada.

| Herramienta | Qué hace esperar la confirmación |
| --- | --- |
| `update_client`; `update_proposal_settings` y `update_diagnostic` con `propagate_client_updates` | El correo con el que entra un cliente |
| `create_email_copy_recipient`, `update_email_copy_recipient` | Quién recibe copia oculta, y de qué correos. Ponerla en pausa es directo |
| `update_proposal_contract` | La cuenta bancaria: sus campos, o los renglones que la llevan en un contrato con texto propio |
| `update_proposal_settings` | Total, moneda, descuento, hosting, reparto de los pagos y mercado |
| `update_proposal`, `update_proposal_from_json`, `update_proposal_section` | Lo anterior, y los precios escritos en las secciones |
| `update_diagnostic` | Inversión, moneda y reparto de los pagos |
| `update_hour_package`, `update_hour_package_settings` | El precio que resulta para el paquete, los valores por talla, las tarifas y los factores |
| `update_hosting` | Valor mensual, pago por período, IVA y cada cuánto se paga |

`save_proposal_contract_negotiation` ya pedía confirmar: ahora su vista previa dice también si cambia la cuenta.

La vista previa trae `impact.changes`, 1 fila por cambio con `field`, `target`, `before` y `after`. Escribir el mismo valor de otra forma (`1000` y `1000.00`) no es un cambio. Si el valor guardado cambió entre la vista previa y la confirmación, `confirm_action` contesta `STALE_VERSION` y no aplica nada.

`update_proposal` y `update_proposal_from_json` reemplazan todo lo que traen, y un total que no se manda queda en 0: la vista previa lo muestra.

Guardar Requerimientos con `update_proposal_section` vuelve a escribir los montos de Inversión a partir del total: si alguno cambia, la vista previa también lo muestra. Si sólo cambia el separador de miles, no espera confirmación.

`create_hosting` y `update_hosting` dejan de ofrecer `cycles_count` y `total_paid`. Nunca se guardaban: salen de los ciclos registrados.

`list_hosting` ofrece `valid_to_from` y `valid_to_until`, para listar por vencimiento, y dice que `year`, `date_from` y `date_to` miran el inicio (`valid_from`). `list_notification_recipient` deja de ofrecer `amount_min` y `amount_max`, que no filtraban nada.
