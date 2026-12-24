### FLOW: `admin-accounting-collection-create`

- **Module:** admin
- **Role:** superuser admin
- **Priority:** P1
- **Routes:** `/panel/accounting/collections`, `/panel/accounting/incomes`
- **Description:** Create a cuenta de cobro from the tab button ("Nueva cuenta de cobro" + empty-state CTA) or from an income row action (kind expected/liquid, never lost; rows with an active cuenta show "Ver cuenta de cobro" navigation instead, `?focus=` flashing both ways). The modal unifies with the clients module: `ClientAutocomplete` prefills the editable customer snapshot (razón social, NIT→`NIT`/cédula→`CC`, email, contacto) and supports inline client creation; the income link is MANDATORY via a searchable combobox over expected AND liquid incomes (never lost). The request carries NO `client` param — it asks for the whole eligible ledger once and narrows it on the page, because the endpoint does not paginate and the set is small: that makes every count exact and makes switching a filter cost zero requests, which is what lets the dropdown stay open and the cursor stay in the search box. Two chip groups sit between the label and the input, each option carrying its count: **Alcance** (`Del cliente`, the default once a client is picked and literally only their rows / `Todos`) and **Estado** (`Todos` / `Esperados` / `Líquidos`). Counts are faceted — each group is counted with the other group's filter already applied, so a chip's number is what clicking it shows. The chips narrow the set the concept search then runs over, and both snap back to their defaults whenever the client changes, so no recorte of the previous selection survives; `Del cliente` is disabled until there is one. `Todos` is how the still-unassigned incomes are reached (grouped as "Sin cliente", selectable on purpose since issuing adopts the client onto them — announced under the field before the send, never written early) along with the ones filed under someone else ("De otros clientes", each row naming its owner). Flagged incomes stay listed but blocked, each group declares how many rows it is holding back, an empty combination names itself («Acme Soluciones no tiene ingresos esperados.») and offers "Ver todos (N)" rather than rendering a blank panel that reads as a failed load, the list closes on click-outside or Esc, and picking an income of another client raises an inline warning that blocks the preview (offering to adopt the income's client or drop the income) instead of hitting the backend's 400. The client the income locks in can be released with "Cambiar" from this tab, where the client is a choice rather than the starting point. "Crear ingreso esperado" stacks the income form; the consecutivo is server-suggested per client (`PA-{CODE}-{NNN}`, continuous) and editable (sent only when edited, collision-checked) — the platform `issue` endpoint joins that same per-client series, falling back to the legacy `PA-{year}-{NNNN}` only for documents whose client has no profile. Step 2 previews the REAL email (subject + rendered body) and the attached PDF — produced by the same backend pipeline as the send inside a rolled-back transaction (no rows, no EmailLog, no consecutivo consumed) — before "Confirmar y enviar" issues, emails (PDF with valor en letras, NIT/C.C. types, formatted COP/dates, signature block) and links the document. Paid↔settlement stays synchronized: marking an expected-linked cuenta paid opens the Liquidar modal prefilled (409 on the direct endpoint while pending), and a fully-settled income auto-marks its issued cuenta paid. (Ago 2026) **Plazo de pago admite 0** — pago inmediato contra presentación — with a hint under the field explaining what the zero does, rendered only while the "Días tras emisión" mode is active since a 0 means nothing beside a fecha fija. In the Cuentas de cobro tab, a zero term issues the cuenta with **no due date**, so neither the PDF nor the client email prints a vencimiento: the whole labelled line goes, and because the PDF's date block is a flow of `field()` calls over a page measured to its content, the neighbours close ranks instead of leaving a gap. Reaching that state took undoing four separate guards that made the zero unexpressible — the input's `min="1"`, a `Number(...) || 8` in the payload builder, `min_value=1` in the panel serializer and a `payment_term_days or PAYMENT_TERM_DAYS` in the create service, the last two of which silently rebilled a legitimate 0 as the 8-day default. Negatives stay rejected (`min="0"` plus `min_value=0`, with typed out-of-range values clamped into 0–120 before the payload), and an emptied field still falls back to 8. (Ago 2026) The step-2 PDF pane probes the served URL before mounting the viewer — spinner while it resolves, the embed once it answers (the PDF endpoints ship `X-Frame-Options: SAMEORIGIN`; the middleware's site-wide DENY default was blanking the frame with the browser's connection-refused page) — and on failure a panel in the app's own words points at Descargar / Abrir PDF, which keep working: the review happens there and "Confirmar y enviar" stays available. Picking a hosting income that records its period pre-fills "Período facturado". (F7, 17-ago-2026) A cuenta raised from a project-linked income lands in the list already showing that project: the draft inherits the income's project — kept in sync by `_sync_project_to_draft_cuentas` when the income's project changes while a draft is open — and the Proyecto column reads the live FK, so no reload is needed for the new row to tell the truth. (Ago 2026) Si el selector marca **Sin correo**, la previsualización enumera de una vez todos los requisitos pendientes. El mismo modal permite guardar explícitamente el correo canónico del cliente por `PATCH` y continuar sin perder ningún campo ya diligenciado.
- **Steps:**
  1. Superuser clicks "Nueva cuenta de cobro" (or the income row action, which preselects and locks the income).
  2. Picks the client (snapshot + suggested consecutivo autofill; the selector warns before selection when it has no email); if needed, saves the canonical email inline without leaving or resetting the draft. Then narrows the income list by Alcance/Estado and picks the income from the modal-owned floating listbox, which cannot be clipped by the form panel and owns the only scrollbar while open; adjusts concept/value/terms.
  3. "Previsualizar" renders the real email and PDF; "Volver a editar" keeps state.
  4. "Confirmar y enviar" opens the last notice (número, cliente, proyecto, concepto, valor total, emisión, vencimiento, correo); its "Emitir y enviar" creates+issues+emails, while Esc or "Volver a revisar" closes it without sending. The row appears and the income flags as linked.
  5. Once something was typed, a click outside leaves the form open; "Cancelar" and Esc discard it.
- **Coverage:** ✅ Covered (create-through-preview with payload assertions; selector warning for a client without email; complete visible blocker list; invalid inline email; explicit canonical email save preserving the draft; floating income list outside the clipping panel; alcance/estado chips with their counts + focus retention + explicit empty state + "Ver todos" widening + click-outside close; Liquidar routing on mark-paid; generate icon opens locked modal; linked row navigates focused)
- **E2E Spec:** `e2e/admin/admin-accounting-collections.spec.js`, `e2e/admin/admin-accounting-incomes.spec.js`


**Contexto de cobros de proyecto (P2):** Toda cuenta nueva de proyecto fija contrato y otrosí opcional del mismo contrato o un hosting explícito. El bloque «Cobro del proyecto» aparece tanto desde el botón de nueva cuenta como desde la acción del ingreso, aunque el ingreso esté bloqueado. Los mensajes indican qué falta: tipo de cobro, contrato, hosting o período de hosting. Volver de previsualización conserva la selección revisada; cambiar de proyecto la limpia. El servidor rechaza relaciones de otro cliente/proyecto.

**Datos del cliente y distribución (2026-10-02):** La proyección canónica
`billing_customer` completa nombre legal, NIT/cédula y tipo, contacto, correo y
dirección. «Editar ficha del cliente» guarda esos datos por PATCH y actualiza
la cuenta manteniendo el consecutivo manual y el resto del borrador; un error
de guardado conserva la edición. La ficha y las cuentas emitidas mantienen su
historial. Consecutivo comparte fila con concepto; el bloque de valor/IVA ocupa
su propia fila y las fechas se agrupan sin reservar una columna vacía.

#### IVA opcional

Hereda IVA del ingreso; si un ingreso sin pagos no tiene tasa registrada, propone 19%. Acepta total incluido o base y muestra base, IVA y total en previsualización, PDF y correo. Antes de pagos, confirmar actualiza ingreso y cuenta juntos; previsualizar no persiste cambios. Con pagos o deducciones conserva tasa y saldo; documentos emitidos se corrigen anulando y reemitiendo.

## Cambiar de ingreso (2026-12-23)

Al elegir otro ingreso en el mismo formulario, el valor pasa a ser siempre el
del ingreso nuevo. El concepto y el período también cambian, salvo que se hayan
escrito a mano. Un valor escrito antes de elegir el primer ingreso se conserva,
excepto si ese ingreso ya tiene pagos: ahí vale su valor facturable.

## Cobro y liquidación (2026-10-06)

Contratos existentes (2026-10-06): desde Cobro del proyecto se registra explícitamente un documento del proyecto o contrato de una propuesta vinculada y se selecciona sin duplicar el original. Un rechazo conserva el formulario; cambiar de proyecto descarta respuestas de la consulta anterior.

## Ayuda del plazo de pago (2026-10-09)

En la pestaña Cuentas de cobro, la ayuda «0 días = pago inmediato» se lee bajo la fila Ciudad / Plazo de pago mientras el plazo está en días. Antes estaba dentro del campo, en una fila alineada, y nunca se mostraba.

## Último aviso antes de enviar (2026-10-09)

«Confirmar y enviar» ya no emite en el mismo clic: abre un último aviso que
lista número, cliente, proyecto, concepto, valor total, fecha de emisión,
fecha de vencimiento (la pestaña Cuentas de cobro conserva el plazo histórico de cero días) y el
correo al que sale. Esos datos vienen del mismo preview revertido, que ahora
devuelve también `issue_date`, `customer_name`, `project_name` y
`billing_concept`. Sólo «Emitir y enviar» emite y envía; Esc o «Volver a
revisar» cierran el aviso y conservan el paso 2. Mientras envía, «Volver a
editar» y un segundo envío quedan bloqueados, y Esc no cierra el asistente.

## Liquidación y cuenta pendiente (2026-10-10)

Un esperado completamente pagado que aún no tiene cuenta permanece elegible: el selector y el formulario usan el total íntegro del ingreso, no saldo cero. Al emitir esa cuenta, queda pagada sin crear otro movimiento ni pedir otro pago; el envío al cliente sigue siendo explícito.

## Liquidación compartida (2026-10-19)

Marcar pagada una cuenta vinculada a un ingreso esperado abre el mismo modal
que Ingresos, con Participaciones, Diferencia e IVA heredado. Consulta la vista
previa y registra por el contrato compartido, también para un solo ingreso.
La confirmación al cliente se revisa dentro del diálogo y se envía después
del registro; el período opcional de hosting se conserva.

## Buscador para vincular contrato existente (2026-10-29)

Desde el formulario de cuenta, «Vincular contrato existente» abre un buscador
personalizado. Lista primero contratos y otrosíes y debajo otros documentos
elegibles del proyecto; muestra todas las versiones con fecha y carpeta o
propuesta. Busca una coincidencia en cualquier parte del nombre sin distinguir
mayúsculas, tildes ni guiones bajos y resalta el fragmento original.

- **success:** buscar, elegir con Enter o clic y vincular selecciona el contrato
  devuelto, conservando el documento original; escenarios en las cinco anchuras.
- **display:** al abrir desde Ingresos se distinguen grupos y versiones por
  ubicación; una consulta sin coincidencias muestra la explicación.
- **error:** texto libre sin opción elegida mantiene bloqueado Vincular; cambiar
  de proyecto limpia búsqueda y selección (integración unitaria).
- **failure:** el rechazo del enlace conserva la fuente para corregir o reintentar.

Specs: `admin-accounting-incomes.spec.js` (búsqueda, vínculo y rechazo), más
`ContractSourcePicker.spec.js` y `CollectionAccountProjectContext.spec.js` para
teclado, limpieza y cambio de proyecto. Los campos Contrato y Otrosí del contexto
no cambian. La búsqueda MCP usa las mismas fuentes y comprobaciones de enlace.

## Documento vinculado pendiente

La preparación permite activar «Dejar documento pendiente»: conserva sólo el tipo o deja también el tipo pendiente, sin IDs de vínculo. La elección persiste al volver de preview y no bloquea emitir/enviar por este vínculo; la validación conserva los demás requisitos.

## Cuenta preparada desde Ingresos

El botón Previsualizar explica en español qué datos faltan y permite llevar el foco a cada corrección. El formulario conserva lo escrito y pide confirmar el servicio de hosting cuando corresponde. Sin IVA alterna el cálculo y Mostrar IVA controla el desglose del documento, el correo y el PDF. Con vencimiento habilitado, cero días vence al emitir en Bogotá. Sin fecha de vencimiento omite la fecha en el documento y en la confirmación y conserva el plazo al volver a editar.

Para una cuenta de hosting, el formulario toma las fechas y el saldo del período revisado en el proyecto. Tanto la previsualización como la emisión comprueban su versión.
