### FLOW: `admin-accounting-collections`

- **Module:** admin
- **Role:** superuser admin
- **Priority:** P2
- **Routes:** `/panel/accounting/collections`
- **Description:** Cuentas de cobro center (tab renamed from "Cobros", key `collections` intact): status counters (emitidas/pagadas/vencidas/anuladas with money totals from list meta), segmented status filter (Todas/Emitidas/Vencidas/Pagadas/Anuladas), search box + filter panel + saved tabs (`accounting_collections`) with multi filters for **Cliente** and **Proyecto** (each with its "Sin cliente" / "Sin proyecto" bucket), emisión and total ranges. Table with número/origen (badge)/**cliente**/**proyecto**/total/emisión/vence/estado (badge shows "Vencida" via `is_overdue`). Cliente and Proyecto are separate sortable columns since Aug 2026 — the single Cliente column showed `customer_name`, the frozen billing snapshot, which held a brand ("MIMITTOS") where the client is a person. Row actions: ver detalle (opens `admin-accounting-collection-detail`), descargar PDF (`GET .../pdf/` blob), reenviar al cliente (behind ConfirmModal naming the recipient), marcar pagada (expected-linked cuentas route through the Liquidar modal — see `admin-accounting-collection-create`) and anular (behind ConfirmModal; cancelling a hosting-linked account clears `billing_requested_at` so the expiry notices resume, and cancelling frees the linked income for a new cuenta). (Ago 2026) A cuenta issued with a **plazo de pago cero** carries no due date at all, so its "Vence" cell stays empty and it can never wear the "Vencida" badge nor be swept into that tab or counter: `is_overdue` derives from a date that no longer exists, instead of comparing the emisión date against itself and turning the cuenta overdue the day after it was sent. The row menu opens with **Detalle e historial**; «Ver notas internas» opens the shared note dialog with its privacy hint.
 (Ago 2026) La fila ofrece además **eliminar**, que no es anular: anular deja el registro con su estado, porque el documento ya salió; eliminar borra físicamente la que nunca debió existir. El botón sólo aparece cuando el backend lo autoriza en `can_delete`: la cuenta ya está **anulada**, o **nunca llegó al cliente** (borrador, o emitida cuyo correo falló — el envío se consulta en `EmailLogTarget`, que no tiene FK y sobrevive al borrado). Una **pagada** no se puede ni anular ni eliminar. La confirmación es la única de la tabla con `requireTypeText`: muestra consecutivo, cliente y monto y exige teclear `ELIMINAR`, porque la acción es irreversible. El consecutivo **no se reutiliza** (la serie queda con un hueco explicable en vez de dos documentos con el mismo número), el ingreso vinculado vuelve a quedar facturable — la marca es derivada, así que se libera sola —, un hosting recupera sus avisos de vencimiento, y el borrado deja una fila `deleted` en el historial contable (`admin-accounting-history`) que nombra el consecutivo eliminado. (F7, 17-ago-2026) The **Proyecto column answers with the LIVE relation** — the same FK the project filter already matches on — and the frozen `customer_project_name` snapshot only fills FK-null legacy rows ("(histórico)" options intact), so the cell and the filter can never disagree: two cuentas of one client can honestly differ (one linked, one blank — the PA-DEIVISRI-001 evidence case) and a reload tells the same truth, while the PDF keeps printing the frozen snapshot untouched.
- **Coverage:** ✅ Covered (counters + meta, Vencidas filter/badge, mark-paid + cancel with confirm, resend behind its confirm + resend-failure toast, eliminar una anulada con la palabra tecleada + contadores al día, la ausencia del botón en una cuenta ya enviada y en una pagada, y el borrado rechazado — la carrera que el botón oculto no puede evitar: la cuenta sale al cliente desde otro lado y el DELETE responde 400 diciendo que se anule; PDF download not asserted)
- **E2E Spec:** `e2e/admin/admin-accounting-collections.spec.js`

## Liquidación compartida (2026-10-19)

Marcar pagada una cuenta vinculada a un ingreso esperado abre el mismo modal
que Ingresos, con Participaciones, Diferencia e IVA heredado. Consulta la vista
previa y registra por el contrato compartido, también para un solo ingreso.
La confirmación al cliente se revisa dentro del diálogo y se envía después
del registro; el período opcional de hosting se conserva.

## Cuenta con una parte en otra fecha (2026-12-25)

Una cuenta sigue Emitida hasta que entra todo lo que cobra. Si al liquidar se
pasa una parte a otra fecha, la cuenta espera ese pago, aunque se registre sobre
el ingreso nuevo o esa parte vuelva a dividirse. Deshacer o corregir el pago que
la completó la devuelve a Emitida. Mientras falte esa parte, «Marcar pagada»
se niega y explica el motivo. Si esa parte tiene su propia cuenta, la cobra esa
cuenta y la primera no la espera: se cierra al emitirla, si ya no le falta nada,
y vuelve a esperarla si se anula o se elimina. Una cuenta emitida después de
pasar la parte a otra fecha cobra sólo lo que quedó en su ingreso. No figura
Vencida si ya no le falta nada, ni mientras lo único que falte tenga una fecha
acordada que no llegó: entre varias manda la más próxima, y un mes acordado dura
hasta que termina. El pago de esa parte se puede confirmar al cliente con la
cuenta original.

## Documento vinculado pendiente

El filtro Documento vinculado muestra decisiones explícitas y su conteo dentro del conjunto filtrado. La exclamación amarilla tiene tooltip «Hace falta el documento vinculado» por foco o toque. La acción «Completar documento vinculado» abre el detalle; no se confunde con históricos sin contexto.
