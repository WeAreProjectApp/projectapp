# El asistente nombra el campo que no existe en vez de contestar que guardó

En los conectores que no eran `documents`, `projects` ni `data-integrity`, una
herramienta que guarda descartaba en silencio un campo que no conocía: con
`price` en un diagnóstico, o con `assignee` en una tarea, contestaba que estaba
hecho y ese dato se perdía. Una consulta hacía lo mismo con un filtro: con
`supplier` en los gastos, devolvía todos, como si los hubiera filtrado.

Desde ahora, en cualquier conector, una herramienta que publica un esquema
cerrado contesta `unknown_field`, con el nombre del campo en `details.errors`, y
no guarda ni devuelve nada. Vale también para los catálogos anteriores.

- Los esquemas publicados, las versiones y las huellas no cambian.
- Lo que una herramienta acepta sin publicarlo (`accepted_arguments_schema`) se
  sigue aceptando.
- Un campo que se llama como una parte de la respuesta (`detail`, `code`,
  `requirements`) también sale con su nombre, en todos los conectores.
- Un dato que falta lo sigue diciendo cada herramienta, con su mensaje.
- Los esquemas abiertos quedan como estaban.

Integridad de datos sugiere con qué herramienta se corrige un hallazgo. Tres de
esas sugerencias no se podían usar tal cual: la del cliente de una carpeta (DC3)
mandaba `query`, que esa herramienta rechaza, y las de propuestas (PR3 y PR5) y
cuentas de cobro (AC8) nombraban el conector anterior. Ahora nombran
`commercial` y `accounting`, y las pruebas de cada regla comprueban que la
herramienta exista en ese conector y acepte esos campos.
