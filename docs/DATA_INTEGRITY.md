# Integridad de datos

## PA-221 · catálogo 1.2.1

NM1 comparte los valores de sincronización con los servicios de raíces documentales,
comunicaciones y Enlaces seguros. Al renombrar un proyecto, la vista previa enumera
los cuatro cambios de nombre y las reparaciones laterales de relaciones o archivo,
con antes/después. Una raíz segura ausente bloquea la corrección: no se provisiona
sin un impacto revisado. Deshacer también verifica la composición de las raíces.
Los cambios en fechas técnicas de guarda y las nuevas entradas de auditoría son
trazabilidad de la operación, no ediciones de negocio adicionales.

Al aplicar NM1 se comparan en la misma transacción el detalle aprobado y los
cambios de negocio registrados en sus filas bloqueadas. La vista previa incluye
los datos de cliente que se sincronizan con propuestas y diagnósticos, el último
editor de documentos o conversaciones y el identificador de URL cuando falta.
Una diferencia revierte el lote con `impact_mismatch`. La vista previa de
deshacer incluye modelo, ID y campo para poder cotejar cada valor histórico
en el sentido de restauración. Las nuevas operaciones guardan una huella de
los campos observados en cada registro. Si uno cambia después, se bloquea el
lote completo, incluso cuando era una relación ya correcta en la aplicación.

El dueño actual es el **Gestor de integridad de datos** (`data-integrity`);
Proyectos conserva sólo su compatibilidad temporal. La skill descubre las herramientas
del runtime y no presupone qué conectores tiene configurados Codex.

La matriz y las condiciones de retiro están en [el expediente PA-221](audits/PA-221/README.md).
Esta documentación no acredita aplicación a datos reales ni una nueva aprobación de QA.

Motor que encuentra datos huérfanos, duplicados e inconsistentes en clientes,
proyectos, documentos, comunicaciones, contabilidad y propuestas, y los corrige con
vista previa, registro y deshacer. Lo usa la skill `data-integrity`
(`.claude/skills/data-integrity/`) a través del conector MCP `data-integrity` (Integridad de datos), y el panel a través de `/api/data-integrity/`.

## Piezas

| Pieza | Dónde |
|---|---|
| Catálogo de reglas y registro de fixers | `backend/content/services/data_integrity/catalog.py` |
| Reglas por dominio | `backend/content/services/data_integrity/rules/*.py` |
| Alcance (qué ids mira una revisión) | `backend/content/services/data_integrity/scope.py` |
| Motor: escaneo, vista previa, aplicar, deshacer | `backend/content/services/data_integrity/engine.py` |
| Contrato de fixer y escritores compartidos | `backend/content/services/data_integrity/fixes/` |
| Fusiones | `backend/content/services/client_merge*.py`, `backend/content/services/document_folder_merge.py` |
| Registro de operaciones | `content.DataIntegrityOperation` (append-only) |
| API del panel | `backend/content/views/data_integrity.py` |
| Herramientas MCP | `backend/content/mcp/data_integrity_tools.py` (conector `data-integrity`; Proyectos conserva compatibilidad temporal) |
| Inventario de relaciones | `backend/content/services/data_integrity/relation_inventory.py` |
| Comando de sólo lectura | `manage.py audit_data_integrity` (`backend/content/management/commands/`) |
| Qué impide borrar un cliente | `backend/accounts/services/client_deletion.py` |

## Cómo funciona

1. **Detectar.** Cada regla (`@rule`) recibe un `Scope` y devuelve `Finding`s. El
   alcance es un conjunto de ids por modelo: `all` mira todo; `client`, `project`,
   `proposal`, `document` y `thread` limitan. Las reglas de duplicados agrupan sobre
   toda la base y conservan los grupos que tocan el alcance. La agrupación se hace en
   Python con un único normalizador, porque la intercalación `_ci` de MySQL y SQLite
   no coinciden con las tildes.
2. **Fingerprint.** Cada hallazgo se identifica con un hash de regla, versión, sujetos
   y evidencia (nunca etiquetas, fechas ni alcance), así que es el mismo en todos los
   barridos.
3. **Vista previa.** El motor vuelve a detectar, arma el plan de cada fixer sin
   escribir y calcula un `impact_hash` sobre los pasos y los valores actuales de todas
   las filas que se tocarían (incluido `updated_at`). Máximo 20 correcciones y 500
   filas por lote; las fusiones van solas, con su propio tope.
4. **Aplicar.** Idempotente por `request_id`. Bloquea las filas, recalcula la vista
   previa y exige el mismo hash. Cada fixer escribe con los escritores del dominio (los
   mismos servicios y serializers del panel) y el motor guarda antes/después de cada
   campo tocado. Si el hallazgo no desaparece, revierte todo el lote
   (`fix_ineffective`). El historial de entidades se escribe en la misma operación y
   `history_operation_id` lo enlaza.
5. **Deshacer.** Sólo si nada cambió después (`changed_since`), una única vez
   (`already_reverted`) y sin que cambie lo que la corrección dio por hecho
   (`guard_changed`). Ejecuta el `revert` del fixer y luego restaura exactamente cada
   campo que siga distinto; si algo no queda igual, revierte (`undo_not_exact`).

## Invariantes

- Nunca se borran registros para resolver un duplicado: se fusionan y el perdedor
  queda archivado.
- Nunca se escriben filas conservadas de un proyecto eliminado (`retention_context`),
  raíces gestionadas fuera de una fusión, carpetas de sistema ni documentos generados.
- Nunca se reescriben historial, logs ni evidencia.
- Lo que no tiene corrección segura es `report_only`; lo que ya tiene una herramienta
  con su propia vista previa es `existing_tool` y el motor no lo aplica.
- Archivar un cliente no es una acción MCP; la única excepción es el último paso de una
  fusión, cuando el duplicado ya no tiene proyectos (no hay cascada).

## Agregar una regla

1. Elegir el módulo de `rules/` del dominio y un id nuevo (`XX9`). Si la regla cambia
   de significado, subir `version` en vez de reutilizar el id.
2. Escribir `detect(scope)` con lecturas sobre `_base_manager`, filtrando por
   `scope.ids_for(...)`. Textos para el operador en español llano.
3. Si se puede corregir, escribir un `Fixer` (`fixes/base.py`): `plan` sin escribir,
   con `closure` (toda fila que el escritor o sus signals pueden cambiar), `fields`
   registrados, bloqueos en vez de excepciones; `apply` con el escritor del dominio;
   `revert` cuando el escritor deja auditoría.
4. Pruebas en `backend/content/tests/services/test_data_integrity_rules_*.py`: datos
   sucios (fabricados con un `QuerySet.update` crudo, como se cuelan en la vida real) y
   limpios (sin falsos positivos, incluidas las excepciones de negocio), un alcance,
   aplicar y deshacer.
5. Si cambia lo que el catálogo promete, subir `CATALOG_VERSION`.
6. Si la regla mira una relación hacia un ancla, citarla en `relation_inventory.py`.

## Catálogo 1.1.0

Suma 14 reglas de sólo reporte a las 37 de la 1.0.0, y CL4 pasa a su versión 2:

| Regla | Qué detecta |
|---|---|
| CL6 | Cliente sin actividad comercial que conserva registros que impiden su borrado o que quedarían sin cliente |
| PJ8 | Alianza, carpeta de comunicaciones, aviso o evidencia de entrega, o contexto de autoría apuntando al proyecto de otro cliente |
| PJ9 | Fila conservada que el índice de su borrado no lista |
| DC9, DC10 | Documento en una carpeta de otro cliente o de otro proyecto (la carpeta organiza y no es dueña: puede ser intencional) |
| DC11 | Documento activo sin carpeta (los borradores de cuenta de cobro se excluyen: se archivan al emitirse o anularse) |
| DC12 | Número público repetido entre cuentas de cobro |
| CM6 | Adjunto con un documento de otro cliente |
| AC9 | Ingreso con más de una cuenta de cobro sin anular |
| AC10 | Cuenta de cobro con otro proyecto o cliente que su ingreso (la que sólo no tiene el proyecto del ingreso es de PJ1) |
| AC11 | Reparto entre socios que viola `PartnerSplitMixin.clean()` |
| AC12 | Ingreso esperado pagado por encima de su total |
| AC13 | Movimiento del bolsillo que no cuadra con su ingreso o gasto |
| PR9 | Precio histórico de una propuesta sin las claves que leen `save()` y, con descuento, el cálculo del descuento |
| PR10 | Levantamiento, o datos de prueba de su catálogo, que cambió con la versión anterior del sistema y la de ahora no tiene |

**CL4 v2 y la guarda de borrado comparten una sola fuente.**
- `client_deletion.deletion_blockers()` recorre las relaciones que recorre el `Collector`
  de Django al borrar el usuario del cliente: las ocultas (`related_name='+'`) incluidas y
  siguiendo las cadenas CASCADE. Cada PROTECT o RESTRICT que encuentra es un bloqueo, y
  se suma `Project.client`.
- Esa misma fuente usan la guarda (`delete_orphan_client`), el filtro de huérfanos del
  panel y del MCP, `is_orphan`, los conteos por estado y CL4.
- Antes la guarda contaba 6 relaciones de más de 30. Un cliente con una carpeta de
  comunicaciones, una alianza o un proyecto conservado parecía borrable y el borrado
  terminaba en un 500. Además, ese 500 dejaba borrados el avatar y la portada, porque el
  perfil se borraba antes que el usuario.
- **Hoy:**
  - la guarda responde 400 `client_has_protected_references` con las relaciones y sus
    conteos;
  - el borrado es un solo `user.delete()`;
  - si aun así Django rechaza el borrado, la vista y el MCP responden 400 o `ToolError`.

## Inventario de relaciones

`relation_inventory.py` decide, para cada FK, O2O o M2M hacia un ancla (proyecto, cliente,
propuesta, documento, carpeta, hilo, ingreso u hosting), una de tres cosas:
- qué reglas lo miran (`covered`);
- por qué ninguna lo hace (`exempt`: autoría, evidencia inmutable, logs, hijos en
  cascada);
- qué falta (`gap`).

La autoría hacia el cliente se toma de `client_merge_policy.AUTHORSHIP_RELATIONS`. La
prueba `test_data_integrity_relation_inventory.py` falla en tres casos:
- ante una relación sin decisión, así que lo desconocido nunca pasa;
- ante una decisión de una relación que ya no existe;
- ante una regla citada que el catálogo no tiene.

Al agregar un modelo con FK a un ancla hay que decidirla ahí.

## Detección en producción sin MCP

`manage.py audit_data_integrity` corre el mismo catálogo:
- sin `--apply`, sin locks y sin filas de auditoría;
- imprime ids de regla, conteos y `modelo:id`, nunca etiquetas, mensajes ni evidencia;
- `--format json --output <archivo nuevo>` escribe un reporte 0600 y rechaza rutas del
  repositorio, `STATIC_ROOT`, `MEDIA_ROOT` y la media privada;
- `--coverage` agrega el resumen del inventario de relaciones.

Lo corre el operador en el VPS después del deploy; una sesión nunca.

## Fusiones

- **Clientes (CL1-CL3).** Cada relación hacia `auth.User` y `accounts.UserProfile`
  tiene una política en `client_merge_policy.py` (re-vincular, manejar colisión,
  especial, nunca reescribir o bloquear). Una prueba anti-deriva falla si aparece una
  relación nueva sin política: al agregar un modelo con FK a un cliente hay que
  clasificarla ahí.
- **Carpetas documentales (DC4).** Mueve documentos y subcarpetas de la duplicada a la
  que se conserva (fusionando subcarpetas homónimas) y archiva la vacía.
- **Carpetas de comunicaciones.** Sólo se renombran: el modelo no tiene archivo, así
  que una fusión terminaría en un borrado.


## Catálogo 1.2.0 y módulo propio — 2026-11-05

El conector canónico es **Integridad de datos**, slug `data-integrity`, versión
1.0.1. Publica las siete herramientas existentes más `start_integrity_scan`,
`get_integrity_scan` y `review_integrity_finding`, con confirmación local para
aplicar, deshacer, aceptar o reabrir. Proyectos pasa a 5.0.0 y retira esas siete
herramientas de sus nuevas credenciales. Los accesos existentes conservan su
catálogo `legacy` o `pre_split`; no se amplían permisos ni se copian tokens.

La revisión 1.0.1 declara también el filtro opcional `fingerprint` de
`list_integrity_findings`: consulta un hallazgo persistido por su huella exacta.
El contrato de entrada valida SHA-256 y coincide con la API; no modifica los
requisitos de confirmación ni las correcciones disponibles.

El catálogo conserva 51 reglas: **23 con corrección disponible y 28 de
informe/derivación**. DC9–DC11 permiten elegir `params.folder_id` para mover un
documento compatible sin adoptar el cliente o proyecto de la carpeta. Usan el
serializer documental, bloqueos de movimiento, retención y archivado. Las
carpetas de destino son dependencias de lectura bloqueadas; dos documentos
pueden compartir destino, pero dos correcciones no pueden tocar el mismo
documento en un lote. El registro conserva autoría y cambios reales; modificar
el destino o documento después impide un deshacer que pisaría datos nuevos.
Las 28 reglas restantes declaran su vía y motivo en `resolution` del catálogo.
No se borran duplicados ni se reconstruyen importes, numeración o evidencia.

### API, permisos y revisión

La API canónica vive en `/api/data-integrity/`; las rutas antiguas bajo
`projects/data-integrity/` siguen siendo alias compatibles. Todas requieren
sesión administrativa y devuelven `no-store`. Todos los administradores pueden
consultar y corregir integridad financiera aquí, por decisión de producto;
esto no amplía permisos del resto de Contabilidad. MCP conserva su principal
técnico y la lista de herramientas permitidas por credencial.

- `POST scans/`: `{scope, request_id, domains?, rule_ids?, severity?}` inicia
  trabajo privado sin corregir datos; `GET scans/<id>/` devuelve estado, fechas,
  código de error y cobertura. `GET scans/` lista las últimas 20 revisiones y
  la última completada, aunque sea anterior a esa página.
- `GET findings/` mantiene detección en vivo al omitir `status` y `scan_id`.
  Con esos parámetros consulta observaciones persistidas; admite estados
  `pending`, `accepted`, `resolved`, `all` y `fingerprint` para foco exacto.
- Alcances nuevos: `income`, `expense`, `hosting`, `pocket_movement`, con ID.
  Incluyen sus relaciones contables y documentales; no todos los registros del
  mismo cliente. `coverage` informa reglas evaluadas y omitidas.
- `POST reviews/apply/`: `{fingerprint, action: accept|reopen, reason,
  request_id}`. Las decisiones son append-only; una aceptación se conserva
  para la misma huella y no oculta evidencia diferente. El historial expone
  actor, motivo y fecha. Una revisión parcial no resuelve hallazgos ajenos.

`DataIntegrityScanLease` serializa publicación y permite recuperar workers
interrumpidos sin aceptar resultados tardíos. Sólo una revisión completada
publica resultados y reconcilia ausencias de las reglas evaluadas; las fallidas
conservan el último resultado válido. Aplicar/deshacer reevalúa las observaciones
afectadas en la misma transacción. Los resultados están limitados a 5000 hallazgos
y 8 MiB; el worker comprueba 25 segundos entre reglas. Un límite excedido termina
con `scan_result_limit` o `scan_time_limit`, sin publicar una revisión parcial.

La tarea horaria dispara a las **03:00 America/Bogota**, una vez por fecha.
`DATA_INTEGRITY_DAILY_ENABLED` desactiva el barrido y
`DATA_INTEGRITY_DAILY_HOUR` cambia la hora local. Una tarea de recuperación cada
cinco minutos reclama trabajos en cola y vence leases detenidos de 30 minutos. Una ejecución interrumpida crea como máximo una revisión de recuperación con otro ID; el intento original queda fallido y no puede publicar tarde.
El barrido nunca aplica correcciones.

### Panel y puesta en servicio

Sistema → Integridad de datos (`/panel/data-integrity`) permite revisar,
filtrar, aceptar/reabrir, previsualizar lotes, confirmar con motivo y deshacer.
El radar sólo lee observaciones pendientes y enlaza la huella exacta. Conserva su restricción financiera: los hallazgos del dominio contable se muestran allí sólo a superusuarios; todos los administradores pueden consultarlos desde Integridad. No ejecuta
revisiones al cargar el Dashboard. El nuevo módulo figura en el Mapa de vistas,
contrato responsivo y registro de flujos E2E.

El deploy aplica content.0305–0306 y crea el conector inactivo, sin credenciales.
Después se activa, se migran y verifican consumidores y se ejecuta una revisión
real de lectura y el barrido diario. El catálogo pre_split de Proyectos se retira
con el mismo mecanismo 30/14 días de PA-181, independientemente de Comercial.
La entrega de código y CI no acredita ninguna de esas operaciones de producción.
