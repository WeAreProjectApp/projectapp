# El asistente ve qué campos acepta cada herramienta de correo, módulos y contenido

48 herramientas que pasaban los datos tal cual al Panel ahora publican su lista
de campos, cada uno con su descripción: las 12 de correo de `communications`,
11 del catálogo de módulos adicionales (`additional-modules` y `offerings`), el
tablero de `operations` y 24 de `content`: artículos, portafolio, tarjetas QR y
Linktree.

- Un campo que no existe se rechaza con su nombre y no se guarda ni se envía
  nada. Antes, un correo pedido con un documento bajo otro nombre salía sin él.
- También adentro de una lista o de un objeto, y dice dónde: `buttons.0.url`.
  Antes, un botón de Linktree con su dirección bajo otro nombre se guardaba sin
  ella y se veía como PENDIENTE.
- `data` y `query` se siguen aceptando, con esos mismos campos adentro.
- `action` publica sus valores: `retire` y `restore` en categorías y módulos,
  `revoke` y `restore` en los enlaces compartidos.
- `list_email_history` publica sus filtros. Sin `scope=all` trae sólo los
  correos escritos en el centro de correos, como hasta ahora.
- `is_active` no se publica al crear una categoría: nace activa, y se retira con
  `set_additional_module_category_status`.
- `cover_image` no se publica al crear o cambiar un trabajo de portafolio: el
  archivo va por `upload_portfolio_cover`.
- Las 4 herramientas que suben una imagen de contenido piden `asset_id` como
  obligatorio.
- Un id de tarjeta QR, de Linktree o de enlace compartido mal escrito se nombra.
  Antes contestaba un error interno.
- Los botones que devuelve `get_linktree` traen además `id`, `kind`,
  `resolved_icon` e `is_pending`, que son de sólo lectura: al reenviarlos en
  `update_linktree` van sin ellos.

Lo que cada herramienta hace con los datos no cambia.
