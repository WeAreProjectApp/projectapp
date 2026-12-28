# Integridad de tickets al cambiar el cliente

Interfaz publicada por P1:

```python
from accounts.services.issue_client_transfer import assert_issue_client_transfer_safe

assert_issue_client_transfer_safe(project, new_client)
```

`project` es una instancia de Project y `new_client` es el User de destino,
no su UserProfile; también admite None. El helper devuelve None cuando permite
la operación. Relee `Project.client_id` persistido: una instancia modificada
por ModelForm no puede hacer pasar una transferencia por un cambio al mismo dueño.

Cualquier BugReport o ChangeRequest del proyecto bloquea el cambio, incluyendo
bugs generales sin guía, reportes de staff, solicitudes legadas y archivos.
El mismo dueño y los proyectos sin tickets se permiten. La autoría del reporte
y el email no determinan el dueño. No modifica ni borra registros históricos.

El rechazo es `accounts.services.delivery_access.DeliveryConflict`, HTTP 409,
con `detail['code'] == 'issue_client_transfer_history'` y mensaje en español.
P2 puede convertirlo en error del formulario y repetir el guard bajo lock antes
del save; el formulario ProjectAdmin y su recheck pertenecen a P2.

Django Admin guarda el dueño nuevo y no resuelve, como el panel, qué pasa con lo del
cliente actual. Por eso suma un freno propio (`validate_project_admin_client_transfer`):
el cliente de un proyecto con fases, recursos sin archivar, mensajes o ingresos se cambia
en el panel. La conversación vacía con la que nace cada proyecto no cuenta.

## Evaluación compartida y vista previa (2026-10-09)

`accounts/services/project_client_transfer.py` concentra la evaluación en
`client_transfer_blockers(project, new_client, *, lock=False)`. Relee el dueño
persistido y enumera, en orden, historia financiera, entregas y tickets. Los
guards de `billing_reassignment.py`, `delivery_client_transfer.py` e
`issue_client_transfer.py` lo llaman con `lock=True`; conservan sus firmas,
excepciones, estados HTTP y mensajes, y añaden `blockers` y `blocker_counts` al
detalle del rechazo. El guard de tickets sigue usando `DeliveryConflict` y 409.

Cada blocker identifica `code`, `message`, `resource_type`, `resource_id` y
`resolution`: `create_new_project`, o `hide_from_client` cuando alcanza con que el
equipo deje de mostrar algo. Los conteos son exactos; las listas de
entregas y tickets se limitan a 100 filas por tipo de recurso. La huella incluye
también los IDs que no caben en esas listas.

La historia financiera incluye cualquier `HostingSubscription`, `ProjectHosting`
o `HostingRecord`, sin filtrar por estado, y cuentas fuera de borrador o con
`CollectionAccountContext`. Cancelar una suscripción o anular sus cobros no
elimina este bloqueo. Las entregas incluyen publicaciones, fuentes congeladas,
firmas, mensajes públicos y los archivos confirmados al aprobar una propuesta;
los tickets incluyen todos los bugs y solicitudes, también archivados.

También frena lo que el cliente actual ya ve sin haber firmado: un contrato con
`client_visible` (`shown_contract`) y un documento asociado al nivel del proyecto
(`shown_document`). El equipo lo resuelve ocultando el contrato o quitando el
documento. Un borrador que el cliente no ve no congela el proyecto.

Reunir dos fichas de un mismo cliente, o deshacerlo, no se frena por los archivos
confirmados ni por lo ya mostrado: la propuesta y los documentos se mueven junto
con el proyecto.

## Qué ve cada cliente después del cambio (2026-12-23)

La propuesta y los documentos siguen a su cliente, no al proyecto. Cada lectura
compara al cliente en el momento de mostrar y de entregar:

| Qué | Regla | Dónde |
| --- | --- | --- |
| Entrega con propuesta, y la de cada módulo de su detalle técnico | Sólo la ve el cliente de la propuesta, como si estuviera archivada para los demás: lista, detalle, modelo de datos, adjuntos y descargas. | `accounts/services/archive.py` |
| Los demás recursos: lo que subieron el equipo o el cliente, y los módulos | Cuando el proyecto pasa a otro cliente quedan archivados con todos sus archivos, y sólo los abre el equipo. | `_archive_resources` |
| Datos de prueba generales, de categoría y de sub-categoría | Cuando el proyecto pasa a otro cliente quedan aparte, y sólo los ve el equipo. Los de un caso van con su propuesta. | `requirement_test_data.set_apart` |
| Contrato u otrosí sin firmar | Se entrega si el documento o la propuesta de origen es del cliente del proyecto. Si no, tampoco se ofrecen su descarga ni su firma. | `contract_source_is_from_client` |
| Documento asociado a la entrega | Se ve si no tiene cliente o es del mismo. Lo ya publicado se conserva para quien lo recibió. | `DeliveryDocumentIndex.visible` |
| Publicar una etapa | Se rechaza si un documento asociado es de otro cliente. | `capture_publication_documents` |
| Valor del proyecto, título y precios de hosting de una fase | Una fase cuya propuesta es de otro cliente no cuenta: ni en la lista, ni en el detalle, ni en Hosting. | `OWN_CLIENT_PHASE` |
| Levantamiento de una propuesta y los datos de prueba de sus casos | El cliente lee sólo los casos publicados en Entregas, y sólo si la propuesta es suya: se vuelve a mirar en cada lectura. | `accounts/services/delivery_cases.py` |
| Cobro del hosting | Sólo se cobran las fases que el cliente ve, tanto al activar un plan como en la tarea diaria. Si no queda ninguna, el precio lo acuerda el equipo y lo fija al registrar el primer pago. | `list_phases_of_own_client` |

El equipo sigue viendo todo. Una propuesta sin cliente vinculado cuenta como del
proyecto: crear un proyecto desde una propuesta no completa ese campo. Crear un
proyecto con la propuesta de otro cliente se rechaza
(`proposal_of_another_client`), porque el suyo no podría verla.

## La propuesta al cambiar de cliente (2026-12-23)

La ventana pregunta por qué cambia de cliente, sin ninguna respuesta marcada de
antes. La respuesta decide el modo:

| Respuesta en la ventana | Modo | Qué pasa con la propuesta del cliente actual |
| --- | --- | --- |
| El cliente estaba mal puesto | `move` | Pasa al nuevo cliente con el proyecto. Se actualizan su nombre, su teléfono y su correo de contacto; si el nuevo cliente todavía no tiene correo, queda vacío. |
| El proyecto pasa a otro cliente | `detach` | Se queda con el cliente actual, y el nuevo no la ve. Si no tenía cliente vinculado, se le escribe el actual. |

Cuenta toda propuesta unida al proyecto por su entregable, por una fase o por un
módulo de su detalle técnico. La de un tercero no se toca en ningún modo. Cada
cambio queda en la historia de la propuesta. Una propuesta aprobada, con sus archivos
confirmados, no llega hasta acá: frena los 2 modos, su cliente conserva el proyecto y el
motivo dice las 2 salidas. Son fusionar las fichas, si es la misma persona, o crear un
proyecto nuevo y volver a aprobar, si son 2.

## Los recursos al cambiar de cliente (2026-12-23)

Con `move` los recursos siguen en el proyecto. Con `detach` se archiva todo recurso
que no lleva una propuesta, también los módulos del detalle técnico y los que no
tienen archivo. El que lleva la propuesta se queda con ella y no se archiva.

- El archivado va en la misma transacción: si uno falla, no cambia nada.
- La vista previa dice cuántos recursos hay y cuántos archivos de cada tipo. La
  huella incluye cada recurso, versión, adjunto y archivo del cliente: si aparece
  uno más, hay que revisar de nuevo.
- La bitácora del proyecto guarda quién hizo el cambio, cuándo y qué recursos archivó.
  Esa lista sirve para restaurarlos uno por uno con `restore_project_resource`. Un
  recurso sin propuesta que se restaura lo ve el cliente que el proyecto tenga entonces.
- La propuesta es lo único que dice de quién son su recurso y la copia de sus precios de
  hosting que guarda el proyecto. Si se borra una que quedó con el cliente anterior, su
  recurso se archiva y esa copia se quita, en la misma transacción y con su renglón en la
  bitácora (`retire_what_a_proposal_leaves`). Vale para todas las formas de borrarla. Si la
  propuesta es del cliente del proyecto, no se toca nada.

## Los datos de prueba al cambiar de cliente (2026-12-27)

Los datos generales, de categoría y de sub-categoría son del proyecto, no de una propuesta, y
ninguno dice para quién se escribió. Por eso se decide al cambiar de cliente, cuando todavía se
sabe de quién son. Los datos propios de un caso van con su propuesta y no cambian aquí.

| Respuesta en la ventana | Qué pasa con ellos |
| --- | --- |
| El cliente estaba mal puesto (`move`) | Son del nuevo cliente, como la propuesta. Quedan en su nivel. |
| El proyecto pasa a otro cliente (`detach`) | Quedan aparte, sólo para el equipo, en una categoría interna y archivada. Su nombre dice cuál es, de quién era y hasta cuándo: «Cliente anterior 1: Nora Díaz, hasta el 27/12/2026». |

Lo que queda aparte:

- Ningún cliente lo lee ni abre sus contraseñas, y una propuesta no se lo lleva a otro proyecto. El
  servidor no deja hacer visible esa categoría (`previous_client_data`).
- Conserva cada dato con su contraseña y su grupo. El caso que lo señalaba lo sigue señalando, y uno
  del cliente nuevo no puede señalarlo.
- El equipo lo lee completo en el levantamiento, siempre al final, y lo quita desde cualquier propuesta del
  proyecto. Ahí no se ofrece empezar un caso ni agregar datos.
- Un caso que todavía lo usa dice que el cliente no lo ve, y en la ventana de sus datos se le puede quitar.
- Borrarlo pregunta siempre, en el panel y en el asistente, aunque ningún caso lo use: cuántos se borran, cuántos
  llevan contraseña y que no se puede deshacer. Un dato de otro nivel sólo se pregunta si un caso lo usa.
- No cuenta como catálogo: quien empieza puede usar la plantilla de categorías.

Una propuesta que quedó en el proyecto de otro cliente ya no escribe datos generales, de categoría ni
de sub-categoría, porque los leería el del proyecto. El panel y el MCP lo rechazan con
`proposal_of_another_client`, que dice por qué y dónde sí. Los de sus casos se siguen escribiendo, y los que
quedaron aparte también. Un documento o un JSON nunca escriben por encima de un caso.

Si el proyecto vuelve a un cliente que ya tuvo, lo suyo sigue aparte, como los recursos archivados: no
vuelve solo a su nivel, y la ventana lo dice antes de confirmar. Lo del cliente que se va queda en otra
categoría. Nada se pierde ni se mezcla, y lo que haga falta se escribe otra vez en su nivel.

La vista previa dice cuántos hay y cuántos llevan contraseña, sin decir ninguno. La huella incluye
cada dato: si aparece uno más, hay que revisar de nuevo. El historial de las categorías guarda quién
los apartó, cuándo y cuántos.

Un proyecto que cambió de cliente antes de esta regla tiene los suyos sin apartar. La integridad de
datos lo señala en `PR3`, porque guarda la propuesta de otro cliente: el equipo revisa sus datos y
quita los que no sean del cliente de ahora.

## La vista previa

El asistente recibe la misma pregunta en la vista previa (`mode_question`), que tiene
que leer porque el cambio exige su huella. Sin `mode` no se prepara nada.

`content.services.project_service.change_client_preview` y la herramienta
`preview_project_client_change` devuelven:

| Campo | Significado |
| --- | --- |
| `can_apply`, `blockers`, `blocker_counts` | Permiso efectivo y motivos de los mismos guards que ejecuta el cambio. |
| `proposals` | Las propuestas que el cambio mueve o deja con su cliente, según el modo. |
| `resources` | Los recursos que el cambio deja en el proyecto o archiva, según el modo: cuántos son y cuántos archivos hay de cada tipo. |
| `test_data` | Los datos de prueba generales, de categoría y de sub-categoría que el cambio deja en su sitio o aparta, según el modo: cuántos son y cuántos llevan contraseña. |
| `planned.move`, `planned.detach` | Efectos de cada modo: conteos y IDs de registros movidos, desvinculados, archivados, apartados o conservados. |
| `financial_history` | Suscripciones con pagos y sus estados/vencimientos, hosting y cuentas con sus contextos. |
| `impact_hash` | Huella del dueño actual, destino, conjuntos ligados completos, historia financiera, bloqueos y planes de ambos modos. No depende del modo elegido. |

El MCP recibe argumentos planos: preview con `project_id` y `client_profile_id`;
cambio con esos IDs, `mode: move|detach` y `expected_impact_hash`. `move` aplica
la cascada prevista al nuevo cliente; `detach` conserva el cliente de los
registros que desvincula. Ambos modos desprenden las conversaciones históricas
antes de guardar el nuevo dueño, conservando su cliente original. Los detalles
de cada excepción a la cascada están en `planned`.

Un hash obsoleto al preparar la acción devuelve `STALE_VERSION`. Con hash
vigente y bloqueos, el MCP rechaza el intento con `PROJECT_CLIENT_CHANGE_BLOCKED`,
`details.can_apply: false`, `details.blockers` y `details.blocker_counts`, sin
crear una confirmación. Si el bloqueo aparece durante la confirmación o la
ejecución, añade `details.guard_code` con el error del guard original:
`VALIDATION_ERROR` para finanzas, `DELIVERY_CLIENT_HISTORY_FROZEN` para entregas
o `ISSUE_CLIENT_TRANSFER_HISTORY` para tickets. La resolución está en cada
elemento de `details.blockers`; no se ejecuta una cascada parcial.

El endpoint del Panel acepta el hash y lo recalcula bajo lock del proyecto;
conserva la compatibilidad con las listas de IDs anteriores y responde 409
`records_changed` si cambió el impacto. Proyecto terminal, mismo cliente y
cliente inexistente siguen siendo errores 400. El modal muestra los motivos de
un preview bloqueado, orienta a crear un proyecto nuevo, oculta las 2 respuestas
y deshabilita Confirmar sin enviar POST. El camino permitido exige elegir por qué
cambia de cliente y envía `expected_impact_hash` junto con las listas anteriores.

## Integración y evidencia

El puente de P1 en `content.services.project_service.change_client_apply` toma
`Project.select_for_update()`, llama al guard publicado de entregas de P3 y
comprueba después el guard de tickets antes de toda escritura. La dependencia
P3 `cecb5b93d8cfd0b968fec3a71239323c48c7018f` (incluye el provider `30fd7ab9`
y el aislamiento `edfff19c`) está absorbida mediante merge exacto, sin copiar código mutable.
P0 coordina los bloques publicados en este orden:

`lock → financiero P2 → delivery P3 → issues P1 → access-revoke P4 → save`.

El lock debe mantenerse en la misma transacción hasta save. La creación y demás
operaciones de tickets toman el mismo lock de proyecto. Los guards financiero,
delivery y la revocación se integran en sus respectivas reservas.

Verificación focal: siete casos del dominio y diez casos del servicio de proyecto
pasaron también tras componer P3, con settings_test, SQLite y migraciones de test. El rechazo por
el servicio real conserva dueño, reportes, PDF, notas de acceso, comunicación y
auditoría; el cliente anterior mantiene lectura y el destino recibe 403/404.
Los grants futuros de P4 se verifican al integrar ese bloque publicado.

La cobertura del incremento está en
`content/tests/services/test_project_client_transfer_blockers.py`,
`content/tests/views/test_mcp_project_client_change.py` y
`content/tests/views/test_panel_projects_change_client.py`. El modal y su
transporte se cubren en `frontend/test/components/ProjectChangeClientModal.test.js`
y `frontend/e2e/admin/admin-project-change-client.spec.js` (display, success y
error), con APIs simuladas. Guion focal:
[Migración de carpetas por MCP — parte 1](MCP_VALIDATION_RUNBOOK.md#migración-de-carpetas-por-mcp--parte-1-2026-10).

## `rebase_with_history` diferido

Este modo no está disponible. El bloqueo orienta a `create_new_project` porque:

1. La suscripción conserva la tarjeta guardada del cliente anterior; el próximo
   débito cargaría esa tarjeta aunque cambie el propietario del proyecto.
2. El acceso a Platform sigue `project.client`: el cliente anterior perdería la
   consulta de su historia de pagos y el nuevo la recibiría.
3. No existe una marca de proyecto interno que permita acotar ese cambio de
   propiedad sin exponer historia de clientes.

Resolver esas tres condiciones requiere un diseño posterior; elegir `move` o
`detach` no permite saltar los guards actuales.
