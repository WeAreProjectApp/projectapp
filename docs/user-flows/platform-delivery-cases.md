### FLOW: `platform-delivery-cases`

- **Module:** platform
- **Roles:** platform-client
- **Priority:** P1
- **Route:** `/platform/projects/:id/delivery`
- **Interaction:** entrar desde «Entregas», o desde la línea del resumen del proyecto que dice cuántos casos esperan, leer el avance y la guía breve, ir al siguiente caso, seguir sus pasos con los datos que trae, responderlo ahí mismo y pasar al siguiente. También buscar, compartir el enlace de un caso y reportar un problema con él.
- **Display:** sólo lo publicado. Abierto queda el grupo del siguiente caso; cada caso dice cómo va y a quién le toca. Un caso se lee siempre igual: título, descripción, quién lo hace, pasos, resultado esperado, sus datos y los que también le sirven, con su nivel. Un nivel sin datos no se muestra. Un caso de dos grupos está completo en uno, y en el otro hay un enlace que lleva a él. Si el equipo cambió el texto o creó una versión nueva, se dice qué cambió y se puede leer, aparte y en gris, lo que se había aprobado. Un caso que vuelve a revisión empieza con lo que el cliente dijo la última vez y lo que le respondió el equipo.
- **Success:** aprobar, dejar observaciones o rechazar guarda sólo ese caso, mueve el avance y lleva el foco al resultado. La contraseña se copia tapada, se ve con el ojo y se tapa sola. Al volver de reportar, el caso sigue abierto con lo que se había escrito. Lo escrito a mano se responde como antes, en «Otras entregas».
- **Error:** sin motivo no se guarda una observación ni un rechazo; si el equipo cambió el caso mientras se leía, llega el texto nuevo, se pide elegir otra vez y las palabras se conservan; si ya lo había respondido en otra pestaña, o el equipo lo retiró, se dice y la página se pone al día; un enlace a un caso sin publicar lleva hasta el aviso; sin nada publicado se dice que habrá un aviso; otro cliente recibe «no existe»; una sesión prestada no destapa contraseñas.
- **Failure:** si el servidor falla se dice y se puede reintentar; si no se puede copiar, el botón lo dice.
- **Coverage:** `frontend/e2e/delivery/delivery-cases.spec.js`, con API y JWT reales sobre una base temporal, `frontend/e2e/delivery/delivery-touch.webkit.spec.js`, con el dedo y en el navegador de un iPhone, y los cinco anchos en `frontend/e2e/responsive/clients.spec.js`.
