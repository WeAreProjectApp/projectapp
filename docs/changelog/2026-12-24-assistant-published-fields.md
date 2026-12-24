# El asistente ve qué campos acepta cada herramienta de correo y de módulos

24 herramientas que pasaban los datos tal cual al Panel ahora publican su lista
de campos, cada uno con su descripción: las 12 de correo de `communications`,
11 del catálogo de módulos adicionales (`additional-modules` y `offerings`) y
el tablero de `operations`.

- Un campo que no existe se rechaza con su nombre y no se guarda ni se envía
  nada. Antes, un correo pedido con un documento bajo otro nombre salía sin él.
- `data` y `query` se siguen aceptando, con esos mismos campos adentro.
- `action` publica sus valores: `retire` y `restore` en categorías y módulos,
  `revoke` y `restore` en los enlaces compartidos.
- `list_email_history` publica sus filtros. Sin `scope=all` trae sólo los
  correos escritos en el centro de correos, como hasta ahora.
- `is_active` no se publica al crear una categoría: nace activa, y se retira con
  `set_additional_module_category_status`.

Lo que cada herramienta hace con los datos no cambia.
