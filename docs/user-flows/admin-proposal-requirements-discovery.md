### FLOW: `admin-proposal-requirements-discovery`

- **Módulo:** admin
- **Rol:** admin
- **Prioridad:** P1
- **Ruta:** `/panel/proposals/:id/edit` → Propuesta → Levantamiento de requerimientos
- **Recorrido:** abrir «Por categorías»; crear un caso arriba o dentro de un grupo; editar sus partes; subirlo, bajarlo o retirarlo; editar los datos de prueba generales, de una categoría, de una sub-categoría o de un caso; elegir los datos de otros niveles que usa un caso; leer los avisos; comprobar la vista del cliente; crear una versión nueva de un caso aprobado y leer las anteriores; pasar a «Clasificar» o a «Documento», donde está la copia firmada y se puede reemplazar todo con un documento.
- **Display:** la misma lectura ordenada de Plataforma, con cuántos casos ve el cliente y el enlace a sus entregas, los avisos y un botón donde aún no hay datos. Un caso a medias dice qué partes le faltan. Un caso sin módulo propio enseña el del título que tiene encima. Si la versión anterior y ésta cambiaron el mismo levantamiento, se dice qué casos esperan una decisión. Un caso aprobado dice quién lo aprobó y cuándo, y sólo ofrece una versión nueva. Con firma o anexo, los casos sin aprobar se pueden corregir, los textos que no son casos no, y se llega a lo firmado.
- **Success:** un caso nuevo nace en su grupo y se abre; al editar sólo viaja lo que cambió; retirar uno dice antes cuántos datos se van con él. Los datos se guardan en su nivel, también con el documento bloqueado, y un caso enseña los que usa sin copiarlos; elegirlos sólo se ofrece si hay datos en otro nivel. Un cambio en lo que el cliente ya ve dice antes a qué entrega llega y se confirma. La versión nueva lleva su nota interna, que el cliente no ve, y vuelve a revisión. Un documento dice qué entra, qué vuelve, qué cambia y qué se retira antes de reemplazar.
- **Error:** si otra persona guardó antes el mismo caso o los datos, el borrador se conserva y se dice qué cambió; cancelar con cambios sin guardar lo pregunta junto al botón; quitar un dato que otros casos usan pide confirmación con sus códigos; una versión nueva sin su nota lleva hasta ella; un documento que toca lo aprobado no se puede guardar y nombra el caso.
- **Failure:** un fallo de red conserva el borrador y repite el mismo intento sin duplicar.
- **Límites:** 40 datos por nivel. La contraseña se escribe, nunca vuelve en la lectura y no queda en el historial.
- **Cobertura:** `frontend/e2e/admin/admin-proposal-requirements-discovery.spec.js` y, contra la API real, `frontend/e2e/delivery/requirement-cases.spec.js`.
