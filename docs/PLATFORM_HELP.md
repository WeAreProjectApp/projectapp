# Ayuda y recorridos de la plataforma

La plataforma ofrece una guía general y una guía del primer proyecto por cada
usuario. Ambas se pueden saltar y repetir desde **Ayuda**, en el menú lateral
y móvil. El recorrido de voz espera a que la persona abra un formulario que
realmente tenga disponible esa función, y el de Entregas, a que haya un caso por
probar. Las tarjetas no graban, envían,
generan contenido ni cambian el alcance del proyecto.

## Disponibilidad y estados

La disponibilidad se administra en **Plataforma → Feature flags**. Las claves
`platform.help_tours` y `platform.help_videos` parten habilitadas y admiten global,
herencia y excepción del cliente; la excepción prevalece. Los modelos anteriores
sólo conservan proyecciones de compatibilidad, sin intervenir en la evaluación.
Un video o una función de IA puede seguir sin estar disponible por preparación
técnica. Contrato: [Feature flags](PLATFORM_FEATURE_FLAGS.md).

`PlatformTourProgress` es único por usuario y recorrido, independiente del
proyecto que se use como contexto. Completar o saltar es terminal para el inicio
automático; repetir manualmente no borra ese acuse. Un cambio de ruta dentro de
la app o la apertura de otra superficie (Appi/video) puede pausar la guía para
retomarla desde Ayuda. No existe un botón Pausar y los destinos resaltados no
permiten navegar, salvo el lanzador de Appi cuando está disponible; la existencia
del watcher de ruta no acredita una pausa voluntaria por mouse. Un acuse que
falla al guardar queda en una cola local separada por usuario hasta sincronizar.

Un fallo de configuración impide el inicio automático. Se revalida al recuperar
foco, cambiar ruta, avanzar y cada 30 segundos durante un recorrido activo.
Al salir vuelven el foco y el menú, que en el celular queda cerrado si la guía se
pidió desde él. Driver.js se importa sólo al iniciar una guía; se respeta la
preferencia de movimiento reducido.

**Siempre hay salida.** Un recorrido sale solo, así que Escape y tocar alrededor de
la tarjeta lo dejan, igual que **Saltar recorrido**. Driver.js anula el primer evento
de un toque y algunas versiones de Safari dejan entonces de enviar el clic: la
plataforma no deja que lo vea. Se comprueba en WebKit, el motor de un iPhone.

**Un doble toque rápido avanza un solo paso.** Mientras la tarjeta cambia de sitio,
«Siguiente» no cuenta otra vez. Y durante medio segundo, tras el toque y tras el cambio,
tampoco cuentan los que la cerrarían: iban para ella. Una conexión lenta no deja a nadie
adentro.

Antes de mostrar un destino del proyecto o formulario se cierra el cajón global;
los pasos de navegación global lo abren sólo en móvil. La guía observa cambios
del contenido y del tamaño de pantalla y actualiza el recorte y la tarjeta tras
las transiciones. Al cruzar escritorio/móvil vuelve a seleccionar el control
visible, conservando el paso; los observadores se liberan al terminar o pausar.
La repetición manual y el cambio de tamaño no eliminan los acuses terminales.

El destino actual se registra al seleccionarlo, antes de la animación: cerrar
una tarjeta inmediatamente conserva ese paso. El inicio automático sólo marca
el contexto después de abrir la guía. Si la navegación monta un destino más
tarde, un cambio en los destinos visibles permite reintentarlo; las solicitudes
concurrentes se agrupan y se descartan al desmontar el anfitrión.

## El recorrido de una entrega

`platform-delivery` explica Entregas la primera vez que el cliente tiene un caso por
probar.

- **Va antes que los demás en esa página,** y es el único de la visita.
- **La página abre el siguiente caso antes de empezar,** para poder señalar sus datos,
  sus pasos y la respuesta. Un paso sin su parte en la página se salta.
- **Ayuda lo repite** sólo donde hay una entrega a la vista.
- **Una sesión prestada no lo gasta:** si el equipo entra como el cliente, ni arranca
  solo ni guarda nada.

## Administración

En **Panel → Plataforma → Ayuda de la plataforma** se gestionan interruptores,
clientes, borradores ES/EN, orden de pasos, publicación e historial. Un borrador
no llega al cliente hasta publicarse como revisión inmutable. Publicar otro
texto del mismo recorrido conserva los vistos; una novedad nueva necesita un
identificador diferente. Desactivar conserva el historial.

Los destinos del editor pertenecen al registro cerrado
`accounts/services/platform_help_targets.py`, compartido con Appi. Sus rutas,
contextos y requisitos de capacidades no son editables. No se admiten scripts,
selectores ni URLs libres. Las tarjetas presentan texto escapado.

## Interfaces

El perfil autenticado identifica al usuario mediante `user_id`, sin un alias
`id`. Ayuda usa ese mismo identificador para cargar el catálogo, detectar cambios
de sesión y separar los acuses pendientes en el navegador. Las fixtures del
módulo conservan ese contrato para no ocultar fallos de integración.

| Interfaz | Acceso y propósito |
|---|---|
| `GET /api/platform/help/` | JWT completo de cliente activo; configuración efectiva, catálogo publicado y progreso propio. `project_id` exige un proyecto propio. |
| `POST /api/platform/help/tours/{id}/progress/` | JWT; estado, revisión, último destino y proyecto cuando corresponda. Reintentos idempotentes. |
| `/api/platform/help/settings/` | Sesión/CSRF de administrador; lectura y PATCH con `expected_version`. |
| `/api/platform/help/clients/` | Sesión de administrador; búsqueda y paginación de controles por cliente. |
| `/api/platform/help/clients/{user_id}/` | Sesión/CSRF de administrador; lectura y PATCH versionado. |
| `/api/platform/help/admin/tours/` | Listar y crear borradores; detalle por ID para consultar o editar. |
| `.../{id}/preview/`, `publish/`, `archive/`, `revisions/` | Vista previa sin alterar vistos, publicación, archivo e historial. |
| `/api/platform/help/admin/progress/` | Consulta paginada por administrador; no marca vistos ajenos. |

El MCP existente **Proyectos** publica estas mismas operaciones: configuración
global y por cliente (`get/update_platform_help_*`, `list_platform_help_clients`),
catálogo (`list_platform_guided_tours`, `get_platform_guided_tour`,
`create_platform_guided_tour`, `update_platform_guided_tour`,
`preview_platform_guided_tour`, `publish_platform_guided_tour`,
`archive_platform_guided_tour` y `list_platform_guided_tour_revisions`) y progreso (`list_platform_tour_progress`).
Panel y MCP comparten validación, control de versión y auditoría. Los cambios de
disponibilidad y publicaciones usan la confirmación sensible del MCP.
La vista previa sólo presenta las tarjetas del borrador guardado; publicar es
un comando versionado independiente. Una prueba MCP verifica que esa lectura
no escriba en ninguna tabla, incluso si una escritura terminara revertida.

## Ayuda dentro de una página

Los recorridos presentan la plataforma. Para quien ya está en una página hay dos
piezas que no tapan la pantalla:

| Pieza | Para qué |
|---|---|
| `components/platform/PlatformGuide.vue` | Unas líneas plegables arriba de la página: qué hacer allí y en qué orden. Se abre la primera vez y recuerda, por usuario y navegador, si la cerró. |
| `components/platform/PlatformHint.vue` | Un icono de ayuda junto a un nombre, con una o dos frases: qué es y para qué sirve. |

- **Dónde están hoy.** En Entregas: la guía «Cómo revisar un caso» e iconos en los datos
  generales y de grupo, «Ver por», «Resultado esperado», «Datos para este caso», «También
  te sirven», «También aplica aquí» y «¿Cómo te fue?». En Bugs: la guía «Cómo reportar un
  problema» y un icono en el formulario. En Solicitudes y en las entregas escritas a mano,
  un icono junto al título. El equipo no los ve.
- **Lo que dicen tiene que ser cierto allí.** Una sección que no existe no deja su icono
  suelto. La guía de Entregas llega abierta a quien saltó el recorrido y plegada a quien
  lo terminó.
- **Con mesura.** Va donde alguien se puede perder, no en cada campo. Los textos están en
  `locales/`, en los dos idiomas, y no en los recorridos que administra el Panel.
- **Sin ratón.** El icono se abre con el dedo o el teclado y se cierra con Escape. Un
  lector de pantalla recibe su explicación sin abrirlo.

## Integración con las otras funciones

`usePlatformHelpSurface` coordina `chat`, `tour` y `video` dentro de la misma app.
Cada productor registra su cierre, solicita su superficie al abrir y la libera
al cerrar. Abrir otra pausa la anterior sin reanudarla automáticamente.
`isTourActive` permite pausar las sugerencias proactivas de Appi.

El layout provee `platformHelp`; el productor de video registra su acción con
`registerVideo(opener, available)`. Ayuda ofrece video sólo si existe un recurso
efectivo, sin autoplay. El tour puede invitar a verlo después de finalizar; en
Entregas, la invitación espera a que el cliente cambie de página.
El módulo de video conserva el manifiesto Vite, recursos, modal y API propios.

Los pasos Appi/voz exigen `capabilities.*.available` y un control visible con
`data-tour="platform-appi-launcher"` o `data-tour="voice-report"`. Ayuda no consume
cuota de IA ni registra reservas en su ledger. Los clientes HTTP de plataforma
mantienen JWT; la administración usa el cliente de sesión/CSRF del panel.

## Verificación

Las pruebas de backend usan exclusivamente `projectapp.settings_test` y SQLite
aislado desde el worktree. Las pruebas del navegador simulan las APIs, sin
modificar datos desplegados. Los flujos y el contrato responsive se registran
en sus fuentes declarativas; el cierre exige PR abierto y CI verde.
Las migraciones se aplican mediante el deploy, nunca desde la sesión de trabajo.

`test_platform_help_authoring.py` valida edición bilingüe, identidad estable,
versiones, publicación inmutable y archivo. `test_platform_help_administration.py`
valida preferencias, filtros por cliente, el interruptor de video y progreso
contextual. Sus 35 casos pasaron en dos lotes de 16 y 19, con resultados JUnit
y cobertura separados. La fixture prepara el catálogo inicial de Ayuda en la
transacción aislada del test, de modo que estos lotes admiten `--nomigrations`;
el CI conserva sus comprobaciones normales de migración y el mínimo de cobertura.

El contrato de datos de demostración conserva la configuración, los recorridos
y sus revisiones como catálogo global. Las preferencias se inicializan al
acceder; el generador no inventa progreso visto ni eventos de auditoría, que
sólo nacen de acciones reales de usuarios y administradores.
