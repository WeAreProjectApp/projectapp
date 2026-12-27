### FLOW: `platform-project-requirements`

- **Module:** platform
- **Roles:** platform-client, platform-admin
- **Priority:** P1
- **Route:** `/platform/projects/:id/requirements`
- **Interaction:** entrar desde el menú del proyecto, que sólo aparece si el equipo muestra alguna fase; leer la guía breve y los iconos de ayuda, leer los datos generales, elegir la categoría, abrir un caso, copiar el correo y la contraseña por separado, buscar, compartir el enlace de un caso y reportar un problema con él.
- **Display:** las sub-categorías llegan abiertas y los casos cerrados, con su código, su título y su fase. Cada caso y cada dato salen una vez; lo demás son referencias que se abren ahí mismo. La guía «Cómo revisar un caso» se pliega y recuerda si la cerraron. El equipo ve lo mismo que el cliente.
- **Success:** se copia sólo el correo; la contraseña se copia tapada, se ve con el ojo y se tapa sola; la búsqueda abre lo que coincide; el enlace de un caso lo abre y lleva el foco a su título; «Reportar un problema» abre el formulario de Bugs con el código y el título del caso y, mientras el proyecto no esté entregado, el entorno de pruebas; al volver atrás, el caso sigue abierto y a la vista. Lo que coincide no se marca aquí: los resultados se registran en Entregas.
- **Error:** una sesión prestada no destapa contraseñas; otro cliente recibe «no existe», igual que un proyecto sin nada que mostrar.
- **Failure:** si el servidor falla se dice y se puede reintentar; si no se puede copiar, el botón lo dice.
- **Coverage:** `frontend/e2e/delivery/project-requirements.spec.js`, con API y JWT reales sobre una base temporal, y los cinco anchos en `frontend/e2e/responsive/clients.spec.js`.
