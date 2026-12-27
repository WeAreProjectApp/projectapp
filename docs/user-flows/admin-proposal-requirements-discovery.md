### FLOW: `admin-proposal-requirements-discovery`

- **Módulo:** admin
- **Rol:** admin
- **Prioridad:** P1
- **Ruta:** `/panel/proposals/:id/edit` → Propuesta → Levantamiento de requerimientos
- **Recorrido:** abrir «Por categorías»; leer los avisos; editar los datos de prueba generales, de una categoría, de una sub-categoría o de un caso; comprobar la vista del cliente; mostrar u ocultar el levantamiento en Plataforma; pasar a «Clasificar» o a «Documento».
- **Display:** la misma lectura ordenada de Plataforma, con quién la ve, los avisos y los sitios que aún no tienen datos.
- **Success:** los datos se guardan en su nivel sin cambiar el texto, también con el documento bloqueado; antes de mostrarlo se confirma cuántos casos y datos verá el cliente.
- **Error:** si otra persona guardó antes, el borrador se conserva junto a lo que hay ahora; sin proyecto, el interruptor queda apagado y dice por qué.
- **Failure:** un fallo de red conserva el borrador y repite el mismo intento sin duplicar.
- **Límites:** 40 datos por nivel. La contraseña se escribe, nunca vuelve en la lectura y no queda en el historial.
- **Cobertura:** `frontend/e2e/admin/admin-proposal-requirements-discovery.spec.js`.
