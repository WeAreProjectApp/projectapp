### FLOW: `platform-guided-tour-delivery`

- **Módulo:** platform
- **Prioridad:** P1
- **Rol:** platform-client
- **E2E:** `frontend/e2e/platform/platform-guided-tour.spec.js` y, con el dedo y en el navegador de un iPhone, `frontend/e2e/delivery/delivery-touch.webkit.spec.js`

Guía de la primera visita a una entrega que sale del levantamiento, paso a paso: el avance, los datos generales, cómo agrupar, los datos del grupo, un caso, con qué probarlo y cómo responder. La página abre antes el siguiente caso, para que haya qué señalar. Va primero que las demás guías y es la única de esa visita. La invitación al video, que taparía el botón del siguiente caso, espera a que el cliente cambie de página.

| Resultado | Interacción y evidencia |
|---|---|
| display | Un paso cuya parte no está en la página se omite: si un nivel no tiene datos, no se habla de ellos. Sin entregas en la página, Ayuda no la ofrece. |
| success | Avanzar hasta el final, comprobar que no vuelve al recargar y repetirla desde Ayuda. Una sesión del equipo en nombre del cliente no la gasta. |
