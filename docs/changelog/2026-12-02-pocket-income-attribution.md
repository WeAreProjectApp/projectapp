# Ingresos manuales atribuidos en el Bolsillo

`accounting` 3.2.0 y `accounting-ledger` 4.1.0 publican el campo opcional
`income_attribution` en `create_pocket` y `update_pocket`. Para un ingreso
manual de Empresa, `gustavo` y `carlos` asignan el 100 % al socio elegido.
`company` aplica el reparto habitual y sirve de valor inicial. Las ediciones
parciales que omiten el campo conservan la atribución.

El detalle y listado de bolsillo devuelven la atribución efectiva en
`linked_ledger` y la posibilidad de corregirla en
`can_edit_income_attribution`. El backend aplica las mismas reglas para el
Panel y el MCP. [Guion de verificación](../MCP_VALIDATION_RUNBOOK.md#ingresos-manuales-atribuidos-en-el-bolsillo)
