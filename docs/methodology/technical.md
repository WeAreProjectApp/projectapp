## PA-267 — Identidad de build y procedimiento del fleet

`build:django` fija un SHA completo antes de generar y escribe un manifiesto
junto al frontend validado. En el stage sin Git usa el objetivo exportado por
Integrity. `collectstatic` lleva la misma identidad al artefacto de estáticos;
Django la captura al arrancar para `/api/version/`. `/version.json` lee el
frontend publicado; ambas respuestas evitan caché y Git en tiempo de ejecución.
El guion antiguo está retirado. Registro GitHub y custodia de claves pertenecen
al toolkit. Contrato: [PA-267](../DEPLOYMENT_VERSION_INTERFACE.md).

## Validación PA-221

El exportador `frontend/scripts/export-mcp-surfaces.mjs` deriva superficies y funciones del Mapa de vistas. `mcp_surface_matrix --check` detecta falta de asignación y drift del manifiesto; no demuestra cobertura funcional. CI conserva JSON/CSV con revisión y resultados pendientes. QA completa evidencias por herramienta, permiso, confirmación, vista y función antes del retiro. La migración aditiva 0308 se aplica sólo por deploy. Pruebas automatizadas en CI y validación DEV/Chrome por separado conforme al acuerdo ProjectApp.

> **Contratos de programas — 2026-11-12:** Building with Us y Células comparten
> la edición del Gestor y sus servicios versionados con MCP. El guardado verifica
> la revisión, actualiza PDF e historial de forma atómica y conserva el documento
> vinculado. Los módulos consultan, previsualizan, descargan y enlazan al editor.
> Esta actualización sustituye la restricción histórica de edición exclusiva
> mediante MCP para estos dos contratos; los demás espejos conservan sus bloqueos.
> [Contrato técnico y validación](../PROGRAM_CONTRACT_DOCUMENTS.md).

## PA-249 — prioridades y capacidad de Monitoreo

La ampliación en rama de sesión conserva estados y agrupación de eventos; incorpora consultas estables de 15 minutos, KPIs del conjunto filtrado, fuente de mediciones reales de servidor (1 min, 90 días), capacidad informativa versionada y gestión compartida con MCP Proyectos. Migración monitoring.0006 aditiva, aplicada sólo mediante deploy. Contrato, límites y orden de activación en `docs/monitoring-dashboard.md`. CI y QA del SHA servido se registran en la entrega; esta nota no acredita despliegue ni aprobación manual.

> **PA-264 — preparado en rama de sesión:** control visual de hosting por producción, independiente del ciclo comercial y los flags por cliente. Panel/MCP comparten modo, mensajes independientes, versión y auditoría; receptores externos confirman documento y huella. Integraciones, límites y validación pendiente en `docs/HOSTING_CONTROL.md`. QA manual y servicios continúan pausados.

> **PA-254 — 2026-11-12:** API `/api/requirement-packages/`, órdenes con oferta congelada y huella, verificación Wompi de vínculo/moneda/importe, UUID idempotente y candado de proyecto para compras y consumo. No crea suscripciones de hosting. Mercado/impuesto administrables; parámetros, ejemplos y consentimiento conservan ámbitos separados. Migraciones sólo por deploy y pruebas automatizadas sólo en CI.

## PA-263 — disponibilidad de Plataforma (2026-11-12)

Catálogo compartido con globales y excepciones por cliente; la excepción prevalece. Todas las capacidades existentes y futuras parten habilitadas, incluidas IA y audio. Los globales y excepciones explícitos se conservan. Panel, API y MCP comparten servicio, versión y auditoría; se conservan permisos y condiciones técnicas. Implementación en rama de sesión, migraciones por deploy y automatizadas exclusivamente en CI. La pausa de QA manual y servicios sigue vigente; esta nota no acredita validación ni despliegue. Contrato: [Feature flags](../PLATFORM_FEATURE_FLAGS.md).

> **Contratación estatal — 2026-11-05:** app independiente `procurement`, panel interno, SECOP II, filtros únicos, alertas por destinatario, outbox, seguimiento y MCP propio. Análisis y correo entrante pertenecen al asistente externo, sin IA interna. Operación: [Contratación estatal](../PROCUREMENT.md). Migraciones por deploy; correo y sincronización automática apagados inicialmente. Validación local aprobada por capas; entrega y CI en el [PR #552](https://github.com/WeAreProjectApp/projectapp/pull/552).

> **Integridad de datos — 2026-11-05:** módulo MCP propio y panel administrativo compartiendo motor de 51 reglas (23 corregibles). Revisiones persistentes diarias y a demanda, alcances contables individuales, aceptación auditada y radar. Todos los administradores pueden operar integridad financiera sin ampliar permisos en otros módulos. Migraciones content.0305–0306; despliegue, consumidores y primera revisión real se verifican por separado. Contrato: [Integridad de datos](../DATA_INTEGRITY.md).

## Accesos autorizados — 2026-11-05

Accesos requiere google-auth y GOOGLE_OAUTH_CLIENT_ID propio. Desafíos y cuotas compartidas en DB con bloqueos por usuario/bucket. Los pedidos se cuentan por la IP que agrega nginx. Ver docs/AUTHORIZED_ACCESS.md; migración accounts.0091 mediante deploy.

> **IA de Plataforma y voz — 2026-10-24:** configuración compartida de chatbot y

## Contrato del radar — 2026-10-26

`GET panel/dashboard/attention/<type>/?page=N` devuelve `results`, `total`, `page`, `page_size=5` y `has_next`. `GET .../<id>/` devuelve el detalle con `eligible`: un registro que cambió de estado sigue siendo consultable; un registro ausente devuelve 404. Tipos: `emails_failed`, `recurring_due`, `tasks_overdue`, `documents_overdue`, `proposals_stale`. Los endpoints mantienen sesión/CSRF del Panel y rechazan recurrentes a usuarios sin superusuario. El resumen conserva su contrato y los componentes suman los conteos por tipo. No se añaden migraciones.
> reportes en Plataforma → Configuración de IA, proveedores Haiku/Luna por función
> (Haiku inicial), claves cifradas write-only y plantillas ES/EN versionadas por
> panel y MCP projects. Cupo común de 20 solicitudes por ventana móvil de 300
> minutos con overrides por cliente. Trabajos Huey privados, audio temporal,
> borradores 24 h y revisión humana antes de llenar el formulario. Chatbot/Jev se
> integra en su propia sesión. Migraciones accounts.0083–0085, sin aplicar desde
> este worktree. Contrato y operación: [IA de Plataforma](../platform-ai.md).

> **Formato editorial — implementación y validación, 2026-10-23:** Tiptap 3.32.0 y Fuente Markdown extendido comparten un único contenido e historial. Metadatos aditivos por texto permiten conservar estilos en panel, lectores, MCP, correos y PDF; los registros sin anotaciones mantienen su interpretación anterior. Contrato e inventario en `docs/EDITORIAL_FORMAT.md`; migraciones 0301–0302 sin aplicar desde la sesión. Corpus compartido, persistencia MCP, correo, PDF y formalización tienen pruebas específicas; el cierre de navegador y CI se verifica en el PR. No acredita despliegue.

> **Video explicativo de Building on Demand — 2026-10-22:** Pipeline brag v2: 60 s, 1080p/30 fps, voz es-CO-SalomeNeural, MP4 H.264 y portada WebP. edge-tts 7.3.1 permite producir con el endpoint vigente del proveedor. Células administra el recurso por idioma usando sesión/CSRF; el MCP Programas comparte operaciones. El documento y su PDF conservan su contenido comercial.

> **Paquetes por talla — 2026-10-23:** Precios por talla en COP, descuentos 10/15/25 y factores iniciales EXT1.4/USA1.8; el servicio convierte con AccountingSettings.usd_exchange_rate y redondea al final. Los renderizadores respetan totalPrice congelado para evitar diferencias de un centavo al descontar referencias USD redondeadas. Las migraciones nuevas preservan legacy y versiones contractuales; no se modifica historial emitido. El video predeterminado de Alianza se regeneró con la narración por tallas, 60 s a 1080p/30 fps.

> **Consultoría y asesoría — 2026-10-23:** Consultoría: rutas públicas localizadas /consulting y /panel/consulting con admin-auth. API /api/consulting/public/ y public/pdf/ acepta lang=es|en; admin/ y admin/program/versions/ exigen IsAdminUser. Nuevas tablas y contenido inicial mediante content.0300; la base de despliegue se migra solo en deploy.

> **Captura de IVA con centavos — 2026-10-22:** cambiar únicamente entre base y total incluido conserva el pago y su reparto automático. La captura monetaria se emite al editar importe o tasa; no se reconstruye el total desde una base redondeada.

> **IVA configurable al liquidar — 2026-10-21:** panel y MCP configuran la tasa por ingreso original en la misma operación atómica del pago. El interruptor visible marca Sin IVA (0 %) al apagar; la captura admite base o total incluido. Se conserva el total esperado y los bloqueos por pagos, deducciones o cuentas emitidas. Vista previa sin escrituras, historial y reversión del cambio fiscal. Contrato en `docs/accounting-settlement.md`.

> **Segmentación del menú y MCPs — 2026-10-22:** Comercial conserva clientes,
> propuestas y diagnósticos; Nuestra oferta reúne paquetes de horas y módulos
> adicionales; Programas reúne alianzas y células. Separadores por subconjunto y
> descripciones ampliadas en todos los acordeones MCP. Migración 0298 conserva
> credenciales comerciales mediante `pre_split`, sin reabrir catálogos `legacy`
> retirados. Nuevos conectores inactivos; despliegue y consumidores externos se
> verifican por separado. [Contrato](../MCP_MODULE_UNIFICATION.md).

> **Aprobación y documentos compartidos — 2026-10-20:** cierre interno obligatorio, identidad única en propuesta/gestor, paquetes privados versionados y conflictos de edición sin sobrescritura. Históricos mediante inventario y confirmación explícita. Esquema content.0296–0297; despliegue separado. [Contrato y operación](../PROPOSAL_SHARED_DOCUMENTS.md).

> **2026-10-21:** `service_contract_approved` es un booleano administrativo con default false; migra con content.0298. Se expone por serializers de panel/JSON/MCP y participa en la huella del cierre. El endpoint approval/reconciliation/ comparte servicio con CLI y MCP de Documentos; exige expected_hash antes de escribir.

> **Liquidación unificada — 2026-10-19:** panel y MCP usan una operación común
> para uno o varios ingresos, con deducciones proporcionales, reparto global,
> IVA heredado y corrección/reversa del conjunto. Migraciones aditivas `content.0293` y `0294`, con unión `0295`;
> decisiones, antecedentes y contratos en [liquidación](../accounting-settlement.md).

> **Contrato MCP unificado — 2026-10-19:** `mcp_inventory --check` impide módulos u operaciones duplicados y verifica los reemplazos; CI lo ejecuta junto al reporte de esquemas. `McpCredential.catalog` conserva el contrato anterior y `income_kinds` evita ampliar accesos específicos a esperados. Las nuevas credenciales pueden derivarse de `migrate_from_credential_id` sin copiar tokens. `mcp_retirement` es preview por defecto; `--apply` exige todas las condiciones de retiro. Huey registra observación cada cinco minutos y la evidencia diaria se conserva 90 días.

## Consulta individual del bolsillo (2026-10-19)

`GET /api/accounting/pocket/<id>/` y MCP `get_pocket` añaden `running_balance`, `linked_record_detail` y `allocation_details`; el listado no cambia. Pendientes actuales incluyen pagos y deducciones, sin inferir saldo histórico. `?movement=<id>` y `?expense=<id>` abren capas independientes de filtros. `BaseModal kind="detail-compact"` limita el ancho a 48 rem; en celular conserva pantalla completa. No hay migraciones.

> **Building on Demand — 2026-10-10:** `GET /api/building-on-demand/public/?lang=es|en`
> y su PDF comparten los valores derivados por el servidor; la siembra del
> programa está en `content.0291_building_on_demand_program`. Los GET
> administrativos usan sesión/CSRF e `IsAdminUser`; `stores/building_on_demand.js`
> consulta resumen, historial con `limit=20&offset=`, vista previa ES/EN y
> economía por nivel/plazo. Células acepta `?tab=economics` y `?tab=contract`,
> y muestra contrato no disponible cuando el resumen es `null` y su GET da 404.
> La segunda ola integra el backend contractual; Markdown y versiones propios
> gobiernan su PDF y espejo, sin importar ediciones del Gestor Documental.
> El conector MCP dedicado sigue pendiente; el panel no ofrece escrituras.

> **Confirmación antes de enviar — 2026-10-09:** `POST accounting/incomes/<id>/settle/`
> acepta `send_payment_confirmation` (falso por defecto; MCP y
> `resolve_income_residual` comparten el serializer) y responde
> `payment_confirmation = {requested, status, recipient, error}` con estado
> `not_requested|sent|failed|skipped` (`scheduled` en MCP). La vista es
> `@transaction.non_atomic_requests` y abre su propio `history_operation`: el
> middleware de historial envuelve todo POST en un atomic y el correo saldría
> antes del commit. `GET accounting/incomes/<id>/payment-confirmation/` expone
> el destinatario (`customer_email` de la cuenta emitida que exige
> `require_issued_accounts`). La clave `income_payment_received_client` (familia
> Cuentas de cobro) guarda sus datos en la metadata del log para reintentar el
> mismo correo. El preview de cuentas de cobro devuelve además `issue_date`,
> `customer_name`, `project_name` y `billing_concept` para el último aviso.

> **Building with Us — 2026-10-09:** la página pública usa `GET /api/building-with-us/public/?lang=es|en` y su PDF; el panel usa sesión/CSRF y `stores/building_with_us.js` para consultar resumen, vista previa, contrato, PDF e historiales con `limit=20&offset=`. Programa y contrato son versionados y sólo se editan desde el MCP `building-with-us`; el espejo en ProjectApp › Contratos es de lectura. Los mocks E2E compartidos reproducen los siete endpoints y los estados synchronized, out_of_sync y not_initialized. Catálogos, flujos por archivo y matriz responsiva incluyen ambas páginas.

> **Archivos privados — 2026-10-07:** `accounts.0081_private_platform_resource_files`
> cambia el storage de las cuatro familias y amplía sus nombres a 500 caracteres.
> `content.0285_merge_platform_manager_retention` une las dos hojas 0284;
> ninguna migración publicada se reescribe. Las descargas JWT son streaming,
> sin el límite de materialización del MCP. Inventario y conversión verifican
> digest, propietario y bytes; sólo el deploy aplica esquema y traslado.
> [Procedimiento](../PLATFORM_RESOURCE_MEDIA.md).

> **Avisos de entregas — 2026-10-07:** `accounts.0080_delivery_activity_notices`
> agrega eventos e intentos duraderos, con recibo de operación, copia exacta y
> vínculo al historial de `EmailDeliveryGateway`. El envío se reclama después
> del commit; el despachador recupera pendientes y trata los intentos sin
> resultado como `unknown`, sin reenvío automático. La API JWT y el MCP `projects`
> comparten consulta y reintento con versión y huella del aviso. Las pruebas
> usan `settings_test` y el mailer `locmem`, sin leer el `.env` enlazado ni
> enviar correos reales. [Contrato](../DELIVERY_ACTIVITY_NOTICES.md).

> **Contabilidad — 2026-10-06:** opciones de cobro administrativas incluyen
> `contract_sources` y `delivery_version`; `POST admin/billing-context/projects/:id/contracts/link/`
> recibe fuente, versión y request_id con sesión/CSRF. Los ingresos exponen
> `collection_account_status`, `can_settle` y `settlement_blocked_reason`. Los
> escritores revalidan cuentas emitidas tras los locks y antes de mutar pagos.


## Integridad de datos (2026-10-09)

Reglas con `@rule` en `content/services/data_integrity/rules/`; fixers con
`register_fixer`, cuyo `plan` declara la clausura de filas que el escritor o sus
signals pueden tocar. El motor captura esos campos antes y después
(`snapshots.py`), exige el `impact_hash` de la vista previa bajo locks, es
idempotente por `request_id`, revierte el lote si el hallazgo no desaparece y
deshace con `revert` del fixer más restauración exacta. La agrupación de
duplicados se hace en Python (intercalación `_ci` de MySQL frente a SQLite). Las
pruebas viven en `content/tests/services/test_data_integrity_*.py`,
`test_client_merge_*.py`, `test_document_folder_merge.py` y
`content/tests/views/test_{data_integrity_views,mcp_data_integrity}.py`.

Catálogo 1.1.0 (2026-10-10):
- **Reglas nuevas:** catorce de sólo reporte (CL6, PJ8, PJ9, DC9-DC12, CM6, AC9-AC13 y
  PR9), con pruebas que fabrican cada inconsistencia con un `QuerySet.update` crudo.
- **Qué impide borrar un cliente sale de `accounts/services/client_deletion.py`.**
  - Recorre las relaciones del `Collector` de Django desde `User`
    (`get_fields(include_hidden=True)` y cadenas CASCADE).
  - De ahí salen la guarda de borrado, `_ORPHAN_PREDICATE` (anotación
    `deletion_blocked`), `is_orphan` y CL4 v2.
  - La prueba lo contrasta con `get_candidate_relations_to_delete`.
- **Inventario de relaciones:** `relation_inventory.py`. La prueba sin base de datos falla
  ante una relación hacia un ancla sin decisión.
- **Comando:** `audit_data_integrity`, de sólo lectura, con ids y conteos, sin datos de
  clientes.

## Traslado auditado de datos conservados (2026-10-07)

Lo conservado por una eliminación forzada deja de ser un callejón sin salida.
«Asignar registros sin proyecto» de un proyecto vigente del MISMO cliente lista
ingresos, hostings, documentos e hilos de comunicación conservados, con el
proyecto eliminado de origen y posibles duplicados, sin marcarlos por defecto.
Al confirmar, cada contexto de retención genera una `ProjectRetentionOperation`
con los valores de pertenencia antes y después: los ingresos viajan con sus
hijos líquidos y sus cuentas, los documentos que estaban en carpetas
conservadas pasan a la raíz del destino y los hilos toman el proyecto. El
traslado se deshace exactamente mientras nada haya cambiado después. Los
contenedores conservados vacíos (hilos sin mensajes, carpetas sin contenido) se
eliminan con vista previa e impacto vigente. La reasignación de propuestas
acepta como origen el proyecto eliminado y mueve fase, entregables y documentos
conservando sus ids; si una fase vencida entraría a un hosting activo del
destino, exige una fecha de inicio futura o aceptar el cobro. El candado del
modelo sigue rechazando cualquier otra escritura y su mensaje indica el camino.
Servicios: `retained_adoption`, `retained_containers`, `retention_audit` y
`proposal_project_reassignment`; MCP: `list_project_retention_contexts`,
`preview_/undo_retained_operation(_undo)`, `preview_retained_container_cleanup`
y `delete_empty_retained_containers`. Migración nueva: `content.0284`.

## Eliminación selectiva de proyectos (2026-10-06)

La eliminación forzada empieza con todas las categorías apagadas. La selección
explícita y el contenido vigente forman el token de impacto; la API no acepta
volver al borrado total por ausencia de selección. Las dependencias requieren
una elección manual. La ficha del proyecto se elimina, mientras sus datos no
seleccionados conservan cliente y origen mediante ProjectRetentionContext, sin
un proyecto operativo sustituto. Clientes incorpora consulta y descarga; no
habilita edición ni reasignación. Las evidencias inmutables conservan sus
bloqueos, y los cobros/avisos del proyecto retirado dejan de ejecutarse.

Migraciones nuevas: accounts.0077, content.0281, monitoring.0003 y
secure_links.0005. Se aplican mediante deploy, nunca a datos reales desde el
worktree. Las relaciones mutables permiten desvinculación explícita y usan
PROTECT para impedir cascadas de Project fuera del servicio autorizado.

# Technical Documentation — ProjectApp

> **Formularios contables y cliente — 2026-10-02:** las cuentas nuevas consumen
> `billing_customer`, la misma proyección canónica que usa la emisión: nombre
> legal según NIT/cédula, número y tipo, contacto, correo real y dirección.
> Las respuestas completas y de búsqueda incluyen esta proyección y el código
> de facturación; la ficha puede editarse explícitamente desde el modal, sin
> perder el borrador ni su consecutivo. `accounts.0076` agrega la dirección al
> cliente; el deploy aplica la migración. La actualización de ficha es atómica
> y conserva el historial de documentos ya emitidos. Nuevos formularios con IVA
> empiezan en 19%; al editar se respeta la tasa guardada, incluido cero o null.
> Las cuentas de ingresos con pagos conservan saldo y tasa. «Cobro del proyecto»
> se muestra desde ambas entradas y señala contrato, hosting o período pendiente.

> **Entregas de Platform — 2026-10-01:** `/api/accounts/projects/:id/delivery/`
> expone autoría, importación `schema_version: 1`, publicaciones, revisiones,
> documentos y firmas sobre servicios compartidos con MCP. `expected_version`
> detecta cambios concurrentes y `request_id` conserva reintentos de operaciones.
> PDFs firmados, publicados y de evidencia histórica usan almacenamiento privado
> y descarga autenticada; `0066` agrega `DeliveryReviewDocumentEvidence`.
> Una sesión `impersonated_by` no puede firmar ni aprobar como cliente.
> `accounts.0064_delivery_review_workflow` incluye la purga autorizada del Kanban;
> las migraciones de esta entrega las aplica el deploy, nunca el worktree.
> JSON conserva ancestros publicados idénticos y sólo escribe descendientes
> editables. Seeds y reset protegidos siguen la capacidad explícita de fake data.
> Esquema, límites y continuidad: [PLATFORM_DELIVERY](../PLATFORM_DELIVERY.md).
> **Eliminación de proyectos — 2026-10-01:** `GET /api/projects/<id>/delete-preview/` retorna `project`, `can_delete` y `blockers` (`key`, `label`, `count`). `DELETE /api/projects/<id>/delete/` retorna 204 o 409 `project_delete_blocked` con la vista previa actualizada. Ambas FBV conservan `IsAdminUser` y el cliente de sesión/CSRF del panel. El servicio usa bloqueos de proyecto y dependencias para leer datos vigentes en MySQL, incluye registros archivados y sólo limpia estructura automática sin contenido. Los endpoints legacy de DELETE/archive mantienen 410.

> **Editor de propuestas — 2026-10-01:** navegación responsive en dos niveles
> mediante `BaseResponsiveTabs`, principal subrayado y herramientas en pill.
> Los paneles se montan al primer acceso y permanecen montados para conservar
> borradores y cargas; sus consultas no se disparan al abrir General. Se validan
> destinos después de cargar la propuesta y al cambiar su estado.

> **Contrato técnico — IVA contable, 2026-10-01:** el importe canónico permanece
> como total incluido. Captura antes de IVA/total incluido normalizada con
> Decimal en backend y tasa por ingreso, gasto, hosting y cuenta. Tasa nula
> significa sin registrar; cero significa Sin IVA. Documentos congelan base,
> impuesto y total al emitir; PDF y correo consumen esos mismos valores.
> Utilidad, reparto y tratamiento de retenciones conservan sus reglas actuales
> por decisión explícita del operador. La sincronización cuenta–ingreso sólo
> cambia finanzas antes de pagos/deducciones y dentro de la emisión atómica.

> **Enlaces seguros — 2026-09-29:** `secure_links.0003` agrega `sent_at`,
> `sent_by` y el evento `marked_sent`. API/MCP mantienen `status` y agregan
> `lifecycle_status`; el listado del panel suma `lifecycle_counts` con un único
> agregado SQL para ambos grupos de contadores. `projectapp.E002` comprueba la
> clave Fernet actual en `check --deploy`, sin revelar valores ni reutilizar el
> caché del cifrador. El despliegue aplica la migración; el worktree sólo ejecuta
> tests aislados. La configuración productiva se verifica por separado.

> **MCP Propuestas — 2026-09-28:** `update_proposal` sigue siendo importación
> JSON; `update_proposal_settings` modifica metadata parcial. Los contratos
> usan `variant` y los campos existentes de `contract_params`, sin mezclar
> `combined`, `product` y `service`. Los correos admiten `attachment_asset_ids`
> y el puente codifica estructuras como JSON al construir multipart. La migración
> `0272_proposal_formalization_mcp_owner` agrega ownership por credencial y la
> descripción del conector; no se ejecuta desde el worktree. El transporte MCP
> delega el historial atómico en `use_mcp_context`: sólo la confirmación de
> Formalización ejecuta su claim durable y el envío fuera de ese bloque.


> **Recursos comerciales de video — 2026-09-28:** Alianza y Módulos adicionales incorporan MCPs independientes. Panel y MCP comparten cargas MP4 hasta 250 MiB, validación antes de sustituir y almacenamiento privado. Propuestas administra un genérico por idioma y un personalizado opcional después de la bienvenida en ambas vistas comerciales. Contratos, permisos, operación y activación de infraestructura: [Recursos de video](../COMMERCIAL_VIDEO_RESOURCES.md).

> **Pies de modales — 2026-09-27:** los modales con acciones inferiores usan
> `BaseModal` con slot `footer` y `BaseModalActions`. El cuerpo desplaza; el pie
> permanece fuera del scroll. Altura natural hasta `90dvh` en escritorio y
> pantalla completa en compacto. `fullHeight` conserva paneles independientes;
> `useId()` + atributo `form` mantienen el envío nativo fuera del formulario.
> Sin slot se conserva el comportamiento previo. Inventario:
> `docs/PANEL_MODAL_FOOTERS.md`. No cambia API ni persistencia.

> **Videos comerciales — revisión 2026-09-27:** los dos assets activos duran
> 60 s. `narrationConfig` fija Edge TTS (`edge-tts==7.2.8`, venv separado),
> `es-CO-SalomeNeural`, locale `es-CO`, velocidad natural y lead 0.2 s. Sólo la
> producción de voz requiere red; Nuxt sigue sirviendo MP4 estático. Caché por
> texto/proveedor/voz/locale/velocidad; mezcla validada contra guion, agenda y
> configuración. La agenda HTML gobierna también animaciones, clics y progreso.

> **Video de propuestas — 2026-09-27:** tercera composición HyperFrames en
> `explainers/brag-v2/proposal/`, 58,2 s en español con Edge TTS colombiano
> (`es-CO-SalomeNeural`), música y subtítulos integrados. Las utilidades de voz
> reproducen el soporte de proveedor/locale y fingerprint del PR #432; los dos
> MP4 comerciales no se modifican. Producción: un worker, codificación final
> con dos threads, H.264/AAC y faststart. El nuevo control global se administra
> en Propuestas → Configuraciones y la preferencia individual en General.
> Migración `content.0268_proposal_explainer_video`; la aplica el deploy.

> **2026-09-26 — enlaces seguros:** `secure_links` reutiliza
> `credential_cipher` (sin variable nueva) pero trata un descifrado vacío como
> error. `create_secure_link` y `update_secure_link` aceptan secretos en claro:
> riesgo `write` (un intent sensible persistiría argumentos), ninguna clave de
> contenido termina en `_id` y la URL sólo se devuelve al crear;
> `reactivate_secure_link` y `delete_secure_link` requieren confirmación sin URL.
> `reveal_secure_link_content` requiere permiso explícito y confirmación con
> resultado efímero: sólo se persiste un comprobante y se audita `mcp_viewed`.
> Throttles fijos 10/h (creación pública) y 30/min (status/reveal), reCAPTCHA
> `verify_captcha` + honeypot, `Cache-Control: no-store`. Correo
> `secure_link_received_team` por el gateway. Migraciones
> `secure_links.0001` y `content.0259` (descripción del conector). Tests en
> `backend/secure_links/tests/`.

En el catálogo de enlaces seguros, `panel_required` define los campos exigidos
en el Panel y `panel_create_hidden` los que se omiten en el alta. La edición
y la lectura etiquetada admiten los campos históricos de credenciales.
`required` mantiene la regla del formulario público, Plataforma y MCP.
El Panel localiza los errores de contenido mediante `field_codes`.

> **2026-09-25 — producción audiovisual v2:** el pipeline de `explainers/`
> acepta `--edition brag-v2` y mantiene v1 como default. La narración Kokoro
> usa cache por contenido y rechaza desbordes; un fingerprint liga voz, guion
> y schedule. Render 1080p/30fps H.264/AAC con faststart y portada en frame cero.
> Assets activos con sufijo `-brag-v2-es`; guía en `explainers/brag-v2/README.md`.

> **2026-09-24 — copia de documentos:** Exportación Markdown: endpoints administrativos `contract/markdown/`, `formalization/markdown/{kind}/` y `documents/{doc_id}/markdown/`; descarga del original vía `documents/{doc_id}/download/`. Sesión del panel, IsAdminUser, no-store y pertenencia a la propuesta. Migración 0255 para el snapshot interno; PDF legado se extrae bajo demanda. Detalle de formatos y presupuestos en `docs/PROPOSAL_FORMALIZATION.md`.

> **CAPTCHA de login — 2026-09-23:** ambos accesos requieren claves v2 y
> hostnames explícitos. `RECAPTCHA_ENABLED` sólo permite opt-out local/test;
> producción lo fuerza. El build necesita `NUXT_PUBLIC_RECAPTCHA_SITE_KEY`
> igual a `RECAPTCHA_SITE_KEY`. `check --deploy --tag security` verifica el
> backend; falta de claves y caídas del proveedor dejan el acceso cerrado.
> Suite de navegador aislada: `playwright.captcha.config.js`. Runbook completo
> en `docs/LOGIN_CAPTCHA.md`; activación depende del deploy con claves reales.

> **Relieve comercial — 2026-09-23:** `.public-document-canvas` usa un token
> independiente de `surface` para separar página e interiores de las tarjetas
> en ambos temas. La paleta sigue acotada a `.public-document-theme`, también
> en diálogos. `usePublicDocumentEntrance` observa sólo wrappers marcados,
> registra secciones recibidas tras hidratación y desconecta al desmontar;
> la animación es progresiva, una vez por elemento, sin ocultar contenido por
> defecto y respeta `prefers-reduced-motion`. Los controles fijos quedan fuera
> de wrappers animados. No cambia API, persistencia ni rutas.

> **Plantillas HTML de Linktree — 2026-09-23:** paquetes privados, versiones inmutables, renderer Mustache escapado y validación visual con Chromium en Huey. Compartición por cliente, preview sandbox, CSP pública y analítica agregada sin identificación. Migración `0253_linktree_html_templates`; requiere instalar Chromium con el usuario de Huey. Contrato y operación: `docs/LINKTREE_HTML_TEMPLATES.md`.

> **Historial por registro — 2026-09-22:** migraciones aditivas `content.0250–0251`; inicialización reanudable `initialize_entity_history` después del deploy. Lecturas session/CSRF solo admin (Contable: superuser), veinte resúmenes por página; snapshots y PDFs a demanda. Mantener archivos y `PROJECT_ACCESS_CIPHER_KEY` junto con los backups. Los nuevos escritores deben usar servicios/`history_operation`; no SQL directo. Véase `docs/ENTITY_HISTORY.md`.

> **Controles públicos comerciales — 2026-09-19:** el tema claro se restablece
> explícitamente dentro del scope público, incluso si el panel dejó `.dark` en
> un ancestro. Se preservan las claves `projectapp-additional-modules-theme` y
> `projectapp-financing-theme`. Compartir usa la URL actual completa y ofrece
> copia con feedback y Web Share; `AbortError` es una cancelación silenciosa.
> Las rutas antiguas `/panel/financing[/…]` redirigen a
> `/panel/partnership-program[/…]`, conservando idioma y query en Django y
> también hash en Nuxt. El destino mantiene `admin-auth`. No hay migraciones.

> **Contrato PWA del panel — 2026-09-19:** `/manifest.webmanifest` identifica
> `/panel`, abre `/es-co/panel` y usa `standalone`; `/sw.js` se registra con
> `scope: /` y `updateViaCache: none`. Ambos son públicos, GET/HEAD, MIME
> explícito, `Cache-Control: no-cache` y 404 cuando falta el build; nunca usan
> el fallback Nuxt ni la caché immutable de `/static/`. El worker no usa Cache
> Storage y solo transforma errores de red de navegaciones GET del panel o
> `/admin/login/` en un aviso bilingüe 503/no-store con Reintentar. HTTP 4xx/5xx,
> APIs, POST, callbacks y otras páginas mantienen el comportamiento ordinario.
> El estado de instalación vive por instancia Nuxt; únicamente la invitación
> usa sessionStorage tolerante a errores. No hay dependencia, migración ni
> cambio de autenticación. `npm run build:django` valida los assets antes del
> swap; `npm run e2e:pwa` prueba el build con Django aislado mediante
> `projectapp.settings_test` (venv opcional: `PWA_TEST_PYTHON`). CI ejecuta y
> combina esos resultados con los de Nuxt dev.

> **Monitoreo operativo — 2026-09-19:** app `monitoring`, migraciones aditivas,
> API `/api/monitoring/`, página `/panel/monitoring` y provisión explícita con
> `configure_monitoring`. El backend distingue orden de observación y orden de
> recepción; `external_id` es único por fuente. Credenciales Bearer nunca se
> almacenan en texto; administración con sesión/CSRF. Las pruebas se ejecutan en
> `projectapp.settings_test` dentro del worktree. `create_fake_monitoring` exige
> desarrollo explícito y nunca se corre en este VPS. Runbook: `docs/monitoring.md`.


> **Contrato técnico de orden de ingresos — 2026-09-04:** el estado persistido
> usa `projectapp-accounting-incomes-sort` con la forma `{ key, dir }` y acepta
> sólo columnas declaradas y direcciones `asc|desc`; cualquier dato inválido
> cae al baseline `period_label:desc`. Mes compara `period_date`, alterna dos
> direcciones y nunca queda neutro. Total inicia en `desc`, sigue a `asc` y
> luego restaura Mes descendente. El mismo ref reactivo sobrevive filtros,
> quick tabs y Agrupado/Clásico; la recarga lo recupera del navegador. No hay
> payload, endpoint, migración ni dependencia nueva.

> **Contrato técnico de capas y agrupación de cobros — 2026-09-04:**
> `BaseTooltip` resuelve por inyección el floating root del `BaseModal` dueño y
> teletransporta allí su contenido; fuera de un modal conserva `body` como
> fallback. Así el tooltip participa del stacking context del overlay sin
> aumentar globalmente su `z-index`. `ReceivablesModal` agrupa en cliente o
> proyecto mediante funciones puras sobre las filas ya filtradas, reutiliza
> `IncomeGroupedTable` para bandas, colapso y totales, y mantiene Agrupado/
> Cliente como estado local reiniciado al abrir. No cambia endpoints, esquema,
> settings ni almacenamiento del navegador.

> **Contrato técnico de destinatarios múltiples — 2026-09-04:** los endpoints
> manuales aceptan `recipient_emails: string[]` y `cc_emails: string[]`, y
> conservan compatibilidad con `recipient_email`/`recipient` singulares. El
> servidor normaliza a minúsculas, valida formato y correo temporal, rechaza
> duplicados dentro o entre encabezados y aplica máximo 10 direcciones
> combinadas. `content.0246` añade `EmailLog.recipient_kind`, el índice
> `(delivery_id, recipient_kind)` y los arrays To/CC de
> `EmailDeliverySnapshot`; el backfill clasifica primarios legados como To y
> copias configuradas como BCC. Las APIs de historial devuelven
> `to_recipients` y `cc_recipients` con estado/cliente por dirección, pero
> cuentan y paginan por entrega. MCP describe el mismo payload y límite.

> **Contrato técnico de cuentas por cobrar — actualizado 2026-09-04:** la migración
> `content.0244` añade booleano de selección, catálogo de confianza
> `high|medium|low`, índice de lectura y constraint
> `income_candidate_expected_company`. `GET /api/accounting/receivables/`
> devuelve todos los ingresos esperados abiertos de empresa, sin filtro de año,
> junto a `selected_*`, `high_*` y cuatro grupos de totales original/abonado/
> pendiente. El KPI consume `high_total` —monto original, no saldo— y las
> mutaciones usan el endpoint ordinario de ingresos, por lo que conservan
> validación, auditoría y correo. `collection_confidence` nunca escribe
> `is_receivable_candidate`: REST, MCP y el formulario admiten ambos campos como
> decisiones independientes, y el frontend sólo cambia el interruptor desde su
> control manual. Alta/edición muestran ambos ejes; duplicar los reinicia y una
> fila ya cobrada conserva la clasificación en lectura. No hay nueva migración
> ni corrección retroactiva. ApexCharts recibe `chart.foreColor`, `theme.mode`,
> colores de leyenda/no-data y tooltip desde tokens reactivos.

> **Contrato implementado — MCP operativo 2026-09-02:** la ampliación conserva
> JSON-RPC y los clientes 2025, añade `structuredContent`, `outputSchema`,
> anotaciones de riesgo, credenciales Bearer con alcance y trazas por request.
> Las mutaciones reversibles admiten un `if_match` opcional compatible; las
> sensibles usan un intent efímero, ligado a credencial y huella de argumentos,
> antes de `confirm_action`. Los uploads binarios usan handles temporales con
> tamaño, MIME y SHA-256 verificados.

> **Política técnica de financiación 2026-09-03:** la migración `content.0244`
> crea revisiones inmutables, asigna una revisión legacy a otrosíes existentes y
> publica la política vigente 20–140 millones COP, 12 meses, máximo 80 %
> financiado, recargo 2 % y vencimiento entre días 1–5. `GET|POST
> /api/financing/settings/` es exclusivo de administradores y publicar siempre
> crea una versión; `POST /api/financing/agreements/<id>/apply-current-policy/`
> sólo opera sobre borradores. Los acuerdos USD congelan
> `eligibility_exchange_rate`; listos, activos y completados preservan política,
> calendario, plantilla y snapshot legal.

> **Contrato técnico validado — otrosíes de financiación (2026-09-03):** la
> ampliación añade persistencia y endpoints exclusivamente administrativos;
> mantiene públicos sólo el programa bilingüe y su booklet. Los PDFs firmados
> se guardan fuera de `MEDIA_ROOT` público y viajan únicamente mediante una
> vista autenticada. El calendario conserva doce cuotas positivas, ordenadas,
> únicas, con vencimiento entre los días 1 y 5 y suma exacta al saldo financiado.

> **Contrato técnico de financiación — 2026-09-02:**
> `GET /api/financing/public/?lang=es|en` entrega el programa informativo y
> `GET /api/financing/public/pdf/?lang=es|en` responde el PDF localizado con
> `Cache-Control: private, no-store`; idiomas no soportados devuelven 400. Las
> rutas canónicas `/es-co/partnership-program` y `/en-us/partnership-program`
> (Programa de Alianza desde 2026-09-14; `/financing` responde 301 en
> `serve_nuxt`) se prerenderizan y publican `canonical`, `hreflang` y JSON-LD
> `Service`. El contenido de la
> calculadora sólo describe el input —necesidad, resultado esperado y contexto—
> y el output —esfuerzo relativo XS–XL, trabajo/tiempo y rango de precio con
> supuestos—; no expone fórmulas, tarifas ni metodología interna. El tema local
> persiste en `projectapp-financing-theme`. El catálogo responsive vigente
> se deriva del Mapa de vistas y del contrato de aceptación responsive.

> **Contrato paginado del Gestor Documental — 2026-09-02:**
> `GET /api/documents/browse/` acepta los mismos filtros de
> `/api/documents/`, además de `page` y `page_size=10|12`, y responde
> `{results,count,page,page_size,total_pages}`; una página alta se normaliza a
> la última y valores no positivos o tamaños ajenos responden 400. `folder=root`
> se resuelve en backend con las mismas reglas del árbol global o de la entidad
> proyecto/cliente, incluida su carpeta madre administrada. La consulta visible
> se mantiene en cuatro queries para una página común (count, filas, tags y
> estados). Sobre datos reales, diez muestras dieron p95 de 464 ms para los 138
> activos, 57 ms para la raíz del proyecto más cargado y 178 ms para la carpeta
> más cargada; cada página transportó 14.5–16.9 KiB. El objetivo operativo queda
> en p95 ≤ 500 ms desde intención hasta filas estables. No se añadieron índices,
> caché, SSR ni migraciones porque el N+1 y el volumen del payload explicaban la
> demora medida.

> **Contrato técnico de tracking de propuestas — 2026-09-02:**
> `ProposalEngagementSerializer` limita sesión, modo, finalización, cantidad de
> secciones, longitudes y tiempo finito. `ProposalTrackingService.record()` toma
> `select_for_update()` sobre la propuesta y persiste el heartbeat completo en
> `transaction.atomic()`; un `(proposal, session_id)` incrementa el contador una
> sola vez. `useProposalTracking` no envía antes de cinco segundos visibles,
> mantiene heartbeat cada 30 s y usa beacon final al ocultar/salir. El email de
> primera vista transita `not_started → pending → sending → sent|failed|skipped`,
> admite cuatro intentos y reconciliación cada cinco minutos. Un fallo de
> enriquecimiento de `EmailLog` posterior a SMTP no convierte una entrega
> aceptada en reintento duplicado. Los detalles operativos sólo salen por APIs
> admin y el comando diagnóstico exige settings de producción salvo override.

> **Color técnico de `accounting_change` — 2026-09-02:** el contexto del
> template expone un `accent_color` tomado exclusivamente de la clasificación
> cerrada `income|outflow|neutral`: `#15803d`, `#b45309` o `#1d4ed8`. El HTML
> inline lo aplica a cabecera y valores nuevos; los anteriores mantienen
> `#b91c1c`. `AccountingChangeLog.movement_direction` conserva `in|out` sólo
> para eventos de Bolsillo y no se serializa en panel ni MCP. Todo escritor de
> auditoría de Bolsillo captura la dirección dentro de la operación original;
> si un histórico no puede reconstruirse, falla seguro al tono neutral.

> **Orden técnico del Gestor Documental — 2026-09-02:**
> `GET /api/documents/?order=oldest` invierte el orden predeterminado `recent`;
> valores ausentes o desconocidos degradan a `recent`. La consulta ordena por
> `_display_sort_date`, luego `created_at` y `pk`, todos en la misma dirección,
> para conservar paginación determinística. En el frontend `dateOrder` no se
> reutiliza implícitamente en `fetchDocuments`/`searchDocuments`: la página del
> gestor lo propaga en cada intención y los consumidores compartidos conservan
> su default. La URL limpia representa más nuevos; sólo más antiguos escribe
> `order=oldest`. `DocumentsTable` publica `aria-sort` y el botón informa la
> siguiente acción, no sólo el estado actual.

> **Navegación contextual de Documentos — 2026-09-02:**
> `contextualFolderFilters` conserva `project` o `client` cuando la carpeta
> destino pertenece a la entidad seleccionada, incluida su raíz lógica, y limpia
> ambos ejes para Carpetas propias o destinos ajenos. `index.vue` usa esa única
> decisión tanto en el clic simple como en el `href` real de la carpeta; el
> origen serializado por el editor recibe así `folder` + entidad y puede restaurar
> el recorrido completo con `focus`. No cambia API, backend ni esquema.

> **Paridad técnica del catálogo público — 2026-09-01:**
> `useAdditionalModulesTheme` persiste `light|dark` en
> `projectapp-additional-modules-theme`; la guía persiste su cierre en
> `projectapp-additional-modules-guide-seen` y puede forzarse desde su botón
> flotante. `CatalogView` aplica `data-theme` también al `BaseModal` de detalle,
> comparte `downloadPdf()` entre ambas acciones PDF y reserva espacio inferior
> para los controles con `env(safe-area-inset-bottom)`. `ShareButton` relee
> `window.location.href` al abrir, usa Clipboard API con feedback visible y
> ofrece Web Share cuando está disponible. La guía tiene copy ES/EN propio,
> descarta targets ausentes y respeta `prefers-reduced-motion`. Todo el contrato
> es frontend-local y reutiliza los endpoints públicos existentes.

> **Transición de estado 2026-09-01:** el modal separa
> `previewErrorMessage` de `applyErrorMessage` y activa la validación local con
> `reviewAttempted`. `BaseFormField` enlaza cada error con su `select` o
> `textarea` mediante `aria-invalid`/`aria-describedby`; las decisiones de
> ingresos pendientes y la nota de una transición excepcional se limpian de
> forma independiente al corregirse. El footer usa `BaseModalActions` sticky y
> no renderiza resúmenes rojos. No hay cambio de payload, API ni esquema.

> **Contrato técnico del calendario contable — 2026-09-01:**
> `AccountingSettings.overdue_reminder_frequency` acepta `weekly` o
> `biweekly`; `IncomeRecord.reminders_muted` y
> `reminders_muted_until` controlan la pausa individual. El endpoint
> `POST /api/accounting/incomes/<id>/mute/` alimenta el store Pinia y la fila
> conserva el estado visible tras éxito o fallo. El flujo P1
> `admin-accounting-income-reminder-mute` declara y ejecuta outcomes
> `display`, `success`, `error` y `failure`; el registro sharded es la fuente y
> `generate_flow_registry.py` deriva el mapa y las constantes.

> **Follow-up técnico 2026-09-01:** los serializers de enlace seleccionado y
> PDF administrativo aceptan `language` omitido y aplican `es`; el modal reinicia
> cada apertura en español y permite elegir inglés, mientras `QuickAccess`
> siempre proyecta el catálogo canónico y su PDF completo en español. El helper
> `is_staff_session(request)` lee la sesión Django real aun en endpoints DRF
> públicos y evita la escritura antes de validar o crear eventos. No hay
> migración, backfill ni cambio en métricas ya persistidas.

> **Icon feedback refinado 2026-09-01:** `BaseButton` expone `unstyled` sin
> perder su activación de 420 ms, foco, semántica ni mínimo táctil de 44 px. El
> contenido icon-only presiona 1 px, asciende hasta 3 px con escala máxima de
> 108% y aterriza sin sobrescribir el transform ni el borde del control; nombres
> de animación alternados reinician clics consecutivos. El foco usa
> `focus-visible` y reduced motion elimina keyframes y reduce temporalmente la
> opacidad del glifo durante el mismo estado.
> `BaseTooltip.forceOpen` permite que `BaseActionButton.statusLabel` sea visible
> y anunciado con tono info/success/danger; una copia exitosa proyecta el check
> de `complete` hasta que ese estado expire. `useClipboardFeedback` espera la
> promesa de Clipboard API, conserva éxito 2 s y fallo 3 s, limpia timers al
> desmontar y deja al consumidor publicar el error de negocio. El check
> `check:icon-interaction-feedback` se ejecuta en CI junto al catálogo del panel.

> **Acceso rápido 2026-08-31:** `QuickAccess.vue` concentra las acciones
> comerciales del catálogo y tiene variantes completa/compacta para módulo y
> dashboard. La URL visible usa el origen del navegador con fallback SSR; su
> copia conserva el texto seleccionable cuando Clipboard API falla. El PDF
> completo consume `GET /api/additional-modules/public/pdf/?lang=…` como `Blob`
> mediante el cliente HTTP del panel.
> El resumen `additional_modules` del dashboard expone `active_module_count`,
> `active_share_count`, `unopened_active_share_count` y `last_viewed_at`; no
> expone precios ni reemplaza el seguimiento detallado de los enlaces
> seleccionados.

> **Estado 2026-08-30 — implementado:** `accounts.0058` añade
> `CommunicationPanelPreference` y los endpoints administradores GET/PATCH/reset.
> El store normaliza el contrato por cuenta, migra una sola vez las claves locales
> legadas y conserva defaults seguros si la API falla, sin bloquear el listado.

> **Formularios 2026-08-29:** `BaseFormField` centraliza el mensaje visible,
> `role="alert"`, `aria-invalid` y `aria-describedby` tanto para validación
> nativa como para errores explícitos del API. `ClientAutocomplete` sólo ofrece
> creación al vuelo cuando el consumidor declara `allow-create`, conserva esa
> acción visible aun con coincidencias y puede exigir una selección realmente
> confirmada. `BaseModalActions` mantiene las acciones finales aisladas del
> contenido de validación.

> **Tracking 2026-08-29:** `useProposalTracking` suspende su intervalo durante
> `document.visibilityState=hidden`, finaliza por `sendBeacon`, reanuda con un
> segmento nuevo y comparte una sola promesa para flushes concurrentes. Al
> confirmar un POST sólo retira las entradas incluidas en ese request.

> **Actualización — 2026-08-28:** cada entrega crea un snapshot previo al SMTP
> con cuerpo, enlaces, MIME total y bytes decodificados de sus adjuntos. Si el
> almacenamiento falla, el gateway bloquea el envío. Los archivos se sirven por
> endpoints administradores `no-store`, el PDF usa el visor compartido y el
> reenvío sólo admite cambiar destinatario mientras reutiliza la copia archivada.

> **Actualización 2026-08-30:** el catálogo adicional reutiliza DRF FBV,
> servicios de dominio, ReportLab, el cliente HTTP del panel y componentes base.
> Catálogo y PDF aceptan `lang=es|en`; una descarga administrativa admite
> `recipient_label` opcional (máximo 255 caracteres) y lo usa sólo durante el
> render. La preferencia de presentación se limita a `cards`, `list` o
> `accordion` y vive en `projectapp-additional-modules-view-mode-panel` o
> `projectapp-additional-modules-view-mode-public`. La página canónica sigue
> indexable/prerenderizada, los enlaces seleccionados siguen en `noindex` y los
> errores JSON de PDF se recuperan aunque Axios los entregue como `Blob`.

## 1. Technology Stack

| Layer | Technology | Version |
|-------|-----------|---------|
| **Backend Framework** | Django | 6.1 |
| **REST API** | Django REST Framework | 3.18.0 |
| **JWT (platform)** | djangorestframework-simplejwt | >=5.3,<6.0 |
| **Frontend Framework** | Nuxt 4 | ^4.5.2 |
| **Vue** | Vue 3 | ^3.5.42 |
| **State Management** | Pinia (Options API) | ^4.0.3 |
| **CSS Framework** | TailwindCSS | ^6.14.0 (@nuxtjs/tailwindcss) |
| **Animations** | GSAP + ScrollTrigger + ScrollToPlugin | ^3.15.0 |
| **Charts** | ApexCharts + vue3-apexcharts | ^7.0.0 + ^1.11.1 |
| **i18n** | @nuxtjs/i18n | ^10.6.0 |
| **Task Queue** | Huey (RedisHuey) | >=3.3.4 |
| **Cache/Queue Backend** | Redis | >=8.1.0 |
| **Database (prod)** | MySQL 8.4 | via mysqlclient >=2.2 |
| **Database (dev)** | SQLite 3 | built-in |
| **HTTP Client** | Axios | ^1.20.0 |
| **PDF Generation** | ReportLab + pypdf | `>=5,<6` + `>=6.16.2,<7` |
| **Image Processing** | Pillow | 12.3.0 |
| **Email** | Django MAILERS + EmailMultiAlternatives | SMTP (GoDaddy) |
| **WhatsApp** | CallMeBot API | via requests |
| **Testing (backend)** | pytest + pytest-django + pytest-cov | 9.1.1 + 4.14.0 + 7.1.0 |
| **Testing (frontend unit)** | Jest + @vue/test-utils | 29.7.0 + ^2.5.0 |
| **Testing (E2E)** | Playwright | ^1.62.1 |
| **Linter** | Ruff | via ruff.toml |
| **Pre-commit** | pre-commit | .pre-commit-config.yaml |
| **CI/CD** | GitHub Actions | ci.yml |
| **Server (prod)** | Gunicorn + Nginx | `>=26.2,<27` |
| **Process Manager** | systemd | 3 services |
| **Backups** | django-dbbackup | >=4.0.0 |
| **Profiling** | django-silk (optional) | >=5.5.2 |
| **Config Management** | python-decouple | >=3.8,<3.9 |
| **Fake Data** | Faker | 40.37.0 |
| **Token Encryption** | cryptography (Fernet) | >=50.0.1,<51 | LinkedIn OAuth token + Project admin credential encryption |
| **MCP Transport** | JSON-RPC over Streamable HTTP | Per-connector capability URL; DRF throttle key is client IP + registered slug |

---

## 2. Development Setup

### Backend

```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # Edit with local settings
python3 manage.py migrate
python3 manage.py createsuperuser
python3 manage.py create_fake_data 5    # Creates contacts, portfolio, proposals, blog
python3 manage.py runserver             # http://127.0.0.1:8000
```

### Frontend

```bash
cd frontend
npm install
npm run dev                             # http://localhost:3000
```

#### Documents navigation URL contract

`useDocumentFilterQuery` synchronizes the list with these canonical query keys:
`folder`, `scope`, `states`, `without_states`, `preset`, `client`, `project`, `by`, `q`,
`order`, `view`, `page` and `focus`; `tags` remains accepted only for legacy deep
links during the workflow rollout. Defaults are omitted, ids are normalized, and
interactive filter changes use `router.replace` so browser history represents meaningful list states.
`by=project|client` makes a shared link reproduce the visible entity navigator;
without that explicit override, `document_navigation.js` hydrates the account's
server-side `UserProfile.document_navigation_mode` preference. The list accepts
`project=none` and `client=none` as first-class unassigned scopes.
Global search uses an effective all-documents scope without overwriting the scope
that must be restored when the search is cleared or revisited.

Editor links carry `from=<localized documents-list URL>`. All editor exits resolve
that value through `documentReturnNavigation.js`, whose allowlist accepts only the
Documents list in the current application. The explicit return adds `focus` and
restores the owning page before focusing its row/card; native browser Back consumes
the original route entry. A direct, malformed or cross-module `from` falls back to
the localized Documents root.

### Codex Runtime Surfaces (ProjectApp)

- Always-on instructions:
  - `AGENTS.md`
  - `backend/AGENTS.md`
  - `frontend/AGENTS.md`
- Native repo skills: 56 directories under `.agents/skills/`; the parallel `.claude/skills/` tree has 55. `proposal-create` and `data-integrity` exist in both ecosystems and keep their shared body/references aligned, with ecosystem-specific invocation metadata (`data-integrity` is explicit-only: `disable-model-invocation: true` / `allow_implicit_invocation: false`).
- Project config: `.codex/config.toml`
- Methodology guide: `docs/CODEX_METHODOLOGY_GUIDE.md`
- Setup & activation: `docs/CODEX_SETUP.md`
- Migration history: `docs/CODEX_MIGRATION_MAP.md`
- Compatibility surfaces: `CLAUDE.md`, `backend/CLAUDE.md`, `frontend/CLAUDE.md`, `.claude/`
- Naming policy: `debug` is canonical; `debugme` remains as legacy alias

`proposal-create` reads proposal shape and business defaults at runtime rather than freezing them in the skill. Its artifacts live under the gitignored `proposal-artifacts/`: an importable JSON plus a manifest for environment, base/effective price, hosting, modules and section visibility. Its optional creator uses `ProposalFromJSONSerializer` and `build_proposal_from_json`; database writes require a dry-run followed by the literal `CREATE_DRAFT` confirmation.

`client-report` owns the canonical client-delivery copy for report documents. It
generates `client_email_subject`, `client_email_body`, and
`client_whatsapp_message`, then sends them with the markdown through the Documents
MCP after operator confirmation. `client-message` delegates report creation and
prints those exact values rather than redrafting them. The fields are optional model
metadata exposed by admin detail/create/update and MCP detail/create/update only.
`client_custom_notes` extends the same private boundary with an ordered JSON list of
`{title, content}` objects; `document_notes.normalize_client_custom_notes()` is the
shared REST/MCP validator, trims both values, requires both to be non-empty, and caps
titles at 255 characters. `client-report` and `client-message` deliberately leave
that free-form collection alone. List serializers, PDF generation, and platform
document serializers exclude all four private-note fields.
On the admin edit page, the notes modal reuses `PATCH documents/:id/update/` with
only those four fields. `useUnsavedGuard.commit(keys)` re-baselines that saved subset
without clearing unrelated page edits. On the create page the same modal runs in
draft mode and performs no request until the complete document is created.
Saving a whole editor goes through `useUnsavedGuard.beginSave()`: what was sent counts
as saved, and what is written while the server answers stays on screen as pending.

### Task Queue (for async features)

```bash
cd backend
source venv/bin/activate
python3 manage.py run_huey              # Requires Redis running
```

> **Note**: In development, Huey runs in `immediate` mode (tasks execute synchronously) when `DJANGO_ENV != 'production'`.

### Useful Management Commands

| Command | Description |
|---------|-------------|
| `create_fake_data --settings=projectapp.settings_dev --replace --count 60 --seed N --anchor-date YYYY-MM-DD` | Atomically rebuild the complete representative dataset |
| `create_fake_clients_projects` | Create the 60-client / 67-project skew and edge identities |
| `create_fake_accounting` | Create coherent dated income, expense, hosting and payment data |
| `create_fake_documents` | Create project/client documents and income-backed collection accounts |
| `backfill_collection_account_pdf_snapshots [--apply]` | Dry-run/apply immutable PDFs for historical issued accounts; prefers exact email evidence |
| `create_fake_communications` | Create short, regular and long client histories |
| `create_fake_auxiliary` | Create Email, QR, Linktree, LinkedIn and MCP list data |
| `create_fake_proposals` | Create fake proposals with sections and requirements |
| `create_fake_blog_posts` | Create fake blog posts with structured JSON content |
| `create_contacts` | Create sample contact entries |
| `delete_fake_data --settings=projectapp.settings_dev --confirm` | Reset development data while preserving staff/catalogs/manual accounting |
| `cleanup_in_calculator` | Clean up stale in-calculator proposal states |
| `update_hosting_specs` | Update hosting tier specifications |
| `create_platform_admin` | Create a platform admin user |
| `seed_demo_clients` | Seed demo client users for platform |
| `seed_platform_data` | Seed full platform demo data (projects, requirements, etc.) |
| `seed_mihuella` | Seed specific demo data for mihuella project |

Fake-data commands share `content.fake_data`: the positive
`FAKE_DATA_ALLOWED` capability, default volume/seed, an isolated per-module RNG,
an explicit business-date anchor and the executable concrete-model inventory.
Base and production settings hard-disable the capability; development settings
enable it while forcing SQLite. The root command is fail-fast inside one outer
transaction, and requires `--replace` on a populated business graph. See
`docs/FAKE_DATA_COVERAGE.md` for targets and relationships.

---

## 3. Environment Configuration

All configuration via `python-decouple` reading from `backend/.env`. Key variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `DJANGO_ENV` | `development` | `development` or `production` |
| `DJANGO_DEBUG` | `true` | Debug mode |
| `DJANGO_SECRET_KEY` | `change-me` | Secret key |
| `DJANGO_ALLOWED_HOSTS` | `` | Comma-separated hosts |
| `DJANGO_DB_ENGINE` | `sqlite3` | Database engine |
| `DJANGO_DB_NAME` | `db.sqlite3` | Database name/path |
| `REDIS_URL` | `redis://localhost:6379/5` | Redis connection |
| `EMAIL_HOST` | `smtpout.secureserver.net` | SMTP server |
| `EMAIL_PORT` | `465` | SMTP port |
| `EMAIL_USE_SSL` | `true` | SSL for SMTP |
| `EMAIL_TIMEOUT` | `20` | Seconds without an answer from the mail server before giving up; keep it under the 30 of a web request |
| `FRONTEND_BASE_URL` | `http://localhost:3000` | Used for proposal links in emails |
| `NOTIFICATION_EMAIL` | `team@projectapp.co` | CSV-supported recipient list for ALL internal team notifications (first view, comments, seller inactivity, stage warnings, stage overdue, etc.). Read by `ProposalEmailService._get_notification_recipients()`. |
| `ENABLE_SILK` | `false` | Enable query profiler |
| `DJANGO_CORS_ALLOWED_ORIGINS` | `http://127.0.0.1:5173,...` | CORS origins |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `http://127.0.0.1:5173,...` | CSRF trusted |
| `PROJECT_ACCESS_CIPHER_KEY` | *(optional when a private key file exists)* | Fernet key for project passwords, notes and secure links. Takes precedence over file configuration; never generate/rotate automatically. |
| `PROJECT_ACCESS_CIPHER_KEY_FILE` | `PRIVATE_MEDIA_ROOT/runtime-secrets/project-access.key` | Private regular file, owner-only permissions; keep outside Git/public media and back up separately. |
| `LINKTREE_BROWSER_VALIDATION` | `true` | Emergency switch for the Linktree template browser checks; `false` rejects candidates with `validator_disabled` without starting Chromium. |
| `LINKTREE_VALIDATOR_TRANSPORT` | `inprocess` | `inprocess` or `unix-socket` (needs the validator socket unit). Contract in `docs/LINKTREE_HTML_TEMPLATES.md`. |
| `LINKTREE_VALIDATOR_SOCKET` | `/run/projectapp-linktree-validator.sock` | Socket of the validator unit. |
| `LINKTREE_VALIDATOR_TIMEOUT` | `180` | Seconds per socket exchange; stays under the 10-minute expiry of pending versions. |
| `LINKTREE_CHROMIUM_EXECUTABLE` | *(empty)* | Optional Chromium binary; empty uses Playwright's own. |

---

## 4. Key Technical Decisions

### Static SPA fallback integrity and locale ownership

- Django's `serve_nuxt` is the production router for generated pages. Private
  routes are skipped during prerender and receive `.output/public/200.html` as
  their client-side entry document.
- Django `_resolve_locale()` redirects `/` to the visitor's `chosen_locale`
  (`en-us` or `es-co`) or negotiates English and Spanish from `Accept-Language`.
  Only a missing, empty or wildcard-only (`*`) header lets nginx's `X-Country`
  select Spanish for a Spanish-speaking country. English is the default, including
  when the browser lists only unsupported languages. The 302 response uses
  `no-store` and keeps the encoded query up to 2,000 characters to fit nginx's
  buffer. Nuxt i18n keeps `strategy: 'prefix'` and `detectBrowserLanguage: false`
  to prevent a self-referential redirect on `/200.html`.
- Only the public language controls save `chosen_locale` in `localStorage` and
  a secure, site-wide cookie lasting one year. Opening a localized URL leaves
  the choice unchanged. The startup plugin clears the old visit data from both
  stores without copying it into the new preference.
- `_private_page_redirect()` owns `/platform` and `/panel` when they come without
  a language: 302 to the same address in `/es-co`, with `no-store`. Links are
  written that way, also in emails already sent, and the router alone would open
  them in `en-us`. These pages ignore the public language choice because their
  content is written in Spanish. A new link to those pages needs no language.
- The `SPA fallback missing` warning reads the segment after the language, which
  is the one that names the page.
- `frontend/update-django-template.js` is the publication chokepoint. It validates
  that `200.html` is non-empty, has no meta refresh, and includes the `#__nuxt`
  mount before staging or swapping `backend/static/frontend/`.

### MySQL uniqueness for optional sync keys

- MySQL does not enforce Django conditional unique constraints. Do not add a
  `condition=... IS NOT NULL` when the field already stores absence as SQL
  `NULL`: a plain composite `UniqueConstraint` preserves multiple `NULL` rows
  and enforces every non-null value on MySQL, SQLite and PostgreSQL.
- `DocumentState.system_key` follows that nullable-column pattern and is unique
  with `catalog`. Optional sync keys that instead encode absence as an empty
  string use functional constraints with `NullIf(F(key), Value(''))`.
- Empty strings converted through `NullIf` can repeat; non-empty values remain
  unique inside their project/user scope.
- Schema migrations must check for existing duplicate non-empty keys before replacing an index, so deployment fails before DDL with a useful remediation message.

### Migration graph convergence

- Parallel feature branches may legitimately create migrations with the same number and parent. After both land, add an explicit empty merge migration that depends on both leaves.
- Never rename or re-parent a migration that has already reached a shared branch or an environment. The merge node preserves both histories and gives later migrations one canonical leaf.
- A pre-deploy check must confirm `MigrationLoader.detect_conflicts()` is empty so a duplicate leaf is caught before the production migration phase.

### View inventory and operational taxonomy are separate contracts

- `frontend/config/viewCatalog.js` is the exhaustive technical inventory. `npm run check:view-catalog` derives Nuxt routes from `frontend/pages/` and rejects orphan pages, stale entries, duplicate URLs/files, route mismatches and invalid metadata in CI.
- `frontend/config/viewCapabilityCatalog.js` is a curated commercial projection over that inventory. It owns three spaces (Panel interno, Plataforma de clientes and Experiencias públicas), their main modules and representative submodules. Its validator guarantees complete metadata, unique nodes, valid relationship endpoints, exact ownership for every catalog route and exact ownership for every technical section without turning source-code dependencies into product relationships.
- `ViewExplorerContextPanel` derives purpose, value, actors, stage, child modules and technical references from the selected or previewed node. Hover/focus preview is ephemeral; selection remains the only interaction that changes the shareable URL. Context is curated and deterministic, with no live-metrics API.
- The Explorer uses compact cards below the landscape breakpoint and positioned semantic buttons plus SVG connectors from landscape upward. `useOrbitalExplorer` owns rotation, pointer drag, keyboard adjustments, zoom and reduced-motion behavior, and accepts an external pause while a tour is active.
- `useViewMapMode` owns shareable `viewMode`, `node`, `tour` and `relations` query state. A valid `tour=<space-id>` normalizes to one of that space's main modules; stopping it preserves `node`, while navigation outside its ordered steps returns to free mode.
- `ViewMapSettings.default_view_mode` accepts `list`, `map` or `explorer`. The backend persists only the preferred entry mode; the active route remains the authority for shared links.

### Client chart loading and bundle budget

- ApexCharts is not a global Nuxt plugin. `components/ApexChart.client.vue` imports only the chart types and features used by the application and is consumed through Nuxt's lazy `LazyApexChart` component.
- Heavy vendor splitting belongs under `vite.$client.build.rollupOptions`; applying the same manual chunks to Nitro's server build can generate unusable server output.
- The production build gate is zero emitted client chunks above 500,000 bytes. Current maximum after gzip-independent measurement is 448,634 bytes.

### Canonical responsive profiles

- Frontend responsive automation uses five named reference viewports: 412×915, 835×1195, 1195×835, 1440×900 and 2560×1440. Physical-device certification is a separate acceptance step.
- `frontend/config/responsive.js` feeds Tailwind and Playwright; `responsiveAcceptance.js` assigns every catalog view to a repeatable module script. Individual pages must not invent alternative device matrices.
- The portrait-tablet profile is an explicit acceptance target, and admin content is capped at 1400 px on the large-monitor profile.
- The responsive Definition of Done, commands and periodic review live in `docs/methodology/responsive-acceptance.md`.

### Responsive panel decisions are capability branches

- The operational compact boundary is `useIsMobile(PANEL_BREAKPOINTS.landscape - 1)`: the 412 px and 835 px reference viewports use drawers/cards; the 1195 px landscape reference uses the two-zone/table branch. Tailwind remains responsible for inner density and card columns, not for duplicating whole interactive trees.
- `BaseDrawer` owns modal semantics, focus containment, Escape/backdrop close and body-scroll lock. Use it for a transient folder/filter/action zone; do not rebuild those mechanics inside a page.
- `BaseModal` already uses `100dvh` below `panel-portrait` and preserves its semantic size above that boundary. Long workflows keep a scrollable body and sticky footer actions; consumers do not introduce a second fullscreen prop.
- Semantic modal ceilings are `confirm` 28 rem, `form` 42 rem, `form-wide` 64 rem, `wizard` 80 rem, `detail` 64 rem and `workspace` `min(90vw, 100rem)`. Consumers select intent and do not pair `kind` with a legacy `size` override.
- Short labels, chips, buttons and segmented options default to `white-space: nowrap`; a sentence-like exception must opt into `labelPolicy="wrap"` or `textPolicy="wrap"`. A segmented group may reflow between options, never inside one option.
- Multi-column forms use `BaseFormRow` bands. Put explanatory copy in the row-level `help`/`#help` surface, and use `BaseFormRowAction` for a button beside a field so its vertical reference is the control band.
- Every panel page in this family consumes `PAGE_MAX_WIDTH` (`max-w-[87.5rem] mx-auto`). At 2560 px, measure the page root rather than inferring the cap from a class.
- Responsive acceptance uses that exact matrix. A qualifying E2E enters from panel navigation, asserts fixture data and verifies `scrollWidth <= clientWidth`.
- The specialized Documents table declares its fixed business order and
  `keep/group` policy in the same column array consumed by width resolution.
  Landscape keeps Actions/Title/States/Date and groups Client/Project; compact
  cards apply the same priority without persisting a user-specific column order.
- A table with one three-dot row menu opts into
  `rowActionsLayout="menu-start"`. The shared table/grid primitives then render
  Checkbox → Actions → Data, reserve an immutable 3.5 rem track outside the
  proportional data split, expose an accessible but visually empty header and
  stop click/auxclick propagation from the action cell. The default
  `inline-end` mode is only for legacy loose-icon action rows; do not migrate
  those implicitly while adopting the kebab contract. Accounting pages pass
  `:show-default-actions="false"` and render `AccountingRowActionsButton`, which
  opens `AccountingRowActionsModal` (close first, then `select(id, record)` on
  the next tick) or the entity's own actions modal.
- KPI cards use `BaseIndicatorCard`. The default `stacked` layout reserves one
  support line; `compact-horizontal` is opt-in for bounded 72–80 px cards, omits
  the row when support is absent and clamps supplied support to one line. In both
  layouts the help control remains outside the optional main action so the DOM
  never nests buttons; the compact layout assigns it a fixed 48 px grid column
  instead of absolute positioning.
  Below `PANEL_BREAKPOINTS.landscape`, dense KPI headers expose two summaries and
  move the complete facts into `BaseDrawer`; expanded layouts may suppress
  zero-valued detail cards but must retain their filters in the compact drawer or
  ordinary filter controls.

### Panel-owned dialogs and observation deletion

- Browser-native `window.alert`, `window.confirm` and `window.prompt` are not UI
  primitives. Panel flows use `BaseModal`, `ConfirmModal` or an inline actionable
  error; `npm run check:panel-native-dialogs` scans `pages/panel` and
  `components/panel`, and CI runs it independently of the affected-flow selector.
- `DocumentNote` soft deletion uses nullable `deleted_at`/`deleted_by`; ordinary
  document, episode and history reads filter deleted rows. `DocumentNoteEvent`
  stores `deleted`/`restored`, actor, timestamp and structural details only.
- All removal paths call `document_note_service.delete_notes()` under one
  transaction and document/note locks. `DELETE .../notes/:id/` is the single-row
  facade; `POST .../notes/bulk-delete/` accepts 1–100 unique IDs from one document.
  Trash, restore and activity use `?scope=deleted`, `.../:id/restore/` and
  `.../notes/events/` respectively.
- The Documents MCP mirrors the lifecycle with `delete_document_notes`,
  `list_deleted_document_notes` and `restore_document_note`; its catalog now has
  17 tools. It reuses the service rather than reproducing workflow rules.

### Static payload and collection policy

- Production sets `experimental.payloadExtraction: false`. The generated site is mounted below Django's `/static/frontend/` CDN prefix; keeping payloads inline prevents Nitro from treating CDN payload URLs as prerenderable HTML routes.
- The transactional deploy, the ops toolkit's regeneration and the in-app `inline` rebuild (local development) call `collectstatic` with `clear=True`/`--clear`. `staticfiles/` is generated output and must not retain hashed chunks or file/directory shapes from older Nuxt builds.
- A production-equivalent build must contain zero `_payload.json` artifacts and zero JavaScript chunks above 500,000 bytes before publication.

### MCP connector concurrency

- Los 18 conectores se declaran en `content/mcp/connectors.py` (`CONNECTORS`);
  reciben buckets independientes por IP y slug. Las URLs históricas con token
  y el endpoint canónico con Bearer coexisten; el token no forma parte del throttle.
- Los slugs desconocidos comparten `unknown`. La pertenencia se comprueba contra
  `CONNECTORS` antes de usar una ruta en la clave; `TOOLS_BY_SLUG` es el catálogo
  compuesto de herramientas, no otro inventario de identidades.
- `ConnectorSpec` es la autoridad de versión e instrucciones. Un cambio de
  contrato público requiere incremento de versión, changelog y
  `mcp_schema_report --write-fingerprints` desde `backend/` con
  `DJANGO_SETTINGS_MODULE=projectapp.settings_test`. `connector_contracts.json`
  guarda versión y SHA-256 del contrato; el SHA-256 excluye la versión y el
  orden del catálogo. `test_mcp_connector_registry.py` detecta diferencias con
  ese lock; el [runbook](../MCP_VALIDATION_RUNBOOK.md) describe medición local y remota.
- `content/mcp/contracts.py` is the field-level anti-drift manifest. A model change
  in one of those domains must update its classification, tool schemas and
  descriptions in the same delivery; focused tests fail on missing or stale fields.
- `docs/MCP_VALIDATION_RUNBOOK.md` is the repeatable create/read/update/error script
  for connector delivery and later revalidation.

### Single outbound email gateway

- Production code may perform Django mail I/O only through
  `content.services.email_delivery_service.EmailDeliveryGateway`; a focused
  static test scans every backend Python file and rejects direct alternatives.
- Every call carries a stable `template_key` registered in
  `outbound_email_inventory.OUTBOUND_EMAIL_CHANNELS`. Unknown keys raise before
  SMTP, and every non-client message also requires an explicit classification.
  The same copy rule applies to client, internal and security traffic.
- The primary envelope is sent before any copy lookup or copy SMTP attempt.
  Manual sends place every visible To/CC address in that same envelope;
  configured internal recipients then receive independent BCC-only envelopes.
  A lookup/copy failure is logged independently and cannot alter or retry the
  already-successful primary delivery.
- Before the primary SMTP call, the gateway renders a clone into MIME and writes
  `EmailDeliverySnapshot`, `EmailAttachmentSnapshot` and `EmailLinkSnapshot`.
  Attachment payloads are decoded from the rendered MIME, hashed and stored as
  independent media files; a capture/storage/provenance mismatch raises and
  prevents transport. Primary and copy logs reference the same snapshot.
- `EmailLinkSnapshot.url` keeps the exact URL up to 2048 characters, but database
  uniqueness uses the fixed 64-character `url_sha256` with `snapshot`. Indexing
  the full URL under MySQL `utf8mb4` can exceed InnoDB's 3072-byte key limit.
  The model save path owns fingerprinting, so the snapshot writer must not bypass
  it with `bulk_create`.
- Migration `content.0223_email_delivery_snapshots` contains a MySQL-only recovery
  guard for its known non-transactional partial-apply state. It removes the three
  snapshot tables and `EmailLog.snapshot_id` only when every artifact is empty;
  any retained snapshot or reference aborts before cleanup. Its `RunPython` is
  explicitly `atomic=False`, because Django otherwise opens a transaction around
  the recovery and MySQL rejects the required DDL. Migration `0228` backfills
  fingerprints before adding the short unique constraint.
- `EmailLog.delivery_id` groups every visible address and copy attempt;
  `delivery_role=primary|copy` keeps dashboards, cooldowns, contact counts and
  retry endpoints from treating internal copies as new primary sends. Every
  gateway send has baseline history, including internal and security messages;
  `recipient_kind=to|cc|bcc` preserves header semantics while grouped queries
  count one delivery and retain per-address status. Complete bodies are retained
  by the explicit product policy.
- Copy recipients are database configuration, separate from
  `NotificationRecipient`/`NOTIFICATION_EMAIL`, and can subscribe to one or
  more stable families. Migration `content.0225` provisions
  `carlos18bp@gmail.com` active for all eight families; the address remains an
  administrable `EmailCopyRecipient` row instead of transport-layer branching.
  See `docs/client-email-copy-inventory.md`.
- `/api/emails/history/<log>/attachments/<attachment>/` streams retained bytes
  only to panel admins (`private, no-store`; inline only for PDF). Exact resend
  accepts validated To/CC groups, constructs a new snapshot with `resend_of`,
  and preserves archived subject/body/attachments. Rows without a snapshot are
  `legacy_partial` or `legacy_unknown` and cannot be downloaded or resent.

### Document workflow is episode-derived and visibility-independent

- `Document.is_client_visible` is the only client-portal visibility gate. The
  legacy `status` field remains temporarily for expand/contract compatibility and
  must not be reused for internal workflow decisions.
- `DocumentStateGroup.selection_mode` expresses the only-one cycle versus additive
  signals. `DocumentState.system_key` is stable integration identity; the user-facing
  name, description and color remain editable. Seed states may not be moved into a group whose
  mode contradicts their integration role.
- Open `DocumentStateEpisode` rows are the materialized current state. Every open,
  close, removal, exclusive transition, merge and effective-date correction writes a
  `DocumentStateEpisodeEvent`; this document-local stream is the single audit source
  for workflow changes.
- All episode writes go through `document_state_service`, which locks the document
  and validates future dates, exclusivity and symmetric incompatibilities. Catalog
  edits are rejected when they would invalidate combinations already active.
- `DocumentNote` is the normalized private observation model.
  `document_note_service` links it to needs-fix and refuses to auto-close the signal
  while another linked observation remains open.
- Migration `content.0210_document_state_episodes` is deliberately non-inferential: Published maps to
  visibility, existing documents receive no invented cycle state, old tag assignments
  become additive episodes with unknown `opened_at`, and collection accounts remain
  outside this workflow.
- The panel client uses `stores/services/request_http` through the Options-API
  `document_states.js` store. State names are suggestions only; all mutation and
  conflict enforcement remains server-owned.

### Project lifecycle reuses the shared state engine

- `DocumentStateGroup`, `DocumentState`, `DocumentStateEpisode` and
  `DocumentStateEpisodeEvent` are catalog-scoped (`documents` or `projects`). An
  episode belongs to exactly one document or project.
- `Project.current_state` is canonical. `Project.status` is a compatibility mirror;
  create/update APIs reject direct lifecycle input outside the transition service.
- `content.services.project_state_service` owns preview, token validation, atomic
  consequences, history initialization, catalog merge and hosting-failure suggestions.
- Session/CSRF APIs: `GET|POST /api/project-states/`, catalog update/retire/merge,
  `POST /api/projects/<id>/state-transitions/preview/`, apply at
  `/state-transitions/`, and `GET /state-history/`.
- Nothing reopens what a suspension closed. The preview of the way back lists it in
  `cancelled_incomes` and `archived_payments`, counted from the last day the project
  billed, and the transition modal shows both totals before confirming.
- Nuxt uses the Options-API `project_states.js` store and the same
  `StateCatalogManager` / `StateHistoryModal` primitives as Documents. The project
  transition modal is specific because it must collect financial decisions.
  `ProjectStateHelpBadge` pairs the editable `description` with the derived,
  read-only `operational_effect_help` in counts, filters, rows, cards, catalog and
  transition context, with pointer, keyboard and touch access.
- `StateCatalogManager` keeps catalog validation local to each action, in both
  the project and the document catalog (2026-09-26).
  `BaseFormField` owns the label, required marker, `aria-describedby` relation and
  inline message for create/edit fields and the merge destination. Submit remains
  available until the user attempts the action; local requirements and normalized
  API `fieldErrors` then share the same surface and clear per field on input.
  Each catalog validates only the fields it renders: documents have no
  description or operational effect. Serializer errors without a field are
  still notified. Permanent seed restrictions still use `BaseControlGate` as
  accessible disabled help.
- Migrations `accounts.0055_project_lifecycle_state` and
  `content.0213/0214_project_lifecycle_states` add the relations and map known
  legacy statuses. `content.0218_project_state_help` adds state descriptions,
  backfills existing project states and seeds **En evolución** after **Activo** as
  a second `operating` meaning. `content.0229_remove_paused_project_state` and
  `accounts.0058_remove_paused_project_status` consolidate the former Pausado
  state, its episodes and compatibility mirror into **Suspendido**; the migration
  preserves caused debt and applies the same future-billing cancellation as a
  suspension. Legacy `archived` remains unclassified and review-required; deploy
  applies migrations, never a session worktree.

### Project-owned document roots and reviewed reconciliation

- Migration `content.0223_project_document_folders` adds the nullable one-to-one
  `DocumentFolder.managed_project`, database checks for managed-root invariants,
  and legacy `DocumentState.show_in_document_manager` metadata. The temporary
  `accounts.0059_project_document_manager_enabled` opt-out is removed by
  `accounts.0061_remove_project_document_manager_enabled`: every canonical
  `Project` belongs to Documentos and Comunicaciones. Lifecycle effects classify
  projects into active (`development`/`operating`) or archived catalog groups;
  they do not hide or archive document records.
- `ProjectDocumentFolderService` is the only owner of automatic root creation and
  synchronization. A `Project` post-save provisions every newly created
  project. Later saves synchronize an existing adopted root but never create a
  missing historical root. Explicit reconciliation is therefore the only bridge
  from legacy data to `managed_project`. Descendants retain normal hierarchy.
- Managed roots cannot be renamed, moved, archived, deleted or reordered through
  REST, MCP or Django admin. On project deletion the nullable ownership link is
  cleared, deliberately preserving the former root and all content as a personal
  hierarchy.
- Production reconciliation is always plan/review/apply and is documented in
  `docs/runbooks/document-manager-production-reconciliation.md`. Planning accepts
  repeatable `--nest-project-root FOLDER_ID:PROJECT_ID` and
  `--assign-client-root FOLDER_ID:PROFILE_ID` directives but performs no writes.
  Applying additionally requires the exact reviewed SHA-256, a verified
  `--backup-reference` and a distinct `--inverse-out` path. The full inverse is
  atomically prepared before entering the write transaction. Apply aborts if the
  projects, lifecycle effects, document types, client identities, folders or
  documents changed, if any decision is pending, or if a conflicting ownership
  relation exists. Planning compares snapshots before and after proposal
  generation, so a concurrent edit cannot be blessed by a later fingerprint.
- Manifest version 4 fingerprints the routing fields of every relevant entity and may
  include `file_document` actions only for folderless collection accounts whose
  project, client, issue state and canonical path are unambiguous. A document in
  another manual tree becomes `document_conflict` and can only be skipped. Apply
  creates/converts project roots first, nests only explicitly mapped historical
  branches under those roots, assigns reviewed client roots, then files approved
  documents. It
  preserves titles/content and records the complete pre-apply snapshot plus
  individual changes.
- Live generated-document filing requires that managed root to exist and never
  provisions it as a side effect. This prevents an account or proposal created
  during the migration window from bypassing the reviewed conversion.
- `GET /api/document-folders/project-readiness/` remains staff-only and derives
  `ready`, `no_projects` or `reconciliation_required` from all projects and their
  managed roots. It is an operational diagnostic, not a sidebar flow.
  Active/archived counts use immutable `operational_effect`; editable state names
  and legacy visibility never control inclusion.
- MCP document tools keep their existing project-id contract. They cannot adopt
  historical roots or mutate the `managed_project` identity, so the canonical
  catalog change does not widen connector permissions.

### Communications are a separate domain with shared infrastructure

The client communications registry lives in the existing `content` Django app
but does not reuse `Document` as its persistence shape. Four models introduced
by migration `content.0210_communications_registry` own threads, ordered messages,
protected document references and append-only date corrections. Migration
`content.0231_communication_message_revisions` adds the fifth model:
`CommunicationMessageRevision` records the supplied old/new values for every
successful draft edit. `communication_service.py` is the only write owner; DRF
function-based views remain thin and staff-only.

The operating model is transport-neutral: `source=manual` means an operator
recorded the fact. `source=platform_email` and the optional one-to-one
`email_log` remain persistence seams, not a product commitment to automatic
delivery. “Respondido” is derived from a non-void reply and is not an additional
mutable database status. Delivered/received messages are corrected or annulled,
never edited. Active outgoing drafts are updated under a row lock; message
fields, attachment replacement, revision creation and thread activity share one
transaction.

The Nuxt surface is `/panel/communications`; its Options-API Pinia store uses
`request_http` (session + CSRF), not `usePlatformApi`. Documents are referenced
by ID and expose reverse usage through
`GET /api/documents/<id>/communications/`.

`communication_query_service.py` is the single read contract for REST and MCP.
It parses scalar legacy parameters plus comma-separated/repeated values, applies
OR inside `status`, `channel`, `direction`, `message_status` and `reply_status`,
and AND across dimensions. Message dimensions share one correlated `Exists`, so
their values must match the same message. `reply_status=unanswered` means a
non-void outgoing sent message has no non-void reply; the factory cut also pins
the thread to `status=open`. `project=none` addresses unscoped threads; `order`
accepts `recent`, `oldest` or `title`. The REST response includes self-excluding
option counts plus project/client navigation counts. Project rows come from the
complete canonical `Project` queryset rather than from thread IDs, carry honest
zero counts and use the shared `project_catalog_bucket`; a selected deleted ID
is the only synthetic unavailable row. The staff-only
`POST /api/communications/threads/tab-counts/` evaluates bounded tab specs
against the full dataset so every strip count remains honest under an active cut.
Text search matches thread title, client, project name, message subject or
message content. Project/client navigation counts include nested thread totals.

The panel URL is canonical for selection, filters, order and the `thread` detail
modal. `CommunicationNavigation` is resizable on landscape widths and moves to
the shared drawer below that breakpoint. `CommunicationFilterPanel` consumes
searchable `BaseFilterDropdown` instances with multi-selection and counts.
Named cuts reuse `SavedFilterTab` with the `communication` view choice; migration
`accounts.0056_add_communication_saved_filter_view` adds only that catalog value.
The six factory definitions live in `communicationFilters.js`; persisted builtin
placeholder rows own only order/visibility, while custom rows own user filters.
Initial seeding moves existing custom rows after the factory positions without
changing their relative order. Reset rebuilds only builtin rows, then renumbers
the preserved custom rows. `BaseFilterTabs` supplies the shared wrapping/compact
selector behavior and always renders a hidden active tab.

`CommunicationThreadTable` switches explicitly through the page-owned
`isPanelStacked` breakpoint: compact profiles render bounded cards with
`overflow-x-hidden`; larger profiles retain `BaseResponsiveTable`. Both
projections render `thread.title` as the only **Asunto** content and leave
`latest_message.content` out of the index.

`CommunicationPanelPreference` stores navigation mode, thread order, page size,
default channel, help visibility and navigation width per account. The admin-only
GET/PATCH/reset endpoints live under `accounts/panel-preferences/communications/`.
`useCommunicationFilters` waits for saved tabs and preferences before its first
list request: URL order wins, followed by a valid saved view, account preference
and `recent`; navigation follows the same explicit-state precedence. The store
serializes overlapping writes, keeps safe defaults on preference failure and
uses the three former localStorage keys only as one-time migration inputs.

`CommunicationSettingsPanel` replaces the list in place while open, protects an
unsaved draft and separates preference reset from factory-tab reset. Page-size
changes restart at page one, width changes remain clamped to 240–400 px and the
workspace uses the preferred channel only for new message forms.

Both parallel `0210` leaves converge through `content.0211_merge_document_states_communications`.

`content.0212_seed_communications_mcp` registers the Communications connector
inactive and tokenless. `content/mcp/communication_tools.py` exposes fourteen
JSON-RPC tools and reuses the same queryset/serializer/service boundary as the
panel. Thread actions cover edit, close/reopen and archive/restore; message
actions cover create/update/delete draft, confirmed send, annulment and audited
date correction. `scope=active|archived|all` and `order=recent|oldest|title`
share the panel query parser. Archive fields stay read-only in the generic MCP
contract so callers must use the guarded lifecycle verbs. `update_message`
preserves draft identity and returns revision history. No MCP tool sends email
or WhatsApp: `mark_message_sent` only records a delivery fact already confirmed
by the operator or another integration. Migration
`content.0239_expand_communications_mcp_parity` refreshes only the connector
description and preserves its credentials, active state and last-use timestamp.

### Authentication: Dual Strategy
- **Panel (`/panel/`)**: Django session + CSRF; middleware `admin-auth.js` checks `/api/auth/check/`; unauthenticated → Django admin login
- **Platform (`/platform/`)**: JWT via SimpleJWT (access + refresh tokens); middleware `platform-auth.js`; platform stores use `composables/usePlatformApi.js` (axios with JWT interceptors)
- Never mix the two HTTP clients across contexts

### Hybrid Rendering (SSR + SPA)
- **SSR**: Home, landing pages, about-us, portfolio, blog (SEO-critical)
- **SPA**: Admin panel (`/panel/**`), proposal client view (`/proposal/**`)
- Configured via `routeRules` in `nuxt.config.ts`
- Pre-rendered routes for static generation in production

### Blog prerender at build time (build:django)
- `npm run build:django` (`frontend/update-django-template.js`) is the single chokepoint for every build — used by `/deploy-and-check`, by the ops toolkit when it consumes a regeneration request (production), and by the `inline` `run_frontend_rebuild` task (local development only).
- Blog post pages are prerendered to static HTML so crawlers and link previews get the full article + per-post `og:`/JSON-LD metadata. The route list is fetched from `/api/blog/sitemap-data/`; each page fetches its post from `/api/blog/<slug>/` (`pages/blog/[slug].vue`).
- **Must prerender against Django on loopback, not the public domain.** Hitting `https://projectapp.co` routes the build's many API requests through nginx, whose `limit_req zone=api` (5 r/s) returns 429 and drops most posts (see error-documentation ERR-015). The build script therefore spins up a throwaway Django server on a free 127.0.0.1 port using `backend/projectapp/settings_build.py` (prod DB + data, HTTPS enforcement off), prerenders against it, and tears it down.
- `settings_build.py` exists **only** for this loopback build server — never serves real traffic. It disables `SECURE_SSL_REDIRECT`/HSTS/secure-cookies that `settings_prod` enforces.
- Gates: `PRERENDER_BLOG=1` enables it; `PRERENDER_API_ORIGIN` overrides the target; `PRERENDER_REQUIRE_BLOG=1` makes a failed prerender a hard build error. With no backend present (CI/dev) the script skips the local server and falls back to the env-provided origin.

### Prerender regeneration request (production)
- The app never builds in production: `projectapp-huey` runs sandboxed with the project tree read-only (writable: `backend/media`, `backend/logs`, `backend/private_media`), so an in-process `nuxi generate` fails with `EROFS`. `settings_prod` pins `FRONTEND_REBUILD_MODE = 'request'`; the base default is `inline` only when `DEBUG`. Unknown values fall back to `request`. `FRONTEND_REBUILD_ENABLED` stays the master switch.
- Every content change that affects a prerendered page calls `schedule_rebuild_after_publish(reason=...)` (blog create/update/delete and scheduled publish, additional-modules catalog, explainer-video switches, public video resources, Partnership Program policy revisions and the COL 60-hour package). In `request` mode it writes `backend/logs/frontend-rebuild-request.json` atomically (temp file in the same directory, `fsync`, `os.replace`, mode 0644): `{"requested_at": ISO-8601 UTC of the first pending request (preserved), "updated_at": ISO-8601 UTC of the latest, "reasons": [deduplicated, latest 20]}`. It never raises; a failed write is logged.
- Consumer contract (ops toolkit): claim the request before reading content (rename it away, or delete it later only if `updated_at` is unchanged) so a request written mid-build survives; run `build:django` + `collectstatic --clear`; on success write `backend/logs/frontend-build-marker.json` as `{"started_at": "<build start>"}` and drop the claimed request; on failure keep it. Any other full build (deploy) should write the marker too.
- `rebuild_needed()` compares `latest_published_change()` with the marker. The periodic `reconcile_frontend_rebuild_request` (02:30) re-requests a regeneration when it is true, covering edits that bypass the views (Django admin, shell, bulk updates). It never builds.
- `inline` mode keeps the old path: `rebuild_frontend_prerender` (Huey, 120 s coalescing delay, `@lock_task('frontend-rebuild')`) and the `frontend_build_failure` staff alert. `run_frontend_rebuild` returns `skipped` in `request` mode, so neither a stale queued task nor production can send that email.

### Current hosting terms versus historical snapshots

- The selectable hosting enum is `quarterly`, `semiannual`, `nine_month`; `monthly` and `annual` constants/maps exist only to render preserved history.
- `normalize_hosting_plan(proposal, data)` is context-sensitive: public/PDF callers preserve closed or inactive proposal JSON, while operational onboarding passes `force_current_terms=True` to create a new 9/6/3-month project snapshot.
- The twelve-month hosting percentage remains only a calculation reference. A nine-month cycle is `effective_monthly_amount × 9`; it is not 75% of an independently rounded annual total at runtime.
- Schema migrations rename `hosting_discount_annual` to `hosting_discount_nine_month`. Data migrations update only current proposal/accounting/platform state, never paid cycles or payments, and guard Wompi-linked work before mutation.
- Write serializers reject new monthly/annual accounting values but allow an unchanged legacy value when editing another field on a historical row.

### Server-owned recurring COP projections

- `RecurringPayment.cop_equivalent` remains persisted for consistent API, export, dashboard and MCP aggregation, but it is `editable=False` and read-only in write serializers.
- `RecurringPayment.save()` derives COP from `price` and `currency`; USD uses the singleton `AccountingSettings.usd_exchange_rate`. `monthly_cop_cost` then divides that canonical charge by the normalized frequency length.
- `AccountingSettings.save()` detects a persisted rate change inside one transaction and bulk-refreshes all recurring equivalents. This is an explicit current-rate policy; no external exchange-rate API is involved.
- Migration `content.0208_recalculate_recurring_cop_equivalent` repairs every existing COP and USD row from its current inputs. Panel, MCP, fake-data and import writers do not accept `cop_equivalent` as an independent input.
- Frontend calculations are previews only. The panel refetch after save remains authoritative and rebuilds both the category sums and the general monthly COP total from the server response.

### Recurring lifecycle contract

- Migration `content.0219_recurring_lifecycle` adds indexed `is_archived`, `archived_at`, `reminders_muted` and `reminders_muted_until` fields. `reminders_effectively_muted` is serialized from stored preference plus today's Bogotá date; an expired dated mute is cleared by the payment-calendar collector.
- `content/services/accounting_recurring_service.py` is the single lifecycle writer. It builds a duplicate form draft, toggles active state, archives/restores, changes reminder mute and applies at most 500 selected ids under `transaction.atomic()` + `select_for_update()`. Missing/conflicting ids are validated before the first write, so a bulk action never partially succeeds.
- REST endpoints live under `/api/accounting/recurring/`: `:id/duplicate-draft/`, `:id/state/`, `:id/archive/`, `:id/restore/`, `:id/reminders/mute/` and `bulk-action/`. The list/export contract accepts `archive_scope=current|archived|all`; current is the default. Hard delete returns 409 until the record is archived.
- Accounting MCP exposes the same six operations (`get_recurring_duplicate_draft`, `set_recurring_active`, `archive_recurring`, `restore_recurring`, `mute_recurring`, `bulk_action_recurring`) through the shared serializers/service. Lifecycle fields are read-only in the generic MCP model contract so callers cannot bypass those invariants.
- The panel uses a PA-102 `menu-start` track in grouped and classic tables, plus `RecurringActionsModal`, `RecurringMuteModal` and `RecurringBulkActionBar`. Every successful lifecycle mutation refetches server metadata; local projections never guess the new total. `countsTowardRecurringBudget()` mirrors the backend gate (`is_active && !is_archived`) for group totals, weights and charts.
- Duplicate is deliberately two-step: GET returns inherited editable inputs and a recalculated `cycle_anchor_date`, then the existing create endpoint writes only after the operator reviews the ordinary form. Reminder cadence, notes, archive state and audit history are never copied.
- This contract manages definitions only. It does not create `ExpenseRecord` or `PocketMovement` rows and has no charge-history relation; adding those requires a separate idempotent period-charge service and ledger transaction design.

### Collection-account linked-income selector

- `CollectionAccountFormModal.vue` keeps the eligible expected/liquid response in memory and derives scope and kind counts client-side; no API parameter or schema field is needed for its starting view.
- `DEFAULT_INCOME_KIND = 'expected'` is reapplied when the modal opens and whenever its selected client changes. There is intentionally no local-storage/session memory.
- The kind predicate reads `IncomeRecord.kind`, never `payment_status`, so expected rows with partial settlements remain visible. The contextual empty action changes kind to `all` first and preserves client scope; it widens scope only if that client has no eligible rows.

### Immutable collection-account PDF boundary

- `collection_account_snapshot_service` owns rendering, validation, storage,
  SHA-256/provenance and canonical reads. `persist_collection_account_pdf`
  refuses drafts, incomplete issuance identity and every replacement attempt.
- Panel, JWT platform and hosting issuance persist the artifact inside the same
  database transaction as the lifecycle transition. Because file storage is not
  transactional, each outer caller retains the storage reference and deletes it
  if commit fails. Preview creation explicitly skips persistence before its
  forced rollback.
- `stored_collection_account_pdf` reads `generated_file` whenever its reference
  exists. A missing physical object is corruption and returns an explicit error;
  it is never silently regenerated. Dynamic rendering remains only for legacy
  issued rows whose field is genuinely empty until the backfill is applied.
- Initial email, resend, accounting download, platform download and generic
  Documents preview all consume those canonical bytes. Deleting an allowed
  cancelled account schedules physical-file removal with `transaction.on_commit`;
  archive/restore never changes the artifact.
- `backfill_collection_account_pdf_snapshots` is dry-run by default. It locks
  each eligible row on apply, prefers the earliest PDF
  `EmailAttachmentSnapshot` associated with that document and records whether
  fallback reconstruction was necessary. Run it only from the deploy context
  after backup/review, never from a session worktree.
- No schema migration is required: the feature reuses `generated_file` and
  `metadata`. Collection-account fields remain deliberately excluded from the
  Documents MCP, whose mutation contract is Markdown-only; existing thread reads
  may still show an account already linked by the panel.

### Client picker catalog and progressive paging

- `GET /api/proposals/client-profiles/search/` accepts `q`, `limit`, `offset`
  and optional `order=name|-name`. It caps each page at 20, sorts case-
  insensitively by the same display-name fallback the serializer renders, and
  uses the profile id as a stable tie-break. Missing/invalid order stays A-Z.
- The response body remains the legacy array. The filtered total is exposed as
  `X-Total-Count`, allowing existing consumers to remain compatible while
  `proposal_clients.searchClients()` derives `hasMore` and `nextOffset`.
- `ClientAutocomplete` keeps one request/selection state and two presentations.
  `floating` is the backward-compatible default and loads `q=''` on focus when
  uncommitted. `catalog` loads while its `active` prop is true, is always visible
  in flow and delegates the shared result markup to
  `ClientAutocompleteResults`. Text input is debounced and generation-guarded;
  scroll-end paging appends de-duplicated rows. Bulk client assignment supplies
  `panel.accounting.bulk-client-name-order`, default `asc`, as the browser-local
  persistence key. Initial and subsequent-page failures have separate retry
  states, and an empty initial catalog offers the same `create-new` event as an
  unmatched filter.

### Content Storage: Structured JSON
- Proposal sections, portfolio works, and blog posts store content as JSON fields
- Each proposal section's `content_json` matches the props schema of its Vue component
- Enables rich, structured content without a full CMS
- Blog supports dual format: structured JSON (preferred) with HTML fallback
- `functional_requirements.groups` has nine base entries because five
  value-added-module catalogs remain stored there for shared data. Its first four
  client-facing entries are ordered `views`, `components`, `features`,
  `cross_cutting_features`; the last id is structurally required and protected
  from whole-group deletion, while its internal content remains editable.

### Proposal presentation and traceability contracts

- `next_steps.content_json` has two public consumers. `steps` and `introMessage` feed the closed kickoff disclosure in `FinalNote`; `ctaMessage`, `primaryCTA`, `secondaryCTA` and `contactMethods` feed the synthetic `ProposalClosing` panel. Do not restore a standalone `next_steps` panel or duplicate these blocks.
- Proposal descriptions may contain limited emphasis. Render them through `useLinkify.linkify`, whose whitelist preserves safe `<b>/<strong>/<i>/<em>/<br>` tags and escapes all other HTML; do not introduce raw `v-html` paths.
- Lead-copy generation is a field-level contract, not a generic style suggestion. `useSellerPrompt` and `_seller_prompt.bold_formatting` must both enumerate the same 14 JSON paths and require one or two short `<b>` fragments per non-empty value; empty optional fields remain empty and Markdown `**` is forbidden.
- Responsive acceptance is based on usable inner width. `FinalNote` switches to two columns at `xl` and keeps each column above 520 px at a 1366 px viewport; investment payment rows allow the label to wrap but apply `shrink-0 whitespace-nowrap tabular-nums` to the amount so the tax suffix remains attached.
- `buildProposalItemLinkOptions()` marks each commercial item as required, optional or ignored from its real group visibility/selection. `buildTechnicalItemCoverage()` compares those ids against technical `linked_item_ids`; the technical editor refuses to emit `save` while required gaps remain.
- Public requirement cards receive `itemRequirementsMap` in detailed and executive modes. A base item is never filtered merely because it has no calculator selection; only uncontracted optional-module requirements are removed.
- The commercial prompt treats `cross_cutting_features` as a contextual starter
  catalog, distinguishes it from project-specific behavior and forbids unsupported
  compliance/performance promises. The technical prompt requires an epic with the
  exact same id and links every retained commercial item through
  `linked_item_ids`; an extra technical-only cross-cutting epic may exist only at
  the end and may not duplicate the commercial card.
- Data migration `content.0222_cross_cutting_features` updates
  `ProposalDefaultConfig` and active draft functional-requirement snapshots only.
  It inserts after `features`, preserves a customized existing group, and moves
  the legacy responsive item with its stable id. Reverse is intentionally a
  no-op so contractual history is never reconstructed destructively.
- Commercial and technical generation prompts preserve scope discipline: requirement lifting, QA and deployment are distinct processes; warranty text comes from contractual context; analytics is never inferred; institutional users/roles/admin are not invented; requirements should normally fit a 1–3 point story and external feeds should model source, ingestion, resource version, health, cache/retention and last-valid-data semantics separately.

### Contract terms are global proposal metadata, not section JSON
- `BusinessProposal.show_contract_terms` is a Boolean visibility flag and defaults to `True`; the public mode additionally requires `language='es'` and an active proposal.
- The legal reader is built from two synthetic frontend panels and `ContractTermsService`, not from a `ProposalSection`. Creation/import/update pass the flag as top-level metadata, leaving AI prompts and the 18-section JSON contract unchanged.
- `ContractTermsOverview` uses the same `max-w-5xl` content column for its introduction and clause index. It owns no proposal identifier or download URL; legal-mode downloads stay centralized in the page-level floating `PdfDownloadButton`.
- `ContractTermsDocument` groups its header, states, preamble and clauses under one `role="document"` paper surface. Border, front sheet, decorative back sheet and shadows use semantic theme tokens; anchors and lazy-loading behavior stay unchanged.
- `GET /api/proposals/<uuid>/contract-terms/` parses the current default contract Markdown into stable `clause-NN` anchors. `GET /api/proposals/<uuid>/contract/draft-pdf/` forces that same default template even if the proposal has custom contract Markdown.
- Both public endpoints use draft masking; the PDF omits the contractor signature image and carries the `BORRADOR` watermark. Responses are `no-store` because the global template can change independently from the proposal.
- **Three versioned contract variants.** `ContractTemplate` stores combined, product and service texts independently. The transactional `contract_template_service` requires validation, etags and MCP confirmation, appends immutable revisions and synchronizes three read-only Document-manager mirrors with PDF and private notes. Product derivation is used only to import the historical text. Existing proposal snapshots never change on a template edit. See `docs/CONTRACT_TEMPLATE_MCP.md`.
- **One template, three presentations.** A negotiated deal closes with the single contract or with two documents (`BusinessProposal.contract_modality` = `single` | `split`, changed only while negotiating through `PATCH contract/modality/`). `content/services/contract_variants.py` is the single registry: `combined` renders `content_markdown`; `product` is derived at runtime by `derive_product_markdown()` (cut at `## CLÁUSULA VIGÉSIMA PRIMERA`, then three anchored replacements for the references into clauses 21–24); `service` renders `service_content_markdown`, seeded by migration `0266` with clauses 21–24 renumbered plus the general clauses the standalone contract needs. Rules for later contract migrations: a patch to clauses 1–20 reaches the product contract by itself; a patch to an anchored paragraph (Cl. 2 Par. 6 c), Cl. 2 Par. 7 h) or the end of Cl. 15) must update `PRODUCT_ADJUSTMENTS`; a patch to clauses 21–24, or to a general clause the service contract repeats, must also patch `service_content_markdown`. `tests/services/test_contract_variants.py` fails when the derivation or the service text drifts.
- **Provider dependency paragraph.** Migration `0267` adds "Parágrafo Décimo — Dependencia de Proveedores Tecnológicos y de Inteligencia Artificial" after Paragraph Nine of Cl. 22 in `content_markdown`, and its service wording after Paragraph Nine of Cl. 5 in `service_content_markdown` (three changes: literal a) says "El servicio"; literal g) ends "el presente contrato" and sends the orderly exit to Cl. 7 Par. 4 instead of Cl. 24 Par. 4; literal h) drops the reference to Cl. 20). The product contract, cut before Cl. 21, does not carry it. Each insertion is anchored on the end of Paragraph Nine plus the next clause's separator, the forward skips a text that already has the heading, and the reverse removes exactly the inserted block (`tests/test_migration_provider_dependency_paragraph.py`).
- Every consumer of "the contract" resolves the documents of the active modality: generation and regeneration (`_sync_active_contracts`, `regenerate_contract_pdfs`), downloads/Markdown copy (`?variant=`; `variant_required` / `inactive_variant`), composer doc refs, the legacy send, formalization keys (`contract`, `contract_product`, `contract_service`; `modality_mismatch`, fingerprint v3 includes the modality) and platform sync. `contract_params` are merged over the saved values on every save, and each document keeps its own `*_contract_source` / `*_custom_contract_markdown`.

### API Proxy in Development
- Nuxt dev server proxies `/api`, `/admin`, `/static`, `/media` to Django at `127.0.0.1:8000`
- Configured in `nuxt.config.ts` → `nitro.devProxy`

### Production: Django Serves Everything
- Nuxt builds to `backend/static/frontend/` via `npm run build:django`
- Django's `serve_nuxt` catch-all view serves pre-rendered pages
- Assets served via `STATIC_URL` backed by Nginx
- CDN URL configurable via `NUXT_APP_CDN_URL`

---

## 5. Design Patterns

### Backend Patterns

- **Function-based views** (`@api_view`) — all DRF views are FBV, not class-based
- **Service layer** — business logic in `content/services/` (47 modules: ProposalService, ProposalEmailService, ProposalPdfService, ProposalStageTracker, ContractPdfService, EmailTemplateRegistry, PdfUtils, DocumentPdfService, MarkdownParser, CollectionAccountService, CollectionAccountPdfService, TechnicalDocumentPdf, TechnicalDocumentFilter, DiagnosticService, DiagnosticEmailService, DiagnosticPdfService, DiagnosticDocumentsService, AccountingService, AccountingExportService, AccountingEmailService, AccountingCardReminderService, plus the `content/mcp/` tool package) and in `accounts/services/` (delivery_workflow, delivery_documents, delivery_access, archive, client_flow_notifications, credential_cipher, hosting_billing, image_utils, impersonation, notifications, onboarding, password_reset, payment_history, payment_notifications, project_access, project_phases, proposal_client_service, proposal_platform_onboarding, technical_resources_sync, tokens, verification, wompi). Services are class-based with `@classmethod` static methods (matching `ProposalEmailService`), or function modules for stateless flows. `proposal_client_service` is the silent variant of `accounts/services/onboarding.create_client` — same User+UserProfile shape but **never sends invitation emails**, so the proposal admin panel can create/reuse clients without triggering platform onboarding.
- **Public proposal tracking** — document retrieval and commercial evidence are separate boundaries. `proposal_tracking_service.py` is the only writer for qualified proposal heartbeats; `proposal_tracking.py` validates the anonymous payload before any row changes. Drafts and staff previews return `skipped`.
- **Model layer** — thin models with properties (`is_expired`, `days_remaining`, `public_url`)
- **Huey tasks** — async operations: reminders, expiration, engagement-based emails, project-stage deadline scans, hosting recurring billing (`accounts/tasks.py::auto_charge_due_subscriptions` — daily 06:00 UTC, charges due hosting payments with the subscription's stored Wompi payment source)
- **Custom admin site** — `content/admin.py` with custom `AdminSite` class; `accounts/admin.py` registers `ProjectAdmin` for project metadata and product URLs. Environment credentials are intentionally writable only through the dedicated secure detail.
- **Management commands** — fake data generation for development/testing
- **Email template registry** — centralized email content management with admin-editable overrides
- **Fernet encryption** — `accounts/services/credential_cipher.py`; generic `encrypt_secret`/`decrypt_secret` plus backward-compatible password wrappers use `PROJECT_ACCESS_CIPHER_KEY` or a private key file; the cipher instance is cached with `@lru_cache`
- **Project access boundary** — `accounts/services/project_access.py` owns environment fields, note encryption and conflict-safe legacy classification. `accounts/project_access_api.py` owns shared response contracts and `no-store`; thin FBVs select session/CSRF or JWT permissions. General serializers never deserialize a project-access password, and MCP excludes the complete operational detail.
- **Bogotá time helpers** (`content/utils.py`) — `now_bogota()`, `today_bogota()`, `to_bogota_date(dt)`, `format_bogota_date(d)` (accepts both `date` and `datetime`), `format_bogota_datetime(dt)`. Use these for any day-level arithmetic instead of `date.today()` (UTC). Bogotá is fixed UTC-5 with no DST.
- **Internal-only fields gated by `is_admin`** — when a model is internal-only (e.g., `ProposalProjectStage`), expose it via `SerializerMethodField` returning `[]` for non-admin context, never `read_only=True` model nesting. Precedent: `ProposalDetailSerializer.get_project_stages`.
- **Gateway baseline history for every outbound message** — client, internal and
  security traffic gets a primary `EmailLog` row at the transport boundary.
  Domain-specific `_log_email` calls enrich that row through the shared delivery
  trace instead of creating a duplicate.
- **Global accounting presentation preferences** — `AccountingSettings` owns the collection-account view (`grouped`/`classic`) and one grouping criterion (`client`/`project`). They travel through the existing settings serializer/API and audit labels; migration `content.0213` defaults existing installations to grouped-by-client without changing collection-account rows.
- **Generated-document paths are keyed, not name-matched** —
  `generated_document_filing_service` builds each level from a stable nullable
  `DocumentFolder.system_key`, then reconciles parent, name, owner and archive
  flags inside a transaction. Human-readable project/client names may change;
  identity and concurrency safety do not depend on them.
- **One physical root per project** — project-scoped generated paths start at
  `ensure_project_folder(project)`. Their Cuentas de cobro and Propuestas keys
  are the same keys provisioned by the root template; legacy generated category
  nodes are reparented under that root and empty `Proyectos/{project}` wrappers
  are removed. The human path still includes “Proyectos” because that is the
  sidebar section, not a stored duplicate container.
- **One render, one retained proposal version** — proposal send/resend/multi-send
  calls `proposal_snapshot_service` before SMTP. It locks source proposals,
  allocates `source_version`, renders all PDFs before writing any Document,
  stores a SHA-256 plus `generated_file`, and passes those in-memory bytes to
  `ProposalEmailService`. A generated file, rather than the nullable source FK,
  is the immutable marker so deleting a proposal cannot make its archive editable.
- **One render, one retained collection account** — issuance stores the exact
  generated bytes and hash before delivery. Every subsequent reader delegates to
  `collection_account_snapshot_service`; accounting data is not projected again
  through a later renderer. Corrections cross a new lifecycle boundary through
  cancel + reissue rather than file replacement.
- **Generated branches are server-owned** — REST serializers/views, folder
  endpoints and the Documents MCP reject manual targets or structural mutations
  with an explicit conflict. Generated-folder documents follow the same visible
  date order as every other folder; collection accounts expose a derived
  lifecycle/email state instead of workflow episodes.
- **Document entity navigation is aggregation-only** —
  `document_navigation_service` groups the canonical direct project/client foreign
  keys of every folder and document in a constant query set. Counting each row once
  naturally includes descendants without recursive queries. The response keeps
  active/archived and project/client unassigned buckets separate; the panel's own
  folder tree stays an independent structural axis.
- **Thread membership is a protected one-to-one relation** —
  `DocumentThreadItem.document` uses `PROTECT` and a unique relation rather than
  an unconstrained self-M2M. `document_thread_service` locks both selected
  documents and existing memberships inside one transaction, preserves retained
  item identity during edits, and dissolves the container when an update leaves
  one member. Day-level ordering uses `issue_date` or `created_at` converted to
  `America/Bogota`, then `position` as a stable tie-breaker.
- **Thread API payloads are bounded** — document list/detail queries select the
  membership/thread and annotate the member count. Candidate search is paginated,
  limits text input, searches title/folder/client/project, defaults to active
  documents and returns a conflict reason for rows owned by another thread.
  `DocumentThread` and `DocumentThreadItem` are classified in
  `content/mcp/contracts.py` with `position` as the single deliberate exclusion:
  it is derived from the chronology, so callers send dates and the server keeps
  the order stable.
- **MCP edits membership incrementally** — the panel PATCH replaces the whole
  member list and dissolves the thread at one member, which is right for a user
  who sees every row while editing and wrong for a caller rebuilding that list
  from memory. `edit_document_thread_members` expresses the change as
  `link`/`unlink`, refuses to fall below two members and delegates to the same
  replacement primitive, so dissolving stays an explicit, separate decision.
  Linking is restricted to active markdown documents; reading and unlinking
  accept any member, because a panel-built thread may hold an archived document
  or a collection account.
- **Backfill deployment order** — apply schema migrations first, preview with
  `python manage.py backfill_collection_account_filing`, review its paths, then
  run the same command with `--apply`. It only considers folderless collection
  accounts, preserves manual classification and skips missing issue dates.
  Project-linked rows without a managed root are also skipped and must go
  through `reconcile_project_folders` so the backfill cannot bypass the reviewed
  PA-108 adoption. Never run either migrations or this data-writing command from
  a session worktree.
- **Reviewed reconciliation v5** — `--assign-document-project D:P` is a
  plan-only, repeatable directive for audited loose documents. Planning rejects
  missing IDs, placed/already-linked rows and mismatched clients. Application
  requires the approved project-root action, unchanged database fingerprint,
  exact manifest hash, verified backup and an inverse artifact. It assigns
  project/client and either files generated content through
  `ensure_generated_folder_path` or places ordinary content at the managed root.

### Frontend Patterns

- **Pinia Options API** — all stores use Options API (state, getters, actions), not Composition API
- **Shared entity navigator** — `EntityNavigationModeSwitch` is the single
  Project/Client segmented control used by Communications and Documents.
  `document_navigation.js` owns the persisted preference plus aggregate facets;
  `documents.js` continues to own transient list filters and
  `document_folders.js` continues to own the independent structural hierarchy.
- **Thread workspace owns asynchronous freshness** — `document_threads.js`
  keeps separate request generations for the current thread and candidates;
  `DocumentThreadModal` also guards initialization/detail selection, and
  `PdfPreviewPane` ignores probes that finish after a newer source. Closing or
  switching documents therefore cannot repaint the modal with stale data.
- **Reusable PDF surface** — `PdfPreviewPane.vue` owns loading, availability and
  iframe/error states. `PdfPreviewModal.vue` composes it with an explicit import
  so both Nuxt auto-registration and isolated Jest mounts resolve the same
  component contract.
- **Document-sized preview surfaces** — the edit page centers inline Markdown
  and generated-PDF panels at `max-w-4xl`, bounds their height to the viewport
  and scrolls long content internally. The contained full-preview mode limits
  rendered Markdown to `max-w-3xl`; other modal consumers keep their prior
  full-width default.
- **Location breadcrumbs navigate structure** — the document detail serializer
  returns the current folder id/name and `document_folders.js::ancestorsOf`
  resolves the hierarchy already loaded by the editor. Root, `Sin carpeta` and
  every ancestor are localized links to `/panel/documents?folder=...`; archived
  documents preserve `scope=archived` in every target.
- **Two independent archive axes in Documents** — the visit-local project
  lifecycle toggle defaults off and only expands the project catalog; hiding a
  selected non-active project resets that filter to All. The existing
  `archiveScope` toggle stays global to document/folder content, keeps its URL
  contract and is rendered beside Own folders.
- **Brief action tooltips stay horizontal** — `BaseTooltip.contentClass` keeps
  long explanatory hints wrapping by default, while `BaseActionButton` opts its
  short catalog label into `whitespace-nowrap`; the floating positioner still
  clamps the bounded bubble to the viewport.
- **Disabled-control contract** — pass `disabledReason` for semantic locks and
  `loading` for transient work. A form field the operator still has to fill is
  not a disabled-control case: keep submit available and let `BaseFormField`
  show the requirement beside its field after the attempt (see the form
  contract above). If the operator can satisfy a prerequisite that no field
  owns, wrap the control in `BaseControlGate` with the complete reasons array so
  the same explanation is visible, keyboard/touch reachable and linked by
  `aria-describedby`. `frontend/scripts/check-disabled-controls.mjs --strict`
  scans panel pages and reachable shared components in CI; do not suppress it
  unless equivalent adjacent copy owns the explanation.
- **Pinia in-place mutation** — store helpers that update nested arrays must mutate in place by index (`this.currentProposal.sections[idx] = response.data`), never spread + reassign the parent. Components reading via `computed(() => store.currentProposal)` don't reliably pick up the spread+reassign combination but DO pick up in-place index assignments. See `_mergeProjectStage` / `updateSection` / `applySync` / `reorderSections` in `frontend/stores/proposals.js`.
- **One responsive DOM branch** — use a viewport composable for structural swaps (`v-if` drawer/cards vs table/two-zone layout) and Tailwind for local reflow. Never render desktop and compact action controls simultaneously behind CSS; duplicated controls confuse focus order, accessible names and E2E selectors.
- **Indicator-card contract** — use `BaseIndicatorCard` for label/value/support
  KPI surfaces. Keep `stacked` when support needs more than one visible line; use
  `compact-horizontal` when identity, value/action and at most one bounded support
  line fit the short card. Sibling groups that promise equal card sizes must use
  the same grid columns. Always supply consistent help and an explicit action;
  group lifecycle and operational questions separately, preserve catalog order,
  and use two drawer-backed summaries when the complete card set would push the
  first result below the initial compact viewport.
- **Touch parity** — row actions use a 44 px minimum target and bottom action drawer; any drag/hover behavior must have an explicit click path. Client proposal/diagnostic reassignment and document folder operations are the reference implementations.
- **Action tooltip/accessibility split** — `BaseActionButton` is the sole tooltip
  owner for an icon-only panel action. Its visual copy defaults to the short
  action-catalog label (for example, **Acciones**), while `label` remains the
  contextual `aria-label` (for example, **Acciones de Contrato**). It passes
  `nativeTitle=false` to `BaseButton`, which filters the fallthrough `title`
  attribute without dropping `aria-*`, `data-*` or link attributes. Do not add a
  second `title` to a consumer; use the explicit `tooltip` prop only when the
  short visual copy genuinely differs from the catalog.
- **Leading kebab control track** — tables with a single three-dot menu use
  `rowActionsLayout="menu-start"`: selection remains first when present, then a
  fixed 56 px actions track with an empty visual header, then identity/content.
  The control cell stops row-navigation clicks but leaves touch/pointer movement
  unhandled so the table wrapper can still pan horizontally. Loose icon rows are
  a separate migration decision and remain `inline-end` until consolidated
  (accounting already is). With a responsive policy the data headers take
  `--col-w-landscape|desktop` from `profileWidthVars` and the table switches to
  auto layout below 1024 px, so hidden columns never keep a share.
- **Measured overflow, intrinsic containment and table widths** — use
  `BaseOverflowText` for one clipped-only floating `BaseTooltip` plus in-place
  touch disclosure; consumer classes may style typography but must not override
  its display/clamp state. The primitive remeasures after
  `document.fonts.ready`. Floating tooltips
  teleport to `body`, flip/clamp to the viewport and update on scroll/resize.
  `BaseActionButton` consumes the same primitive and suppresses
  `BaseButton.nativeTitle` to avoid duplicate notices.
  `frontend/utils/tableLayout.js` assigns every value `wrap`, `truncate` or
  `atomic`: user/API strings default to `min-w-0` + bounded width +
  `overflow-wrap:anywhere`, truncation requires another full-value path, and only
  bounded money/date/number fields stay nowrap. `BaseResponsiveTable` and
  `BaseExploratoryList` apply that policy to table, grouped-detail and card
  representations. Resizable tables declare `columnWidth` for every track and a
  stable `columnWidthsKey`, then delegate pointer/keyboard/reset behavior to
  `BaseResizeHandle` and allocation/persistence to `useResizableTableColumns`.
  Fixed tracks never donate; ordered flexible tracks reach their minima before
  internal table scroll. Documentos keeps its content-backed Título range at
  240–520 px (320 px default); the 520 px cap covers the current 56-character
  production boundary with cell padding and safety.
- **Composables** — 70 composables for shared logic (`useExpirationTimer`, `useProposalNavigation`, `useProposalTracking`, `useSectionAnimations`, `usePlatformApi`, `usePlatformSidebar`, `usePlatformTheme`, `useMarkdownPreview`, `usePlatformCustomTheme`, `useTechnicalPrompt`, `useSellerPrompt`, `usePlatformIncludeArchived`, `useFreeResources`, `useProposalFilters`, `useAccountingFilters`, `useResizableTableColumns`, `usePanelViewportProfile`, etc.)
- **Component architecture** — 377 `.vue` components (387 files) under `frontend/components/`; admin-only proposal components live under `components/BusinessProposal/admin/` (e.g., `ProjectScheduleEditor.vue`, `ProposalEmailsTab.vue`, `ProposalDocumentsTab.vue`); quick-access micro-components under `components/platform/access/` (`CopyField.vue`, `UrlRow.vue`)
- **GSAP animations** — horizontal scroll with ScrollTrigger for proposal client view, reveal animations for marketing pages
- **Layouts** — `default.vue` (public pages with navbar), `admin.vue` (admin panel with sidebar), `platform.vue` (platform with sidebar + theme)
- **Middleware** — `admin-auth.js` route guard for `/panel/**` routes, `platform-auth.js` route guard for `/platform/**` routes
- **Panel responsive contract** — import breakpoints/media/reference devices
  from `frontend/config/responsive.js`; use the `panel-*` Tailwind screens and
  shared base primitives instead of local `window.innerWidth` thresholds.
  Acceptance runs at 412×915, 835×1195, 1195×835, 1440×900 and 2560×1440;
  general content is capped at 1400 px and touch actions expose at least 44 px targets.
  Full decisions and the adoption inventory are in
  `docs/RESPONSIVE_STANDARD.md`.
- **Accounting responsive acceptance** — the twelve accounting routes use
  business-declared table/KPI priorities rather than positional hiding. The
  Pocket route is the structural exception below `PANEL_BREAKPOINTS.portrait`:
  `useIsMobile` renders exactly one `PocketMovementCards` branch with concept,
  signed amount and labelled facts, while the shared priority table returns at
  640 px. From landscape up, Pocket uses the shared proportional column layout:
  spare width is distributed across the six existing data columns instead of
  being reserved for Concepto. Both branches reuse `PocketMovementRowActionsButton` and
  `PocketMovementActionsModal`; Incomes and Collection Accounts use the same
  `menu-start` contract in classic and grouped modes. `BaseBadge` owns atomic
  direction/link/status text. `withRunningBalance` remains filter-first, so cards
  say **Acumulado filtrado** when filters are active while the headline balance
  continues to describe the complete ledger. The
  executable representative checks live in
  `frontend/e2e/admin/admin-accounting-pocket-recurring.spec.js`; the complete
  repeatable 60-cell route/viewport matrix and long-modal scenarios are in
  `docs/ACCOUNTING_RESPONSIVE_TEST_SCRIPT.md`.
- **Collection-account aggregation** — keep grouping, ordering and money/status
  semantics in `frontend/utils/collectionAccounts.js`; pages provide rows and
  controls, while `IncomeGroupedTable` and `AccountingGroupSummaryBand` own the
  shared visual contract. Do not duplicate overdue or amount rules in templates.
  `useCollectionAccountsViewPreferences` treats both settings as one save unit and
  rolls back an optimistic change on API failure.

---

## 6. Testing Strategy

### Backend (pytest)

- Location: `backend/content/tests/`, `backend/accounts/tests/`, `backend/tests/`
- Structure: `models/`, `serializers/`, `views/`, `services/`, `tasks/`, `utils/`, `management/`
- Test files: **255 total** (content 184, accounts 67, root/project 4)
- Fixtures: `conftest.py` at root and `content/tests/conftest.py` (provides `proposal`, `accepted_proposal`, `admin_user`, `admin_client`, etc.)
- Coverage: custom terminal report with per-file bars and Top-N focus
- Coverage floor: CI enforces `--cov-fail-under=92.5` on the full-suite run (ci.yml); local slices keep using `--no-cov`, unaffected. Raise the floor as coverage grows, never lower it.
- Config: `backend/pytest.ini`
- Run: `cd backend && source venv/bin/activate && pytest path/to/test_file.py -v --no-cov` (the venv lives at `backend/venv`, not repo-root `.venv`)

### Frontend Unit (Jest)

- Location: `frontend/test/`
- Structure: `components/`, `composables/`, `stores/` (incl. services), `utils/`
- Test files: **368 total** (267 `.test.js` + 101 `.spec.js`)
- Config: `frontend/jest.config.cjs`
- Coverage floors: enforced by the ci.yml "Enforce frontend coverage floors" step (statements ≥85%, branches ≥81% over `coverage-summary.json`) — NOT via jest `coverageThreshold`, because the CI jest step swallows exit codes with `|| true`.
- Run: `npm test -- test/<specific_file>.test.js`

### Frontend E2E (Playwright)

- Location: `frontend/e2e/`
- Structure: `admin/`, `auth/`, `blog/`, `layout/`, `platform/`, `proposal/`, `public/`, `visual/`
- Spec files: **216 total**
- Flow definitions: one source shard per flow in `frontend/e2e/flows/*.json` (must be updated for every new flow)
- Flow tags and `docs/USER_FLOW_MAP.md` are generated from shards/docs with `python3 scripts/generate_flow_registry.py --repo-root .`; never edit either aggregate by hand
- Config: `frontend/playwright.config.js`
- Helpers: `frontend/e2e/helpers/`
- Run: `npx playwright test e2e/<specific_file>.spec.js` (max 2 files per invocation)
- Reuse running dev server: `E2E_REUSE_SERVER=1 npx playwright test ...`
- Readiness SPA: después de `domcontentloaded`, usar
  `e2e/helpers/navigation.js::waitForNuxtApp` y esperar el control propio de la
  vista; una URL resuelta con `#__nuxt` vacío todavía no está lista.
- `global-setup.js` calienta las rutas privadas críticas con URLs localizadas y
  autenticación simulada; si una de ellas no monta, el setup falla en vez de
  trasladar la compilación fría al primer escenario.
- `BaseResponsiveTable` puede conservar varias representaciones del mismo
  `data-testid`; las interacciones E2E deben seleccionar la variante visible con
  `.filter({ visible: true })`.

### Quality Gate

- Script: `scripts/test_quality_gate.py`
- Analyzers: `scripts/quality/` (backend_analyzer, frontend_analyzer, e2e_analyzer, etc.)
- CI: Runs after all test suites pass
- Command: `python3 scripts/test_quality_gate.py --repo-root . --external-lint run --semantic-rules strict --verbose`

---

## 7. CI/CD Pipeline

GitHub Actions workflow (`.github/workflows/ci.yml`):

| Job | Runner | Description |
|-----|--------|-------------|
| `backend-tests` | ubuntu-latest | Python 3.12, pytest with SQLite |
| `frontend-unit-tests` | ubuntu-latest | Node 22, Jest |
| `frontend-e2e-tests` | ubuntu-latest × 5 shards | Node 22, Playwright chromium |
| `merge-e2e-reports` | ubuntu-latest | Merges Playwright blob reports into HTML |
| `test-quality-gate` | ubuntu-latest | Quality analysis after all tests pass |

Triggers: Push/PR to `main`/`master`. Concurrency group cancels in-progress runs.

---

## 8. Project Structure

```
projectapp/
├── backend/
│   ├── accounts/               # Platform app (auth, onboarding, projects, contractual delivery reviews, bug reports, changes, deliverables, notifications, payments, collection accounts, quick-access)
│   │   ├── models.py            # Modelos de cuentas/proyectos, jerarquía contractual y evidencia, recursos, bugs, cambios y finanzas
│   │   ├── admin.py             # ProjectAdmin — project metadata + product URLs; no credential writes
│   │   ├── services/            # delivery_workflow/documents/access, technical_resources_sync y servicios existentes de cuentas/hosting
│   │   ├── management/commands/ # 6 commands (create_platform_admin, seed_demo_clients, seed_platform_data, seed_mihuella, …)
│   │   ├── document_views.py    # Client document portal (list/retrieve/pdf/sign) + email OTP verify (request/confirm)
│   │   ├── tests/               # 67 test files
│   │   └── urls.py              # 94 URL patterns
│   ├── content/                 # Main Django app
│   │   ├── models/              # 56 model files (business_proposal, proposal_section, blog, portfolio, contact, document, email, diagnostic, accounting_base/income_record/expense_record/credit_card/credit_card_statement/…, task, mcp_connector, mcp_request_log, linkedin_token, etc.)
│   │   ├── serializers/         # DRF serializers (proposal + proposal_tracking, blog, portfolio, contact, proposal_clients, diagnostic, accounting, document, mcp)
│   │   ├── views/               # 19 FBV modules (proposal is dominant; blog, portfolio, diagnostic, diagnostic_template, accounting, accounting_export, document*, email_templates, standalone_email, task, mcp_blog, contact, proposal_clients)
│   │   ├── mcp/                 # MCP protocol, actor, field contracts + nine module catalogs (including communications and LinkedIn)
│   │   ├── services/            # 30 service/support modules (proposal_*, contract_pdf_service, document_pdf_service, markdown_parser, linkedin_service, collection_account*, technical_document*, document_type_*, diagnostic_* (service/email/pdf/documents), accounting_* (service/export/email/card_reminder))
│   │   ├── tasks.py             # Huey async tasks (incl. durable first-view retry/reconciliation, stage deadlines and card reminders)
│   │   ├── templates/emails/    # 73 content email templates (37 HTML + 36 TXT)
│   │   ├── migrations/          # 163 migrations (latest: 0164_pocket_draws_to_company_ledger.py)
│   │   ├── management/commands/ # 21 management commands
│   │   ├── tests/               # 184 test files (models, serializers, views, services, tasks, utils)
│   │   └── urls.py              # 284 URL patterns
│   ├── projectapp/              # Django project (settings, urls, wsgi, views, 1 test file)
│   ├── tests/                   # Root-level tests (test_document_pdf_service.py, test_markdown_parser.py)
│   ├── static/                  # Static files (Nuxt build output in prod)
│   └── media/                   # User uploads
├── frontend/
│   ├── pages/                   # Nuxt file-based routing (114 pages)
│   │   ├── panel/               # Admin pages (proposals, diagnostics, blog, portfolio, clients, documents, admins, tasks, accounting/*, mcps, defaults, styleguide, views). Proposal edit page has Cronograma tab; `/panel/tasks` is the internal Kanban board; `/panel/accounting/*` and `/panel/mcps` are superuser-gated.
│   │   ├── platform/            # Platform pages (login/verify/complete-profile, projects/* (delivery reviews), bugs, changes, deliverables, collection-accounts, data-model, payments, notifications, clients, profile, documents — client document-signing portal)
│   │   ├── blog/                # Blog listing + detail
│   │   ├── portfolio-works/     # Portfolio listing + detail
│   │   └── proposal/            # Client proposal view
│   ├── components/              # Vue components (299 .vue files)
│   │   ├── BusinessProposal/    # 50 proposal component/source files. Admin-only under `admin/` (incl. `ProjectScheduleEditor.vue`)
│   │   ├── platform/access/     # CopyField.vue, UrlRow.vue — quick-access micro-components
│   │   └── Tasks/               # TaskCard.vue, TaskColumn.vue (vuedraggable), TaskFormModal.vue — internal Kanban board
│   ├── stores/                  # Pinia Options-API stores, including documents, document_folders and the administrable document_states workflow catalog; platform stores remain isolated behind usePlatformApi
│   ├── composables/             # 59 composables (incl. useStageStatus.js)
│   ├── e2e/                     # Playwright E2E tests (216 spec files)
│   ├── test/                    # Jest unit tests (368 test files)
│   ├── layouts/                 # default.vue, admin.vue, platform.vue
│   ├── middleware/              # admin-auth.js, platform-auth.js
│   ├── plugins/                 # 6 plugins (analytics, cal-booking-tracker, forget-visited-locale, gsap, language-sync, panel-pwa)
│   ├── locales/                 # i18n translation files
│   └── i18n/                    # i18n config
├── docs/                        # Documentation and standards
├── scripts/                     # Quality gate, nginx, systemd configs
└── tasks/                       # Task planning and active context
```

---

## 9. Technical Constraints

0. **Panel action icon catalog** — operational glyphs under `/panel/**` use `@heroicons/vue/24/outline` through the shared action catalog. Interactive consumers must not embed action SVG paths or emojis; icon-only controls use the shared action button so accessible naming, tooltip behavior and the coarse-pointer 44 px target stay aligned.
1. **Dual auth** — `content`/`panel` uses session/CSRF; `accounts`/`platform` uses JWT (SimpleJWT); never mix the two HTTP clients (`request_http` vs `usePlatformApi`)
2. **Two Django apps** — `content` (proposals, blog, portfolio, documents, contracts) + `accounts` (platform users, projects, deliverables, data models, quick-access)
3. **GoDaddy SMTP** — email delivery limited by provider (port 465 SSL only)
4. **Redis required** — for Huey task queue (even if immediate mode in dev)
5. **Nuxt builds to Django static** — production frontend is pre-rendered and served by Django, not a separate server
6. **Large service files** — `proposal_service.py`, `proposal_pdf_service.py`, `proposal_email_service.py`, and `pdf_utils.py` remain large and would benefit from further splitting
7. **Bogotá timezone for day-level arithmetic** — Django's `TIME_ZONE='UTC'` means `date.today()` returns UTC date. For day-level logic (e.g., the daily Huey task computing "is the stage overdue today?") always use `today_bogota()` from `content/utils.py`. Bogotá is fixed UTC-5 with no DST so the offset is stable year-round.
8. **Huey cron schedule is in UTC** — `crontab(hour='13', minute='30')` means 13:30 UTC = 08:30 Bogotá. Document the offset in a comment above any periodic task that's meant to land in the team inbox at a specific local time.
9. **Project access cipher key required** — use `PROJECT_ACCESS_CIPHER_KEY` or the private file described in `docs/secure-links.md`; it encrypts environment passwords, project notes and secure links. Restore the original key when encrypted data exists. Never rotate it without a data re-encryption procedure.
10. **Modal search results use the shared floating layer** — searchable listboxes
    inside `BaseModal` render through `BaseFloatingListbox`; consumers must pass
    their anchor and owner elements instead of positioning a results panel inside
    a clipped container. The primitive owns viewport clamping, above/below
    placement, outside-click and Escape behavior, list scrolling and modal focus
    containment.
11. **Panel flows never use browser-native dialogs** — confirmation and text input
    stay inside application-owned modal primitives; errors remain inline or in the
    panel notification system. The static guard is mandatory in CI.
12. **Deleted observations are recoverable but inactive** — every active queryset,
    count and prefetched episode filters `deleted_at IS NULL`; restoration must pass
    state compatibility in the same transaction before clearing the tombstone.
13. **Proposal email-message contract** — `BusinessProposal.email_intro` is the
    single persisted source. JSON artifacts use
    `_meta.optional_metadata.email_intro`, while REST/MCP payloads use the flat
    `email_intro` field. `ProposalService` validates trimmed content before
    snapshots, state transitions or timer changes for send, resend, bulk resend
    and multi-send. Email templates render plain text only; the initial message
    belongs after resolved template `body` and before payment/timeline blocks.
    No model change or data backfill is required for this contract.


## Implementación de formalización

Servicios: `formalization_content`, `formalization_pdf` y `proposal_formalization_service`; vistas FBV y serializers separados. El adaptador PDF usa el parámetro interno `formal` de los generadores públicos. La selección y los importes provienen de la proyección curada; no se recalculan en el renderer. El índice formal admite títulos envueltos y varias páginas con destinos corregidos; los identificadores con guiones bajos no se interpretan como cursiva. Modelos `ProposalFormalization` y `ProposalFormalizationFile` (migración 0249), archivos en storage `private`. Plantilla administrable `proposal_formalization`; gateway de correo y snapshots compartidos. Máximo 18 MB de adjuntos por preparación, 20 secciones adicionales y 10 destinatarios entre Para/CC. `cleanup_proposal_formalizations` corre diariamente a las 04:25. Los tests usan settings_test, almacenamiento temporal y correo local; nunca ejecutar migraciones ni envíos reales desde el worktree.

### Marca de Linktrees (2026-09-21)

La apariencia se persiste en `Linktree`: cinco colores hexadecimales, `font_family`
y `logo` independiente de `avatar` (migración 0250). `LinktreeCard` comparte el
render entre editor y URL pública mediante variables CSS locales. Google Fonts
CSS2 carga sólo la familia seleccionada con `display=swap`; el editor verifica
familias nuevas por nombre contra Google antes de seleccionarlas. Sin conexión
se conserva la familia elegida y el navegador usa su fallback. Logos JPG/PNG/WebP
hasta 5 MB se validan por contenido en el endpoint staff POST/DELETE `logo/`.

### Biblioteca de marca por proyecto (2026-09-21)

`Linktree.project` es una relación opcional con `accounts.Project` (`SET_NULL`):
un proyecto admite varios Linktrees y cada Linktree pertenece como máximo a uno.
El contrato público no expone esa relación; el panel y MCP pueden asignarla o
quitarla con `project: null`. La URL pública y los QR siguen vigentes.
`ProjectBrandAsset` guarda archivos en el storage `private` con categoría y nombre;
no retorna URLs MEDIA. GET/POST `projects/<id>/brand/` lista/sube y GET/DELETE
`projects/<id>/brand/<asset_id>/` descarga/elimina bajo IsAdminUser. Se valida
extensión, contenido no vacío, categoría y límite de 25 MB. Todos los archivos
son descargas `attachment`, `application/octet-stream`, `nosniff` y `no-store`,
sin renderizar SVG, HTML ni contenido activo en el panel. Al borrar recursos
(o el proyecto) el archivo se elimina tras commit. Migración aditiva 0251.
Acceso desde Marca y recursos en tabla/Acciones compactas. Biblioteca exclusiva
del panel; no comparte documentos automáticamente con clientes o Linktrees.

El generador `create_fake_auxiliary` crea recursos Markdown privados de ejemplo
por proyecto (branding, manual y sistema de diseño), conservando los archivos
al repetir la generación. Incluye Linktrees asignados y sin proyecto. El reset
de desarrollo elimina también la biblioteca; nunca ejecutar estos comandos
contra producción. La validación se realiza exclusivamente con settings_test.

### Comunicaciones: filing e IDs (2026-09-25)

Migración aditiva `content.0258_communication_folders`: hilos existentes quedan con `folder=NULL`. REST expone `GET/POST communications/folders/`, `PATCH/DELETE communications/folders/:id/`; hilos aceptan `folder` y publican `folder_id/folder_name`. MCP incorpora list/create/update/delete_folder y `folder_id` en create/update_thread. Sólo cambiar carpeta está permitido en hilos cerrados. Contexto de carpeta inmutable; padre compatible, sin ciclos; no hay archivado de carpetas. Cambiar propietario de proyecto desasocia las carpetas históricas del proyecto y retira la ubicación de sus hilos sin cambiar el cliente original.

`record_id_search` interpreta `#123` como PK exacto y `123` como unión PK/texto; respeta permisos y demás filtros. El modal usa su propio scroll y respeta reduced-motion. `BaseCollapse` conserva el estado del formulario mientras lo deja fuera del tab order al plegar. No cambia el contenido público ni los PDF.


## P4 — Contrato técnico de colaboración (2026-10-01)

Rutas propias se montan bajo `/api/accounts/projects/<id>/` y `/api/projects/<id>/`; sólo Platform expone la proyección limitada y revelación individual. Versiones optimistas producen 409; UUIDs conservan idempotencia de altas/recopilaciones. Páginas de 20 filas, ideas de hasta 10.000 bytes UTF-8 y snapshots de hasta 190.000 bytes acotan respuestas.

El harness `playwright.project-collaboration.config.js` usa APIs reales, SQLite/settings_test, almacenamiento temporal y cifrado efímero, sin leer .env ni aplicar migraciones. Su servidor fuerza `MAILERS.default` a locmem antes de iniciar Django y verifica cada alias declarado y backend efectivo antes de preparar DB o crear fixtures; configuración incompleta, backend distinto o constructor inválido abortan sin divulgar opciones. `--check-isolation` permite certificar settings/motor/aliases sin DB/fixtures/HTTP; el workflow P4 lo ejecuta antes de sus dos specs. La migración propia 0070 depende de P3 0067; la nueva no-op 0075 une 0074 P2 y 0070 después de absorber P2 fae1e361 y P3 cecb5b93, sin aplicar migraciones. No editar migraciones históricas. SQL manual o without_history requieren revocar grants explícitamente. La corrección del servidor Delivery pertenece a P3 y ya está contenida en la cadena publicada P2. El workflow P4 es reutilizable desde CI; su blob y dependencia explícita alimentan el agregado de cobertura del mismo run. Puertos propios alternativos se configuran mediante PROJECT_COLLABORATION_BACKEND_PORT y PROJECT_COLLABORATION_FRONTEND_PORT, siempre sobre loopback, sin reutilizar servidores ajenos.
### Billing P2: lecturas y conciliación (2026-10-01)

Las nuevas lecturas usan DTO públicos con relaciones precargadas y aislamiento
servidor. Las mutaciones de contexto usan transacciones, lock del proyecto,
versión esperada y razón; no escriben dinero ni regeneran documentos emitidos.
La creación/emisión contable exige vínculos explícitos para cuentas de proyecto.
`frontend/playwright.billing.config.js` limita la validación local a journeys y
matriz responsive de billing, con API simulada y sin automatismos externos.
P0 fijó la migración aditiva `accounts.0069_p2_project_billing_context`, padre
P3 `0067_explicit_delivery_authoring_context`; coordina los merges de hojas
sin operaciones. No ejecutar `migrate` desde el worktree. El runbook del dominio está en
`docs/PLATFORM_PROJECT_BILLING.md`.

## Guardas de integración de proyectos (2026-10-02)

`ensure_unused_onboarding_project` comparte el inventario bloqueante de eliminación. Sólo descuenta el stub propio sin archivo, descripción, claves de epic, archivo lógico, versiones ni hijos salvo su BusinessProposal exacta. Documentos con proyecto distinto o nulo también bloquean por su relación al Deliverable. `teardown_platform_for_proposal` valida el vínculo vigente antes de escribir y convierte ambos rechazos del inventario en `PlatformRelaunchConflict` (409), propagados fuera de atomic. `launch_to_platform` exige sesión Panel; preview/DELETE de proyectos no aceptan JWT como sesión. No se aplicaron migraciones ni cambios a bases del servicio.


## Contrato de ayuda — 2026-10-24

Driver.js 1.10.2 se carga en navegador bajo demanda. API cliente JWT bajo /api/platform/help/; administración de sesión/CSRF y MCP con validación común, versiones y auditoría. Detalle en docs/PLATFORM_HELP.md.


## Producción de tutoriales de plataforma — 2026-10-24

Las composiciones `platform-overview`, `platform-chatbot` y
`platform-voice-reporting` viven en `explainers/brag-v2/`. Conservan HTML,
guiones y subtítulos medidos, con voz `es-CO-SalomeNeural`. Se validan con
Hyperframes y se capturan desde el mismo HTML/GSAP a 30 fps; la caché de
fotogramas se invalida al cambiar las fuentes y permite retomar capturas.
FFmpeg mezcla narración/música y exporta H.264/AAC; los MP4 y las portadas
versionadas se incorporan al manifiesto `useExplainerVideos`.

El general dura 90 s y cada clip opcional 72 s. Son ejemplos con datos
ficticios y subtítulos visibles, también identificados como contenido español
en la interfaz inglesa. Los recursos subidos reutilizan la validación MP4
existente (hasta 250 MiB), revisión optimista y restauración del predeterminado.
No se agregan modelos, migraciones ni flags de IA desde esta funcionalidad.
La procedencia y el procedimiento de regeneración están en el README de la
composición general; el equipo ProjectApp actualiza solo las piezas afectadas.

## Appi — contrato de ejecución (2026-10-24)

`/api/platform/chatbot/` usa exclusivamente JWT y `no-store`; las vistas delegan
en servicios y las consultas procesan en Huey con idempotencia por actor/request.
El widget comparte stores/servicios de capacidades, cuota y transcripción de IA,
y usa el coordinador de superficies de Ayuda. Rutas absolutas de IA/chatbot
requieren `baseURL: ''` en el cliente HTTP de plataforma.

Jev `jev-1.14.0` valida decisiones cerradas y confianza mínima antes de seleccionar
un escenario. Los secretos usan el almacén compartido; instrucciones inmutables,
schema y comprobación de respaldo restringen al redactor. Caché exacta y por
consulta tipada incluyen `cache_version('chatbot')`; revalidar historial nunca
consume cupo ni vuelve a llamar al modelo. Ver [APPI.md](../APPI.md).
> **Selección y precisión visual — PA-251/253/257/258/261:** `BaseChoiceSelect`
> reutiliza `BaseFloatingListbox` para selección única tipada; búsqueda local
> desde diez opciones, con opt-in/opt-out por consumidor. `BaseSelect` conserva
> compatibilidad nativa. Las columnas monetarias pueden optar por
> `moneyDecimals: 'auto'`; el formato predeterminado de otros consumidores no
> cambia. Las búsquedas paginadas de Ayuda invalidan generaciones desde cada
> cambio de texto y consultan con debounce de 200 ms. El detalle vinculado de
> requisitos conserva configuración, flujo y formatos sin un esquema nuevo.
> Contratos, corpus y límites de validación:
> [traspaso](../audits/PA-251-253-257-258-261/README.md).
