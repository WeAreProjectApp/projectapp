### FLOW: `platform-guided-tour-delivery`

- **Módulo:** platform
- **Prioridad:** P1
- **Rol:** platform-client
- **E2E:** `frontend/e2e/platform/platform-guided-tour.spec.js`

Guía de la primera visita a una entrega que sale del levantamiento, paso a paso: el avance, los datos generales, cómo agrupar, los datos del grupo, un caso, con qué probarlo y cómo responder. La página abre antes el siguiente caso, para que haya qué señalar. Va primero que las demás guías y es la única de esa visita.

| Resultado | Interacción y evidencia |
|---|---|
| display | Un paso cuya parte no está en la página se omite: si un nivel no tiene datos, no se habla de ellos. Sin entregas en la página, Ayuda no la ofrece. |
| success | Avanzar hasta el final, comprobar que no vuelve al recargar y repetirla desde Ayuda. Una sesión del equipo en nombre del cliente no la gasta. |
