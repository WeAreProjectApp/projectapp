# El asistente ve qué campos acepta cada herramienta

76 herramientas que pasaban los datos tal cual al Panel ahora publican su lista
de campos, cada uno con su descripción:

| Conector | Herramientas |
|---|---|
| `communications` | 12 de correo |
| `additional-modules` y `offerings` | 11 del catálogo de módulos adicionales |
| `operations` | el tablero |
| `content` | 24 de artículos, portafolio, tarjetas QR y Linktree |
| `accounting` y `accounting-cards` | 12 de tarjetas, extractos y alias de comercio |
| `accounting` y `accounting-billing` | 16 de hosting, cuentas de cobro, correos y ajustes |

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
- **Cobros:** asignar un cliente o un proyecto a varios hostings pide decir cuál,
  y `null` para quitarlo. Antes, si el campo faltaba o iba con otro nombre, los
  dejaba a todos sin cliente. Los filtros del historial de correos que admiten varios
  valores los reciben como lista; un texto separado por comas se sigue aceptando.
- Las herramientas que suben un archivo piden `asset_id` como obligatorio.
- Un id de tarjeta QR, de Linktree o de enlace compartido mal escrito se nombra.
  Antes contestaba un error interno.

Lo que cada herramienta hace con los datos no cambia.
