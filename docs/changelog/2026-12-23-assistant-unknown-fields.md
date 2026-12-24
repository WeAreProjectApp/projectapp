# El asistente nombra el campo que no existe en vez de contestar que guardó

En los conectores que no eran `documents`, `projects` ni `data-integrity`, una
herramienta que guarda descartaba en silencio un campo que no conocía: con
`price` en un diagnóstico, o con `assignee` en una tarea, contestaba que estaba
hecho y ese dato se perdía.

Desde ahora, en cualquier conector, una herramienta que guarda (`write` o
`sensitive`) y publica un esquema cerrado contesta `unknown_field`, con el
nombre del campo en `details.errors`, y no guarda nada. Vale también para los
catálogos anteriores.

- Los esquemas publicados, las versiones y las huellas no cambian.
- Lo que una herramienta acepta sin publicarlo (`accepted_arguments_schema`) se
  sigue aceptando.
- Un campo que se llama como una parte de la respuesta (`detail`, `code`,
  `requirements`) también sale con su nombre, en todos los conectores.
- Un dato que falta lo sigue diciendo cada herramienta, con su mensaje.
- Las consultas y los esquemas abiertos quedan como estaban.
