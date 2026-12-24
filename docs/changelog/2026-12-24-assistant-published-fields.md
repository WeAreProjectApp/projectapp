# El asistente ve qué campos acepta cada herramienta

Las 175 herramientas que pasaban los datos tal cual al Panel ahora publican su
lista de campos, cada uno con su descripción. No queda ninguna así, y una nueva
tiene que publicarlos:

| Conector | Herramientas |
|---|---|
| `communications` | 12 de correo |
| `additional-modules` y `offerings` | 11 del catálogo de módulos adicionales |
| `operations` | el tablero |
| `content` | 24 de artículos, portafolio, tarjetas QR y Linktree |
| `accounting` y `accounting-cards` | 12 de tarjetas, extractos y alias de comercio |
| `accounting` y `accounting-billing` | 16 de hosting, cuentas de cobro, correos y ajustes |
| `accounting` y `accounting-ledger` | 15 de ingresos, pagos recurrentes, historial y exportaciones |
| `commercial` | 7 de clientes y 20 de diagnósticos |
| `commercial` y `proposals` | 37 de propuestas |
| `programs` y `partnership-program` | 14 del Programa de Alianza |
| `offerings` | 6 de paquetes de requerimientos |

- Un campo que no existe se rechaza con su nombre y no se guarda ni se envía
  nada. Antes, un correo pedido con un documento bajo otro nombre salía sin él.
- También adentro de una lista o de un objeto, y dice dónde: `buttons.0.url`.
  Antes, un botón de Linktree con su dirección bajo otro nombre se guardaba sin
  ella y se veía como PENDIENTE; y una devolución marcada con otro nombre
  entraba en las compras del extracto.
- Si la acción pide una confirmación, el rechazo llega antes de ofrecerla.
- `data` y `query` se siguen aceptando, con esos mismos campos adentro.

## Por conector

- **Módulos adicionales:** `action` publica sus valores: `retire` y `restore` en
  categorías y módulos, `revoke` y `restore` en los enlaces compartidos.
  `is_active` no se publica al crear una categoría: nace activa, y se retira con
  `set_additional_module_category_status`.
- **Correo:** `list_email_history` publica sus filtros. Sin `scope=all` trae sólo
  los correos escritos en el centro de correos, como hasta ahora.
- **Contenido:** `cover_image` no se publica al crear o cambiar un trabajo de
  portafolio: el archivo va por `upload_portfolio_cover`. Los botones que
  devuelve `get_linktree` traen además `id`, `kind`, `resolved_icon` e
  `is_pending`, que son de sólo lectura: al reenviarlos en `update_linktree` van
  sin ellos.
- **Tarjetas:** `notes` no se publica al crear un alias de comercio: el Panel la
  recibe y no la guarda.
- **Ingresos y cobros:** asignar un cliente o un proyecto a varios ingresos u
  hostings pide decir cuál, y `null` para quitarlo. Antes, si el campo faltaba o
  iba con otro nombre, los dejaba a todos sin cliente. La confirmación muestra
  cuál se les va a poner, o que van a quedar sin ninguno.
- **Exportaciones:** `export_accounting_records` publica las secciones que sabe
  escribir, y cada filtro dice en cuáles cuenta. Con otro nombre se rechaza:
  antes salía el archivo completo, con los registros de todos los clientes.
- **Historial:** los filtros de correos y de cambios que admiten varios valores
  los reciben como lista; un texto separado por comas se sigue aceptando.
- **Diagnósticos:** cambiar o restaurar los valores base pide `language`, y la
  confirmación lo muestra. Antes, si faltaba o iba con otro nombre, cambiaban o
  se borraban los de español. Los datos del acuerdo
  de confidencialidad van dentro de `confidentiality_params`, todos los que tenga
  que llevar: el que falta queda en blanco. Sueltos se rechazan.
- **Propuestas:** `toggle_proposal_active` no recibe un estado: pasa al contrario
  del que tiene, y ahora lo dice. Antes, pedirle `is_active=false` a una
  propuesta ya desactivada la volvía a abrir para el cliente. Una vista previa
  del correo dice qué parte de cada fase recibe. `get_proposal_defaults` recibe
  `lang`: con otro nombre devolvía los textos en español. Cambiar o restaurar los
  valores base pide `language`, igual que en los diagnósticos, y una clave que una
  sección no tiene se nombra: guardada, el Panel ya no podía crear una propuesta a
  mano.
- **Programa de Alianza:** publicar una política muestra sus 7 condiciones en la
  confirmación, y sin una de ellas no llega a ofrecerse. Un acuerdo dice qué
  lleva cada cuota de `installment_schedule`; con la primera fecha bajo otro
  nombre, antes las cuotas empezaban el mes siguiente.
- **Paquetes de requerimientos:** un precio con otro nombre se rechaza; antes la
  respuesta decía que estaba bien y no cambiaba. Volver a los iniciales muestra
  en la confirmación de qué país son los que se borran.
- Las herramientas que suben un archivo piden `asset_id` como obligatorio.
- Un id de tarjeta QR, de Linktree o de enlace compartido mal escrito se nombra.
  Antes contestaba un error interno.

Lo que cada herramienta hace con los datos no cambia.

## Versiones

| Conector | Antes | Ahora |
|---|---|---|
| `accounting` | 4.0.0 | 5.0.0 |
| `accounting-billing` | 5.0.0 | 6.0.0 |
| `accounting-cards` | 3.0.0 | 4.0.0 |
| `accounting-ledger` | 4.2.0 | 5.0.0 |
| `additional-modules` | 4.1.2 | 5.0.0 |
| `commercial` | 7.0.0 | 8.0.0 |
| `communications` | 4.0.0 | 5.0.0 |
| `content` | 3.1.1 | 4.0.0 |
| `offerings` | 3.0.0 | 4.0.0 |
| `operations` | 3.2.0 | 4.0.0 |
| `partnership-program` | 4.0.0 | 5.0.0 |
| `programs` | 3.1.1 | 4.0.0 |
| `proposals` | 7.0.0 | 8.0.0 |
