### FLOW: `admin-proposal-requirements-discovery`

- **Módulo:** admin
- **Rol:** admin
- **Prioridad:** P1
- **Ruta:** `/panel/proposals/:id/edit` → Propuesta → Levantamiento de requerimientos
- **Recorrido:** abrir «Por categorías»; crear un caso arriba o dentro de un grupo; editar sus partes; subirlo, bajarlo o retirarlo; editar los datos de prueba generales, de una categoría, de una sub-categoría o de un caso; elegir los datos de otros niveles que usa un caso; leer los avisos; comprobar la vista del cliente; mostrar u ocultar el levantamiento en Plataforma; pasar a «Clasificar» o a «Documento», donde está la copia firmada.
- **Display:** la misma lectura ordenada de Plataforma, con quién la ve, los avisos y un botón donde aún no hay datos. Un caso a medias dice qué partes le faltan. Un caso sin módulo propio enseña el del título que tiene encima. Si la versión anterior y ésta cambiaron el mismo levantamiento, se dice qué casos esperan una decisión. Con firma o anexo no aparece cómo cambiar un caso, se dice por qué y se llega a lo firmado.
- **Success:** un caso nuevo nace en su grupo y se abre; al editar sólo viaja lo que cambió; retirar uno dice antes cuántos datos se van con él. Los datos se guardan en su nivel, también con el documento bloqueado, y un caso enseña los que usa sin copiarlos; elegirlos sólo se ofrece si hay datos en otro nivel. Antes de mostrarlo se confirma cuántos casos y datos verá el cliente.
- **Error:** si otra persona guardó antes el mismo caso o los datos, el borrador se conserva y se dice qué cambió; cancelar con cambios sin guardar lo pregunta junto al botón; quitar un dato que otros casos usan pide confirmación con sus códigos; sin proyecto, el interruptor queda apagado y dice por qué.
- **Failure:** un fallo de red conserva el borrador y repite el mismo intento sin duplicar.
- **Límites:** 40 datos por nivel. La contraseña se escribe, nunca vuelve en la lectura y no queda en el historial.
- **Cobertura:** `frontend/e2e/admin/admin-proposal-requirements-discovery.spec.js` y, contra la API real, `frontend/e2e/delivery/requirement-cases.spec.js`.
