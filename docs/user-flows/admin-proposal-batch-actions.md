### FLOW: `admin-proposal-batch-actions`

- **Module:** admin
- **Role:** admin
- **Priority:** P2
- **Routes:** `/panel/proposals/`
- **Description:** Admin selects multiple proposals via checkboxes and performs batch actions (re-send, expire, delete). A sticky action bar appears at the top when at least one proposal is selected. Includes a select-all checkbox in the table header.
- **Steps:**
  1. Admin navigates to `/panel/proposals/`.
  2. Admin clicks checkboxes on individual proposal rows (or the header checkbox to select all visible).
  3. Sticky batch action bar appears showing "{N} seleccionada(s)" with action buttons.
  4. Admin clicks a batch action (🔄 Re-enviar, ⏰ Expirar, or 🗑️ Eliminar).
  5. Confirmation dialog appears.
  6. Admin confirms → API call to `POST /api/proposals/bulk-action/` with `{ ids, action }`.
  7. On success, selection is cleared and proposal list refreshes.
  8. Si una propuesta seleccionada sigue en uso (un proyecto, un contrato o un documento), no se elimina ninguna: el panel nombra hasta 3 y conserva la selección.
  9. Al re-enviar, el panel dice cuántas salieron. Si alguna no salió, nombra hasta 3 con su motivo, y el aviso queda en pantalla hasta cerrarlo. Si el servidor corta en el medio, avisa que algunas pudieron salir, manda a revisar Emails y suelta la selección.
- **Branches:**
  - [Branch A — Cancel] Admin clicks "Cancelar" → selection is cleared, action bar disappears.
  - [Branch B — Selected proposal deleted] (Ago 2026) La selección la posee `useRowSelection` y se reconcilia contra las propuestas cargadas: eliminar desde el menú de una fila seleccionada la descuenta de la barra —y sólo a ella— y la barra se va sola al quedar vacía. Antes era un `Set` en memoria que nadie revalidaba, el mismo defecto que tenía la barra de contabilidad.
  - [Branch C — Protected proposal] (Dic 2026) Si una propuesta del grupo tiene proyecto, contratos conservados o una copia firmada de su levantamiento, no se elimina ninguna. El aviso dice cuáles lo impiden y por qué, y la selección se conserva.
- **Coverage:** ✅ Covered
- **E2E Spec:** `e2e/admin/admin-proposal-batch-actions.spec.js`
