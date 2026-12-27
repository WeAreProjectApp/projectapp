### FLOW: `platform-delivery-from-discovery`

- **Module:** platform
- **Roles:** platform-admin
- **Priority:** P1
- **Route:** `/platform/projects/:id/delivery`
- **Interaction:** «Preparar entrega» deja en un borrador los casos de una fase que nadie ha entregado; «Publicar para revisión» dice antes cuánto va a recibir el cliente; después, leer cada respuesta en su caso, contestarla, registrar una aprobación recibida por fuera, quitar del borrador lo que no se ha publicado o ir al levantamiento a cambiar el caso.
- **Display:** una línea por entrega con sus casos, lo nuevo sin publicar, lo que cambió después de publicarse y lo que se retiró. En un caso aprobado sólo se ofrece crear una versión nueva.
- **Success:** preparar no le muestra nada al cliente; publicar sí. Con una sola fase y un solo contrato se prepara de una vez; si hay varios, se pregunta.
- **Error:** un caso sin descripción, pasos o resultado esperado detiene la publicación y se nombra con lo que le falta; sin contrato se pide registrarlo primero.
- **Límites:** el texto y los datos se cambian en el levantamiento, nunca en la entrega.
- **Coverage:** `frontend/e2e/delivery/delivery-cases-team.spec.js`, con API y JWT reales sobre una base temporal.
