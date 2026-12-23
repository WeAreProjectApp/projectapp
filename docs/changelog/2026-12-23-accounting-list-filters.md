# Filtros nuevos en las listas de gastos y de ingresos

`accounting` 3.3.0 y `accounting-ledger` 4.2.0 publican 2 filtros opcionales:

- `nature` en `list_expenses` (`list_expense` en el adaptador): `operational`
  trae los gastos comunes y `deduction`, lo descontado de un ingreso. Acepta los
  2 separados por coma.
- `reminders_muted` en `list_incomes` (`list_income` en el adaptador): `true`
  trae los ingresos con los avisos silenciados y `false`, los demás.

Son los filtros que el Panel ya mostraba, y desde esta versión también valen al
exportar. Las consultas que no los usan devuelven lo mismo que antes.
