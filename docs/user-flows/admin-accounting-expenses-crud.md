### FLOW: `admin-accounting-expenses-crud`

- **Module:** admin
- **Role:** superuser admin
- **Priority:** P2
- **Routes:** `/panel/accounting/expenses`
- **Description:** Expense records with category (Negocio/Personal) and ledger selector ("Contabilidad": Empresa / Personal Gustavo / Personal Carlos — personal expenses hide the split, use a single "Valor" field and are excluded from company totals) and partner split; same modal CRUD + filters pattern as incomes. Money inputs live-format es-CO thousands (BaseCurrencyInput); an amount pasted over the whole field is read with its cents, in either notation ("1.250.000,00" or "1,250,000.00"). Since Jul 2026 the modal has a "Registrar egreso en bolsillo" toggle (on by default): when on, the new expense creates a linked pocket OUT movement (bidirectional sync via `accounting_service`) and edits/deletes mirror/cascade into it; when off (paper adjustments, personal expenses that never touched the company pocket) no movement is created. A personal-ledger expense with the toggle on is stored as a company draw (ledger company, full split to the owner — the modal shows a warning hint), since money out of the pocket must count against company utility. On edit the toggle prefills from the linkage and can link/unlink deliberately; a partial update without the flag preserves the current state, so historical expenses never gain a movement silently. Since Aug 2026 the period field (shared PeriodDateField) captures the exact date by default ("Fecha", prefilled with today) with a toggle down to month-only ("Mes"); edits always open in full-date mode showing the stored day (01 for month-only records; the toggle still downgrades to month) and the backend renders full dates as "17 Julio 2026". Row actions live behind the leading three-dots button (first column, no visible header): its menu offers **Detalle e historial**, **Ver nota** when the record has a note, **Editar** and **Eliminar** (with confirmation).
- **Coverage:** ✅ Covered — display, success and error (backend 400 keeps the modal open with the Spanish toast).
- **E2E Spec:** `e2e/admin/admin-accounting-expenses-hostings.spec.js`

#### IVA opcional

Los gastos nuevos empiezan con IVA del 19%, tanto en contabilidad de empresa como personal. Se puede elegir «Sin IVA» (0%) o dejar la tasa sin registrar. Al editar se conserva la tasa del registro, incluido cero o null. La captura acepta total incluido o base antes del impuesto y muestra base/IVA/total. No calcula IVA descontable ni cambia utilidad o reparto.

- **Consulta desde el bolsillo (2026-10-19):** `?expense=<id>` abre el detalle del gasto enlazado mediante su consulta individual, aunque no aparezca en los filtros o la página del listado. El enlace sobrevive a una recarga y conserva la consulta del historial. Carga, errores recuperables y registro inexistente se comunican en el modal.
