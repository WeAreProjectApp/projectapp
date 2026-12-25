# Cobertura de datos de prueba — ProjectApp

Este documento es el contrato operativo de los datos simulados. El objetivo no
es tener registros decorativos, sino un ambiente de desarrollo que permita
probar paginación, filtros, totales, relaciones, fechas y casos extremos antes
de publicar.

## Comando canónico

```bash
cd backend
python manage.py create_fake_data \
  --settings=projectapp.settings_dev \
  --replace \
  --count 60 \
  --seed 20260826 \
  --anchor-date 2026-08-26
```

La salida imprime el comando de reproducción exacto. `--count 60` es el perfil
representativo; el alias posicional (`create_fake_data 60`) se conserva para la
skill `fake-data-refresh`.

- `--seed` controla cada secuencia aleatoria por módulo. Cada seeder recibe un
  stream independiente, así que agregar consumo aleatorio en Blog no altera
  Documentos o Comunicaciones. También deriva los UUID públicos de propuestas,
  diagnósticos, documentos, share links, Linktrees, QR y entregas de correo.
- `--anchor-date` fija el reloj de negocio. Debe incluirse al reproducir un caso
  en otra máquina; todas las fechas pasadas, vigentes y futuras se calculan a
  partir de ella.
- `--replace` elimina el dataset de desarrollo antes de recrearlo. Sin ese flag,
  el orquestador se niega a acumular otro grafo si encuentra datos simulados o
  raíces de negocio existentes.
- `--skip-accounting` requiere `--skip-documents`: las cuentas de cobro se crean
  desde ingresos reales del dataset y nunca pueden quedar sin entidad de origen.
- Toda la ejecución está dentro de una sola transacción. Si un seeder falla, no
  queda un ambiente parcialmente poblado y `manage.py` termina con código no
  cero.

## Aislamiento y credenciales

Cada comando de fake data, incluido `delete_fake_data`, llama por sí mismo al
guard compartido. Sólo se ejecuta cuando el settings module declara literalmente
`FAKE_DATA_ALLOWED = True` y `IS_PRODUCTION` no está activo.

- `projectapp.settings_dev`: habilitado y forzado a SQLite.
- `projectapp.settings` y `projectapp.settings_prod`: deshabilitado.
- Producción no puede habilitarlo por `DEBUG`, `DJANGO_ENV`, nombre del host ni
  una convención de nombre de base de datos.
- Pytest habilita la capacidad explícitamente sobre su base aislada de test.

No se crean contraseñas conocidas para cuentas de usuario. Los usuarios demo
reciben contraseña inutilizable salvo que el operador suministre
`SEED_ADMIN_PASSWORD`, `SEED_CLIENT_PASSWORD` o `DEMO_CLIENT_PASSWORD` de forma
explícita. El detalle de cada proyecto sí recibe credenciales operativas
marcadas `demo-only`, cifradas con `PROJECT_ACCESS_CIPHER_KEY` y ligadas sólo a
hosts reservados `.example.test`; sirven para probar reveal/copy sin parecer
secretos reales.

`delete_fake_data --confirm` es un reset de desarrollo: elimina contenido,
proyectos y usuarios no staff. Preserva cuentas staff/superuser, catálogos y
filas contables importadas o manuales; sólo borra contabilidad marcada con
`source_ref="fake:accounting"`.

## Perfil representativo por defecto

Los valores son objetivos mínimos o perfiles deliberados, no repartos uniformes.

| Módulo / entidad raíz | Objetivo con `--count 60` | Distribución relevante |
|---|---:|---|
| Clientes | ≥60 + perfiles QA y Enlaces seguros | 30 sin proyecto, 20 con uno, 9 con tres y 1 con veinte |
| Proyectos | ≥67 + casos QA y Enlaces seguros | seis estados vigentes: desarrollo, activo, evolución, suspensión, cierre correcto y baja definitiva; casos vacíos y hosting separados |
| Accesos de proyecto | 2 ambientes + 2 notas por proyecto representativo | producción y staging por cada proyecto; URL/admin/usuario/password cifrada, una nota ordinaria y una sensible con contenido cifrado |
| Requerimientos del proyecto de carga | 60 | todos los estados Kanban y prioridades |
| Entregables del proyecto de carga | ≥60 | seis categorías y archivados; recurso QA adicional con tres versiones y PDFs locales válidos; los recursos lógicos sin archivo mantienen versión 1 |
| Solicitudes de cambio del proyecto de carga | 60 | seis estados, urgentes/no urgentes y costos grandes |
| Bugs del proyecto de carga | 60 | ocho estados, cuatro severidades y tres ambientes |
| Notificaciones | 60 | seis tipos y mezcla leídas/no leídas |
| Contactos | 60 | contenido Faker determinista |
| Propuestas | ≥60 | todos los estados, clientes reales y una propuesta de título extremo; las negociadas y aceptadas traen datos de contrato completos (incluidos los tres del servicio) y alternan cierre con contrato único o con producto y servicio |
| Blog | 60 | publicadas/borrador, categorías, JSON y fechas escalonadas |
| Portafolio | 60 | bilingüe y mezcla publicado/borrador |
| Tareas | 60 | tableros, prioridades, estados, alertas y comentarios |
| Diagnósticos | 61 | 60 del listado + un caso histórico convertido a propuesta |
| Ingresos esperados/perdidos | ≥63 raíces + ingreso grande pendiente QA | esperados, líquidos, perdidos; pendientes, parciales y pagados; candidatos de cobro verdes, naranjas, rojos y sin clasificar |
| Gastos | 60 | personales/negocio y fechas pasadas, actuales y futuras |
| Hosting contable | 45 | 0–4 ciclos, vencidos, vigentes y futuros |
| Documentos | ≥60 | todos con cliente/proyecto; con y sin carpeta; 2 firmables |
| Cuentas de cobro | 40 | creadas desde `IncomeRecord` por el servicio real; draft sin carpeta y issued/paid/overdue/cancelled bajo la jerarquía automática por proyecto, año y mes |
| Hilos de comunicación | 60 | 12 de 1 mensaje, 36 de 3 y 12 de 12; 264 mensajes |
| Preferencias de comunicaciones | 1 por admin demo | navegación por clientes, orden alfabético, 50 hilos, correo y ancho no predeterminados |
| Linktrees / botones | 12 / 48 | activos/inactivos, personal/empresa |
| Tarjetas QR | 30 | URL/Linktree, activas/inactivas y nombre extremo |
| Publicaciones LinkedIn | 20 | draft/scheduled/published/failed |
| Historial de correo | ≥60 | estados de entrega, clientes y fechas escalonadas |
| Historial MCP | 60 | conectores demo inactivos, eventos exitosos/fallidos, sin credenciales reales |
| Monitoreo | 2 recursos, 2 fuentes, 120 casos y 2 reportes | estados y severidades completos; sin credenciales ni ingestiones reales |
| Enlaces seguros | 27 ejemplos Panel/MCP/públicos + 10 de Plataforma | tipos, estados, sustitución y carpetas; tokens aleatorios cifrados, sin salidas externas |

Los catálogos (`DocumentType`, estados, plantillas, defaults, paquetes de horas,
settings singleton) se aseguran o se reutilizan; no se inflan artificialmente a
60 porque su cardinalidad pertenece al dominio.

## Integridad entre módulos

```mermaid
flowchart LR
    Client[UserProfile cliente] --> Project[Project]
    Project --> Access[ProjectAdminAccess producción/staging]
    Project --> AccessNote[ProjectAccessNote cifrada]
    Client --> Income[IncomeRecord]
    Project --> Income
    Income -->|servicio real| Account[Document cuenta de cobro]
    Client --> Document[Document markdown/firmable]
    Project --> Document
    Client --> Thread[CommunicationThread]
    Project -. opcional .-> Thread
    Document -. adjunto protegido .-> Message[CommunicationMessage]
    Thread --> Message
```

- Todo ingreso tiene cliente; cuando lleva proyecto, ese proyecto pertenece al
  mismo cliente.
- Todo proyecto del dataset tiene exactamente los dos ambientes de acceso y dos
  notas representativas. Passwords y contenidos se guardan como Fernet, nunca
  como los valores demo en claro.
- Las cuentas comerciales creadas desde ingreso conservan `income_record` y
  heredan su cliente y proyecto. Las cuentas históricas de hosting conservan
  `hosting_record`; dos tienen contexto explícito y una queda pendiente de
  asociación para probar conciliación. No se les inventa un ingreso. La creación usa `create_income_collection_account`, no escritura
  paralela por ORM.
- Todo documento del generador representativo tiene cliente y proyecto. La mitad
  de cada familia queda sin carpeta para probar ambos filtros.
- Todo hilo tiene cliente. El proyecto y los documentos adjuntos sólo se eligen
  dentro de ese mismo cliente.
- Hosting, ciclos y totales conservan sus equivalencias; abonos parciales y el
  abono compartido mantienen la suma de hijos contra su movimiento de bolsillo.

## Casos extremos intencionales

- nombres de cliente, proyecto, propuesta, documento, hilo y QR largos sin
  espacios;
- montos cercanos al máximo representable;
- un cliente con veinte proyectos y un tercio de los hilos;
- hilos de un mensaje y conversaciones de doce mensajes, con replies, draft,
  failed, corrección de fecha, anulación y cierre;
- documentos con/sin carpeta, firmados/sin firmar y cuentas en todos los estados;
- fechas vencidas, vigentes y futuras en ingresos, gastos, hosting, proyectos,
  comunicaciones y publicaciones programadas.

## Cobertura de modelos y mantenimiento

`content.fake_data` clasifica cada modelo concreto de `accounts`, `content`,
`monitoring` y `secure_links` en
una de cuatro categorías:

- `SEEDED_MODELS`: raíz creada o asegurada por un seeder;
- `DERIVED_MODELS`: filas creadas a través de la raíz o de servicios reales;
- `CATALOG_MODELS`: catálogo de cardinalidad fija, asegurado por migración o
  configuración;
- `EXEMPT_MODELS`: secretos, comprobantes de proveedores, operaciones de retención,
  aprobaciones y material efímero que exige una acción explícita; cada grupo
  tiene su justificación en el contrato. No se fabrican para llenar tablas.

El test `test_model_contract_classifies_every_concrete_business_model` compara
esa clasificación con el app registry de Django. Un modelo nuevo deja el test en
rojo hasta que la misma entrega:

1. defina su volumen o justifique que es derivado/catálogo/exento;
2. agregue datos coherentes al seeder responsable;
3. añada una aserción observable de relaciones/distribución cuando corresponda;
4. actualice esta matriz si introduce una entidad visible.

La regla es parte de Definition of Done: un modelo visible nuevo sin datos de
prueba no está completo.

## Verificación ejecutable

El contrato focal vive en
`backend/content/tests/management/test_fake_data_contract.py`. Los casos existentes y las regresiones de PA-231
comprueban el guard positivo, el inventario de modelos, el replay de semilla,
los volúmenes y sesgos, la integridad cliente/proyecto/origen, las distribuciones
temporales y de comunicaciones, el rollback atómico y el reemplazo completo.
Debe ejecutarse en lotes de máximo 20 tests, de acuerdo con la política del
repositorio; un cambio de seeder no se considera completo si este contrato queda
rojo o si el gate de calidad lo clasifica como no mergeable.

## Comandos parciales

Todos aceptan `--seed` y `--anchor-date` y aplican el mismo guard de entorno.

| Área | Comando responsable |
|---|---|
| Clientes/proyectos extremos | `create_fake_clients_projects` |
| Plataforma base | `seed_platform_data` |
| Volumen y derivados de plataforma | `enrich_platform_data` |
| Clientes de estados especiales | `seed_demo_clients` |
| Propuestas / paquetes | `create_fake_proposals`, `create_fake_hour_packages` |
| Blog / portafolio / tareas / diagnósticos | `create_fake_blog_posts`, `create_fake_portfolio`, `create_fake_tasks`, `create_fake_diagnostics` |
| Contabilidad / hosting | `create_fake_accounting` |
| Documentos / cuentas de cobro | `create_fake_documents` |
| Comunicaciones | `create_fake_communications` |
| Email / QR / Linktree / LinkedIn / MCP | `create_fake_auxiliary` |
| Casos QA identificables | `create_fake_platform_cases` (después de `seed_platform_data`) |
| Monitoreo | `create_fake_monitoring` |
| Enlaces seguros | `create_fake_secure_links` |
| Limpieza | `delete_fake_data --confirm` |

Las preparaciones de formalización y sus archivos privados son efímeros y se
clasifican como EXEMPT: los recorridos de prueba los generan desde propuestas
representativas mediante la API, sin sembrar envíos reutilizables.


## PA-231 — Matriz observable por módulo

El perfil habitual incorpora estos casos sin flags adicionales. «Generado»
se acredita por las pruebas focales del escenario, no por registrar su modelo.
Los IDs numéricos pueden cambiar al reemplazar; buscar por los nombres siguientes.
SU = superusuario, STAFF = personal del Panel, A = administrador de Plataforma,
C = cliente propietario. Los catálogos conservan su cardinalidad del dominio.

| Módulo / escenario | Rol | Relaciones y estado inicial | Preparación / localizador | Clasificación |
|---|---|---|---|---|
| Identidades y permisos | SU/STAFF/A/C | Staff y superusuario diferenciados; admin de Plataforma sin staff | `create_fake_platform_cases`; `qa-superuser`, `qa-staff`, `qa-admin` con dominio `@example.test` | Generado; contraseñas inutilizables |
| Cliente sin proyectos | C | Completo, verificado, sin proyectos propios | `qa-empty@example.test` | Generado |
| Proyecto vacío | C/A | Dueño del proyecto base; sin recursos ni documentos de negocio; conserva las raíces automáticas del dominio | `[QA] Proyecto vacío` | Generado |
| Aislamiento entre clientes | C | Cliente limitado dueño de otro proyecto; sin acceso al recurso del primero | `qa-limited@example.test`; `[QA] Proyecto de otro cliente` | Generado |
| Onboarding y perfil | C | Pendiente sin verificar; verificado con perfil incompleto | `qa-pending@example.test`, `qa-profile@example.test` | Generado; OTP se obtiene por el flujo normal |
| Clientes/proyectos: volumen y extremos | A/STAFF | Sin proyecto, uno, varios y carga alta; nombres sin espacios; ciclo de vida vigente | `create_fake_clients_projects --count 60`; `ClienteExtremo`, `ProyectoExtremadamenteLargo` | Generado |
| Recursos y adjuntos | A/C | PDF actual v3; versiones 1/2/3 con bytes distintos y descargables; adjuntos y cargas del cliente locales | `[QA] Recurso PDF con tres versiones`; `enrich_platform_data` | Brecha corregida: antes había rutas sin archivo y PDFs placeholder |
| Seguimiento/entregas | A/C | Contrato y otrosí firmados de demostración → alcance/fases/etapas/publicación/requerimientos; decisiones parciales y etapa interna | `seed_platform_data`; proyecto base con guías de validación | Generado mediante helpers de dominio |
| Bugs y solicitudes | A/C | Proyecto, autor, estados y prioridades del dominio; comentarios internos/públicos | `seed_platform_data` + `enrich_platform_data`; títulos `[Volume]` | Generado |
| Ideas y accesos | A/C | Proyecto del propietario; ideas activas/archivadas y colección; política sin concesión automática | `create_fake_clients_projects`; ideas de evaluación futura | Generado; no otorga permisos adicionales |
| Contabilidad → cuenta → pago | SU | Ingreso del mismo cliente/proyecto; cuenta draft/issued/paid/overdue/cancelled; pagos y movimientos coherentes | `create_fake_accounting` → `create_fake_documents`; buscar cuenta y su ingreso de origen | Generado mediante servicios reales |
| Importe grande pendiente | SU | Esperado sin abono; reparto exacto entre socios; proyecto y cliente coinciden | `[QA] Ingreso grande pendiente`, 987654321012 COP | Brecha corregida: el extremo anterior ya estaba liquidado |
| Hosting conciliado / por vincular | SU | Origen contable y suscripción; dos cuentas históricas asociadas y tercera sin contexto | `[Demo] Hosting periódico 1/2/3`; helper de billing del orquestador | Generado; origen hosting válido, distinto de ingreso |
| Suscripción y pagos | A/C | Proyectos separados para active/pending/suspended/cancelled; pagos en todos los estados | `[QA] Hosting <estado>`; `[QA] Pago <estado>` | Generado, sin pasarela |
| Documentos extensos | STAFF/C | Markdown y representación estructurada; párrafos, palabra larga y tabla de cinco columnas | `[QA] Documento largo de referencia` | Brecha corregida: preparación responsive externa |
| Documentos/carpetas/hilos | STAFF/C | Cliente y proyecto coherentes; con/sin carpeta, firmas sintéticas, episodios y notas; hilos documentales transversales explícitos | `create_fake_documents`; `Entrega, revisión y aprobación` | Generado; los hilos transversales no son conversaciones privadas |
| Comunicaciones | STAFF | Cliente; proyecto y adjuntos de ese cliente; 1/3/12 mensajes, borradores, fallos, correcciones y cierre | `create_fake_communications`; títulos de conversaciones del seed | Generado |
| Propuestas/diagnósticos/paquetes | STAFF | Cliente real del dataset, estados, secciones, versiones y precios | `create_fake_proposals`, `create_fake_diagnostics`, `create_fake_hour_packages` | Generado; no dispara formalizaciones externas |
| Financiación | STAFF | Cliente, propuesta/proyecto opcionales y plantilla; ciclo de vida y segundo ciclo | `create_fake_financing`; referencias `Contrato DEMO-` | Generado; PDF de muestra válido, sin valor contractual |
| Contactos/blog/portafolio/tareas | STAFF | Contenido bilingüe, categorías, borrador/publicado; tableros, alertas y comentarios | `create_contacts`, `create_fake_blog_posts`, `create_fake_portfolio`, `create_fake_tasks` | Generado |
| Email/QR/Linktree/LinkedIn/MCP | STAFF/SU | Historial ficticio, enlaces reservados, estados variados, conectores inactivos | `create_fake_auxiliary`; prefijos demo | Generado; historial no acredita transporte o publicación |
| Monitoreo | SU | Recurso→fuente→caso→nota; pendiente/revisión/resuelto; resuelto implica condición recuperada | `create_fake_monitoring`; recursos `demo-server`, `demo-project` | Brecha corregida: integrado y fechado por ancla |
| Enlaces seguros | STAFF/C | Propietario/proyecto, audiencia, tipos, estados, carpetas y sustitución | `create_fake_secure_links`; `[Demo] Enlace QA`, `Demo 1/2` | Brecha corregida: integrado, repetible sin duplicados |
| OTP, OAuth, IA/voz, pasarela, correo real | Según flujo | Requiere acciones efímeras o proveedor de pruebas autorizado | Preparación puntual del flujo y destino de prueba | Exento de siembra; nunca fabricar éxito externo |
| Retención/integridad/aprobaciones | SU | La operación requiere previsualización y confirmación explícitas | Ejecutar el flujo en una copia desechable del dataset | Preparación puntual; no insertar recibos ficticios |

## Preparación aislada desde cero

1. Elegir un SHA de código y exportarlo a un directorio desechable propio, fuera
   del clon de deploy y del worktree de sesión. No copiar `.env`, bases vivas ni
   sesiones. Las migraciones de esa copia las ejecuta su responsable, nunca
   desde el worktree con el entorno enlazado del despliegue.
2. Usar una configuración exclusiva que no lea `.env`: SQLite en esa carpeta,
   `IS_PRODUCTION=False`, `FAKE_DATA_ALLOWED=True`, caché local, Huey en memoria
   inmediato, correo capturado localmente y almacenamiento público/privado/backups
   dentro de la misma carpeta. Cada alias de storage debe apuntar allí. Usar claves
   privadas propias; sus valores no se imprimen ni forman parte de la guía.
3. Aplicar las migraciones de la copia y ejecutar el comando canónico con
   `--settings=<configuración aislada> --count 60 --seed 20260826
   --anchor-date 2026-11-06`. Añadir `--replace` sólo para un reemplazo autorizado.
4. Guardar junto a la base el SHA, configuración usada (sin secretos), volumen,
   semilla, ancla y flags omitidos. La salida del comando reproduce también los
   flags `--skip-*`. Repetir con el mismo corte; una fecha nueva produce otro
   estado temporal aunque la semilla coincida.
5. Las cuentas QA tienen contraseña inutilizable: habilitar el acceso mediante
   los mecanismos normales del entorno aislado. No se crean rutas de acceso que
   eludan autenticación ni se imprimen tokens, contraseñas o URL de revelación.

Las fechas almacenadas se reproducen. Los estados calculados respecto de «ahora»
(vencimientos, salud de fuentes y enlaces) envejecen: para repetirlos exactamente
usar el mismo reloj de referencia en CI; para QA actual elegir una ancla actual
antes del caso. Tokens, cifrado Fernet, nombres físicos asignados por storage,
PKs y timestamps automáticos de auditoría no son valores de negocio reproducibles.
Los archivos de recursos contienen bytes reales; no se requiere ningún proveedor
para descargarlos. Las portadas remotas históricas de Blog/Portafolio son URLs,
no archivos locales ni prueba de disponibilidad de un tercero.

## Reemplazo, fallos y comprobación

El reset sigue siendo completo para las raíces de desarrollo y preserva staff,
catálogos y contabilidad manual/importada. Monitoreo limpia sólo sus dos recursos
y fuentes demo; los enlaces QA llevan marcadores propios, y los independientes
se conservan aunque hayan sido movidos a una carpeta demo. No usar `--replace`
sobre una campaña QA activa ni sobre una base con información que deba conservarse.

La transacción de fake data reutiliza la limpieza diferida del dominio: los
archivos viejos se eliminan después del commit y sólo si ninguna fila los sigue
usando. Si falla la siembra, se restaura la base anterior y se limpian los archivos
nuevos ya registrados, conservando los referenciados por las filas restauradas.
No equivale a recuperación frente a caída del proceso o del sistema operativo.

`Fake data contract` ejecuta en CI el contrato existente, los escenarios de PA-231,
las regresiones de carpetas de Enlaces seguros y los contextos de billing. Reparte
los casos en cuatro jobs, con lotes de veinte como máximo y resultados JUnit como
artefactos. No se ejecutan pruebas automatizadas locales. La evidencia de entrega
identifica la URL de la corrida, el SHA probado y su conclusión; el verde de CI no
acredita entregas reales de correo, pagos, OAuth ni proveedores externos.


### Receta concreta para la copia desechable

Ejecutar desde el worktree propio, sustituyendo `CODE_SHA` por el SHA que se
quiere reproducir. Los bloques siguientes son una receta, no comandos que esta
sesión haya ejecutado. No levantar ningún servidor ni tocar el DEV activo.

```bash
CODE_SHA=<sha-completo>
QA_SANDBOX=$(mktemp -d /tmp/projectapp-fake-data.XXXXXX)
mkdir -p "$QA_SANDBOX/src" "$QA_SANDBOX/data/private"
chmod 700 "$QA_SANDBOX" "$QA_SANDBOX/data" "$QA_SANDBOX/data/private"
git archive "$CODE_SHA" | tar -x -C "$QA_SANDBOX/src"
export FAKE_DATA_ROOT="$QA_SANDBOX/data"
export DJANGO_ENV=development
```

Preparar las claves directamente en archivos privados, sin imprimir sus valores.
La misma clave debe conservarse al reutilizar una base con datos cifrados.

```bash
~/webapps/projectapp/backend/venv/bin/python - <<'PYKEYS'
import os
import secrets
from pathlib import Path
from cryptography.fernet import Fernet
private = Path(os.environ['FAKE_DATA_ROOT']) / 'private'
for name, value in [('django-key', secrets.token_urlsafe(64).encode()),
                    ('access-key', Fernet.generate_key())]:
    fd = os.open(private / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(value)
PYKEYS
cd "$QA_SANDBOX/src/backend"
~/webapps/projectapp/backend/venv/bin/python manage.py migrate --settings=projectapp.settings_fake_data
~/webapps/projectapp/backend/venv/bin/python manage.py create_fake_data --settings=projectapp.settings_fake_data --count 60 --seed 20260826 --anchor-date 2026-11-06
```

Para repetir el mismo conjunto, desde esa copia y manteniendo `FAKE_DATA_ROOT`:

```bash
~/webapps/projectapp/backend/venv/bin/python manage.py create_fake_data --settings=projectapp.settings_fake_data --replace --count 60 --seed 20260826 --anchor-date 2026-11-06
```

`settings_fake_data` exige una raíz absoluta fuera del checkout, ignora `.env`,
usa SQLite y storage propios, captura correo y no conecta Redis. Rechaza un
`DJANGO_ENV=production` exportado. Los nombres de archivo y las claves privadas
no forman parte del contrato de replay; el SHA, la semilla y la fecha sí.

## Perfiles DevQA y reuso · PA-306 a PA-308

El bootstrap autorizado usa una copia Git propia y limpia, en el SHA del
encargo, sin `backend/.env`. Prepara su esquema y las claves privadas con la
receta aislada anterior. Para el acceso local en esa copia configura
`RECAPTCHA_ENABLED=false` en la API y `NUXT_PUBLIC_RECAPTCHA_ENABLED=false` en
Nuxt. Comprueba la pertenencia de servicios y puertos antes del arranque.
Desde el backend de la copia, con `FAKE_DATA_ROOT` ya fijado, llama al comando:

```bash
python manage.py prepare_fake_qa --settings=projectapp.settings_fake_data \
  --profile b04 --expected-sha "$QA_SHA" --count 60 --seed 20260826 --anchor-date 2026-11-06
```

Usa `staff` para Gestor Documental y `su` para Contabilidad en sus respectivas
copias. El comando conserva las guardas de `create_fake_data` y genera la base
común una vez. Las cuentas requeridas por el perfil usan el login ordinario.
DevQA entrega sus referencias de acceso por la vía privada autorizada, a partir
del archivo `private/<perfil>-access.json` de modo `0600`.

`qa-manifest.json` se guarda en la raíz aislada. Su campo `mode` dice
`generado` o `reutilizado`. Incluye receta, ruta de la copia, identidad del
archivo SQLite, actores, claves de negocio, identificadores locales, estados,
permisos y líneas base. El manifiesto excluye las contraseñas y las referencias
privadas de acceso. El reuso verifica sólo la misma receta y copia, con el
mismo acceso vigente y corpus. Si falta el manifiesto, cambió la receta o se
consumió la línea base, conserva la copia y retoma desde otra copia aislada
autorizada. El comando no activa un reemplazo ni una rotación.

### Fixture base de inicio de sesión por rol

La receta `qa_login_fixture` usa el manifiesto y el catálogo de
`prepare_fake_qa`. Cada hijo identifica el caso, actor ficticio, rol, permisos,
SHA e identificador de copia, origen y ruta. Si la ruta lleva un proyecto, toma
de ese corpus el cliente y el workspace. Para una vista con alcance indirecto
puedes fijarlos con `--project-id` y `--workspace-id`.

Con la copia aislada y sus servicios preparados, emite una referencia privada.
El origen es HTTP de loopback con puerto explícito. Para Plataforma B04, toma
la ruta del proyecto de `baseline.route` en el manifiesto. En el listado del
Gestor Documental, incluye el modo de navegación en la ruta firmada. La
pantalla completa ese parámetro al cargar las preferencias del actor.

```bash
python manage.py qa_login_fixture issue --settings=projectapp.settings_fake_data \
  --expected-sha "$QA_SHA" --case panel-revision-1 --actor qa-staff@example.test \
  --origin http://127.0.0.1:4171 --route '/es-co/panel/documents?by=project' --mode prepare
```

La referencia firmada se guarda en el directorio privado de la copia con modo
`0600`. Su vigencia es de 15 minutos por defecto, con un máximo de 20. Para
emitir otra vigencia usa una clave de caso nueva. La salida contiene metadatos
del hijo. Antes de ingresar, el fixture Playwright `roleLogin` comprueba la
vigencia y coteja la identidad de la copia con la API que sirve ese origen.
Abre una sesión de navegador propia y usa el login ordinario con las
credenciales ficticias del perfil. Al cambiar de rol, cierra el contexto
anterior. El runner mantiene desactivadas las capturas, el video y las trazas.

| MODO | PREPARACIÓN DEL HIJO |
| --- | --- |
| `prepare` | Una sesión autenticada que abre la ruta solicitada de Panel o Plataforma. |
| `login` | Actor del catálogo y ruta de ingreso. El guion hace el login. |
| `register` | Cliente `qa-pending@example.test` y ruta pública de Plataforma para probar el primer acceso. |
| `recover` | Actor activo y ruta `/platform/forgot-password`. El guion solicita y usa la recuperación. |

Ejemplo de un hijo con datos ficticios. Los ID numéricos se asignan al preparar
cada copia.

```json
{
  "case": "b04-client",
  "mode": "prepare",
  "actor": {"key": "qa-b04-client@example.test", "role": "client"},
  "permissions": {"panel_login": false, "company_accounting": false, "evaluate_requests": false},
  "copy": {"id": "copia-b04-de-ejemplo", "sha": "0000000000000000000000000000000000000000"},
  "origin": "http://127.0.0.1:4171",
  "route": "/es-co/platform/projects/42/changes",
  "scope": {"project_id": 42, "client_user_id": 54, "workspace_id": 8}
}
```

El CI **Fake data contract** prueba B04, staff y SU en copias desechables con la API
y el frontend reales. La suite técnica emplea los escenarios ficticios sin
consumir la ventana de QA funcional de PA-315.

### Entrega de una sesión operable a QA

DevQA conserva el worktree y el origen que figuran en DEV LISTO. Completa allí
la emisión de la referencia y certifica el mismo SHA en Nuxt y Django antes de
entregar el identificador del caso y sus parámetros a su titular. Para el
formulario de Panel, configura en el Django de esa copia QA DEV
`DJANGO_CSRF_TRUSTED_ORIGINS` con el origen exacto de frontend, incluido el
esquema, el host y el puerto. Coteja esa entrada del runtime y la identidad
servida por el proxy antes de habilitar el acceso. La titular
ejecuta el lanzador desde esa copia, con el `FAKE_DATA_ROOT` y el intérprete de
Python del runtime reservado. El comando usa el navegador y el almacenamiento
privado de ese proceso. A y B lo ejecutan en terminales distintas, cada una
contra su origen y referencia. El contexto permanece activo hasta `quit` o el
cierre de la entrada. `--headed` permite operar directamente su ventana cuando
el entorno ofrece un escritorio. El modo de terminal usa Chromium sin ventana.

```bash
npm --prefix frontend run --silent qa:role-session -- \
  --expected-sha "$QA_SHA" --case "$QA_CASE" --actor "$QA_ACTOR" \
  --origin "$QA_ORIGIN" --route "$QA_ROUTE" --mode "$QA_MODE"
```

- Para **PA-316.01**, `login` abre el formulario ordinario de Plataforma con el
  contexto anónimo. `check` acredita el estado inicial. La titular ejecuta
  `login` como estímulo explícito del guion y vuelve a usar `check` con el mismo
  contexto. Con el proyecto identificado en la referencia, `requests` abre
  Solicitudes de ese proyecto en la misma página. Los controles B04 tienen
  su propia referencia y contexto. El
  manifiesto nuevo incluye el equipo de Plataforma, su cliente propietario,
  el cliente limitado, staff y SU. Los manifiestos B04 de dos actores se
  conservan para su corte. El lanzador requiere regenerar la receta B04 en
  una copia nueva cuando el catálogo ya cambió.
- Para **PA-317.01**, `prepare` con el actor `staff` abre el documento de
  historial del manifiesto en el Panel. La ruta es
  `/es-co/panel/documents/<id>/edit`. `check` verifica la sesión actual de staff
  sin SU y la vista. `history` abre la pestaña de Historial del mismo
  documento en esa página. La titular conserva esa sesión para el guion autorizado.
- `check` informa identidad, ruta y título de la misma página. La referencia
  y los accesos permanecen en la raíz privada de la copia. La evidencia de
  entrega usa la identidad de copia, SHA, actor, origen, ruta y resultado.
  El lanzador rechaza la referencia vencida y coteja el origen antes de abrir
  un contexto y antes de ejecutar el ingreso explícito. Ante una falla de
  transporte o una respuesta temporal del proxy, repite la comprobación hasta
  tres intentos dentro de la vigencia. Una identidad distinta se rechaza en
  la primera respuesta.

### Cliente Windows del expediente privado

Cuando la terminal de QA no tiene una vía DEV autorizada, Estabilidad usa un
directorio privado existente del expediente y reserva un subdirectorio vacío
para la copia y el intento. Windows verifica la ACL efectiva de ese
subdirectorio antes de escribir. El cliente necesita PowerShell 7 y usa el
mismo expediente que Estabilidad lee en WSL. La ruta montada se usa para el
intercambio de datos y el ejecutor permanece en el worktree de DEV.

La titular abre en su terminal Windows el cliente
`scripts/qa/role-session-client.ps1`, con `-ExchangeDirectory`, `-Recipient`
(UUID de su chat), `-Attempt`, `-ExpectedSha`, `-ExpectedCopy` e
`-ExpectedOrigin` del recibo de Estabilidad. El cliente permanece abierto y
publica una huella de clave efímera. Estabilidad coteja esa huella en el
mensaje nativo de la titular y abre el mismo lanzador descrito arriba con
`--exchange-dir`, `--recipient`, `--attempt` y `--client-fingerprint`. El
nombre que figura en el expediente no sustituye ese cotejo.

Cada permiso queda vinculado a una sola referencia, copia, SHA, origen,
titular e intento. La cualificación admite `check` y `quit`. El operador
habilita las acciones del caso con `--allow-case-actions` cuando existe una
orden para ese acto. Así, `login` conserva el formulario ordinario y
`requests` e `history` conservan las vistas de la misma sesión. El ejecutor
rechaza solicitudes repetidas, fuera de orden o fuera del permiso. `quit`
cierra el contexto y retira la oferta. Un intento vencido o cerrado se
tramita con una referencia y un subdirectorio nuevos.

Las respuestas sólo contienen metadatos y resultados de la vista. El permiso
va cifrado para la clave del cliente y las solicitudes y respuestas llevan
autenticación. Las credenciales de los actores y el estado del navegador
permanecen en la copia. Si el cliente o el expediente no pasa su
comprobación efectiva, se devuelve la preparación a Estabilidad.

### Admisión por caso y por intento

Con el corpus aprobado, parte del worktree limpio y de los puertos reservados.
Desde `backend/`, con la raíz ficticia de esa copia ya configurada, ejecuta
`python manage.py prepare_qa_admission --expected-sha "$QA_SHA" --origin "$QA_ORIGIN" --api-origin "$QA_API_ORIGIN" --settings=projectapp.settings_fake_data`.
La salida identifica el archivo del arranque. Entrega el mismo archivo como
`QA_ADMISSION_RUNTIME_FILE` a Django y Nuxt en esa copia. Django se inicia
sin recarga automática. Nuxt usa `DJANGO_DEV_TARGET="$QA_API_ORIGIN"`.
Cada proceso expone su generación y su SHA. El control cruza las respuestas de
Nuxt, `/api/version/`, `/api/qa-role-context/` y el arranque de Django desde el origen titular.

Genera la asignación con `npm --prefix frontend run --silent qa:admission-assignment --`
y los parámetros de la referencia ya emitida, `--attempt`, `--browser` y
`--browser-instance`. La titular abre `/__qa/admission` en su navegador asignado
y confirma la instancia visible por el expediente privado. Usa esa instancia
al emitir la asignación. El cotejo valida el vínculo local del intento y
vuelve a resolver la referencia privada para acreditar la elegibilidad y los
permisos efectivos de la receta. Para retomar en otra instancia se emite un
intento nuevo con comprobación vigente.
Añade `--require file_select` o `--require download` sólo si el guion lo exige.
La titular pega la asignación y abre la vista del caso en el mismo contexto. Para una sola selección sirve un `.txt`
con el contenido `ProjectApp QA preflight` y un salto de línea final. Para
comprobar una descarga, descárgala desde el comprobador y selecciona ese mismo
archivo de vuelta. Cada asignación o contexto nuevo renueva el comprobante y
requiere una selección propia. La selección lee sus bytes en el navegador. El comprobador
acredita la carga, el actor y el ámbito sin enviar el archivo a la aplicación.
En `login`, `register` y `recover` la vista sigue anónima para el acto autorizado.

En el cliente privado de escritorio, el lanzador acepta `--browser-ref` y
`--attempt` para ofrecer la acción neutra `preflight`. La acción inspecciona
el mismo contexto que abre la receta. Cuando se requiere una capacidad de
archivo, usa el comprobador en el navegador que la titular operará.

Conserva el recibo saneado de cada hito con
`npm --prefix frontend run --silent qa:admission-receipt -- append` y el JSON
del evento por entrada estándar. Lee un intento con
`npm --prefix frontend run --silent qa:admission-receipt -- show CASO INTENTO`.
Los hitos sin evidencia quedan `N/D`. Una interrupción o un cambio de copia,
origen, actor, navegador, arranque o SHA guarda el último punto seguro y
requiere un preflight posterior al corte observado y compatible con la última
recuperación acreditada. Si falta la hora de la recuperación, conserva `N/D` y
deja la readmisión pendiente hasta tener un corte comprobable. Guarda los tiempos reales de asignación, inicio,
`DEV LISTO`, primera acción, esperas, recuperación, dictamen y devolución.

### PA-315-C02 con Google simulado

CI usa `python scripts/ci/run-qa-role-login.py staff --google-simulated`.
Este lanzador usa el perfil `staff`, semilla `231`, ancla `2026-11-06` y una
raíz descartable. Habilita expresamente el doble para el cliente ficticio y
para el mismo arranque, copia y origen. Ajusta el proveedor de certificados
sólo en el proceso técnico de Django e intercepta el cliente Google sólo en
el navegador Playwright de esa prueba. ProjectApp recibe el desafío, verifica
la credencial y decide con su flujo ordinario.

Los resultados `GOOGLE SIMULADO` del job `qa-role-login (staff)` enlazan el
SHA, copia, origen, semilla y ancla con los tres escenarios. La prueba coteja
estado de sesión, destino y deltas de usuarios, vínculos y eventos de acceso
Google en Panel. La credencial, la
clave desechable y el nonce quedan en la copia técnica y el navegador titular
de la prueba. El job conserva cero intentos funcionales de C02.

### Preflight desde el host de frontend

1. DevQA enlaza el manifiesto con `DEV LISTO` y documenta los procesos que
   escuchan en los puertos asignados, sus directorios de trabajo y el SHA de la
   copia. Coteja el proxy efectivo de Nuxt (`DJANGO_DEV_TARGET`) con el puerto de
   esa API y la raíz efectiva de esa API con la base SQLite del manifiesto
   (ruta, dispositivo e inodo). Usa las identidades servidas cuando estén
   disponibles y el registro de arranque de ambos procesos para el runtime de
   desarrollo.
2. Frontend abre el origen reservado, inicia sesión por la vía habitual y lee el
   proyecto y los registros del manifiesto desde la interfaz. DevQA coteja **la
   misma lectura** por método, ruta, código y hora en el log de esa API, y sus
   localizadores en la base del manifiesto. Así se acredita la cadena navegador,
   frontend, API y SQLite de la misma copia. Registrar el resultado y las
   discrepancias antes del caso funcional.
3. Cotejar permisos con los actores del manifiesto. En B04, ambos leen las
   Solicitudes del proyecto. El administrador prepara evaluación y conversión y
   el cliente recibe denegación para evaluar. En staff, abrir el historial en
   ambos órdenes, comparar el par localizado y leer o descargar el PDF con
   respuestas `200/403/401` para staff, cliente y anónimo. Usar el documento
   separado para edición reversible. En SU, cotejar también el control de staff
   restringido. Aplicar los contratos MCP existentes donde corresponda.

### PA-251 y PA-289

Abrir el ingreso extremo pendiente con los filtros del manifiesto. Cotejar
listado, detalle, recarga y cierre del detalle con el mismo importe exacto y los
mismos filtros. Abrir las tres previsualizaciones, con envío desactivado, y
cancelarlas antes de confirmar. En el caso manual introducir 119,00 COP
recibidos y participaciones de 50,25 y 60,50 COP. Las referencias de reparto
están en `baseline.previews`. Tras cancelar, DevQA coteja saldos, ingresos
derivados, liquidaciones, movimientos, auditoría y avisos, incluido el buzón
capturado localmente. La verificación funcional requiere su propia ventana.
Las pruebas automatizadas se ejecutan en CI sobre el SHA de la entrega.

## Contratación estatal

`create_fake_procurement` integra oportunidades ficticias, cuatro estados de seguimiento, una búsqueda y una alerta inactiva en la actualización general. Sin red ni envíos. Comparte `FAKE_DATA_ALLOWED` y reloj reproducible; `delete_fake_data --confirm` limpia su grafo antes de retirar dueños, preservando configuración y conector.

## Arranque y devolución por evento · PA-391

El paquete de `start` deriva `configuration.json` de la R original y sella
las rutas, SQLite, receta, actores, destinos ficticios y puertos. Después restaura
la plantilla verificada en un archivo nuevo y coteja los selectores del corpus
antes de iniciar los servicios. El criterio `migration_criterion: true`
activa el camino frío. `prepare-version --topology django` prepara la plantilla
de Python y SQLite que también usa Hosting. `prepare-version --topology
nuxt_django` prepara además las dependencias de Node.

| TOPOLOGÍA | RESERVA Y CLIENTE |
|---|---|
| `django` | `"ports": {}`. Cada contexto usa una ruta interna `/api/`, su actor ficticio o `anonymous` y el estado HTTP esperado. `admit` sin archivo de recibo ejecuta el cliente Django de la copia, comprueba autenticación y respuesta y registra su evidencia. |
| `nuxt_django` | `ports.frontend` y `ports.api` distintos. Usa el vínculo y el recibo del navegador titular. Incluye `delivery_id` y `delivery_sha256` en el recibo de `admit`. |
| `hosting_https` | `ports.https` reserva un listener loopback. La entrega identifica la CA privada del ensayo y la huella de su certificado de servidor. Prepara la confianza en el perfil de QA de ese ensayo. Usa un contexto público con ruta `/hosting-fixture/deep`, `/hosting-fixture/other` o `/panel/hosting-fixture`. `bind` identifica la pestaña y devuelve el reto. Carga el documento HTTPS con `qa_context` y `qa_challenge`, lee `X-QA-Browser-Receipt` y coteja la identidad neutra y `/__hosting/state` en el mismo origen. Remite estos datos en el recibo de `admit`. |

`start` publica `delivery.json` una vez después de comprobar datos, contextos y
servicio. Reentregar el mismo intento conserva el identificador y su huella.
El intento siguiente usa otro identificador y la misma R. `admit` emite una
sola L al acreditar todos los contextos. Reenviar un preflight conserva la
respuesta ya registrada. Un recibo distinto para el mismo contexto necesita
la retoma que corresponda al reparto vigente. `report` compara el intervalo con
`<360 s` y la referencia histórica `<300 s`. Informa `N/D` si la incertidumbre
cruza el límite.

`return --receipt` procesa la entrega de uso que emiten QA y Bitácora al
conciliar los efectos y la custodia. El evento incluye reparto, intento, SHA,
copia, entrega, titular, lista de contextos, hora, referencias de evidencia y
custodia, conciliación de efectos y retenciones. El reparto fija el titular
QA en `owner` y el custodio de Bitácora en `return_custodian`. QA deposita su recibo
`qa_release` en `return-evidence/` dentro del intento. Aporta los contextos y
`preflights`, con su huella JSON canónica por contexto admitido. Bitácora
deposita después `custody_acceptance` con `custodian`, `accepted`,
`qa_evidence_sha256`, `effects_reconciled` y `retained`. Ambos llevan las
identidades y huellas de la entrega con sus horas UTC. El evento de devolución
referencia sus nombres y SHA-256 mediante `evidence_ref`, `evidence_sha256`,
`custody_ref` y `custody_sha256`. Usa archivos propios en `0600` generados
con el escritor privado.

El lanzador verifica esas pruebas antes de parar. Registra los grupos propios
y puertos libres en WSL y consulta los puertos en Windows. Un recurso retenido u
ocupado conserva el intento y permite reintentar la devolución. Si se corta la
operación después de registrar L o D, el reenvío reaplica el estado conservando
el primer evento y su hora. Los recibos se conservan en la raíz privada tras
la devolución.

## Lanzador de DEV LISTO por reparto · PA-382

Usa WSL, Git, Python 3.12, Node 22 y una raíz privada (`mktemp -d /var/tmp/projectapp-qa-ready.XXXXXX`). Sirve únicamente una copia del SHA completo, en puertos loopback reservados, con Django en `projectapp.settings_fake_data`. Se conserva el SQLite, correo, almacenamiento y material de autenticación de la copia de cada intento. La instalación QA conserva las huellas del lock de Python y del lock de Node. Para el backend SQLite excluye la línea bloqueada de `mysqlclient` de una copia privada del archivo, y comprueba el resto con `--require-hashes`. La plantilla incluye migraciones acreditadas y carece de usuarios, sesiones y claves.

La preparación adelantada usa `prepare-version`. Su manifiesto da la huella SQLite, el grafo de migraciones, la revisión de los contratos, los locks, el inventario Python, el artefacto de paquetes Node y sus tiempos de construcción. El modo `start --cold` fabrica una versión para ese intento desde el reparto. Instala Node en el propio checkout privado mientras prepara Python y, después de comprobar las dependencias Python, aplica las migraciones. El intento frío conserva ese checkout y verifica sus módulos instalados. El modo normal restaura el archivo de módulos y la plantilla de una versión compatible o la fabrica cuando falta. Declara antes del reparto qué binarios, librerías, cachés de descarga y artefactos existían. Cada intento restaura SQLite en una base propia, genera el corpus con la receta del perfil y registra la identidad del archivo nuevo.

Después de una preparación fría del mismo SHA, `prepare-version --sha "$QA_SHA" --budget-seconds 600 --from-cold-artifact "$QA_COLD_ARTIFACT"` puede recuperar su SQLite de esquema desde la misma raíz privada. Verifica clave de versión, huella, integridad y ausencia de actores o sesiones. El lanzador crea una plantilla independiente y registra la generación fría de origen y sus marcas de preparación. Las dependencias del artefacto reutilizable se cualifican en esa preparación. B04 y staff pueden consumir la misma generación cualificada, con restores, credenciales, corpus y recibos propios.

### Entrada del reparto

Bitácora emite el paquete una vez por la vía autorizada. El siguiente ejemplo muestra los campos del expediente. Usa el UTC y la fuente del reparto efectivo, la revisión exacta, el guion, el titular, las reservas y las condiciones de devolución del acto real. Por defecto el lanzador reserva puertos libres para su instancia. Estabilidad puede indicar los dos puertos autorizados con `--frontend-port` y `--api-port`.

```json
{
  "schema_version": 1,
  "assignment_id": "pa-382-t01-cold",
  "case_id": "pa-382-t01",
  "sha": "<40 caracteres>",
  "assigned_at_utc": "<UTC efectivo en formato ISO con Z>",
  "source": "<referencia nativa del reparto>",
  "script_ref": "<guion autorizado>",
  "modality": "ensayo técnico",
  "owner": "<titular de QA>",
  "slot": "dupla-a",
  "resources": ["origen-reservado-a"],
  "return_condition": "Devolver servicios y copia con recibo",
  "budget_seconds": 600,
  "preexisting_inputs": ["objetos Git", "herramientas Python y Node", "caché de descarga indicada"],
  "profile": "b04",
  "recipe": {"count": 60, "seed": 231, "anchor_date": "2026-12-13"},
  "contexts": [
    {
      "id": "team",
      "browser_ref": "titular-a-equipo",
      "actor": "qa-b04-admin@example.test",
      "mode": "prepare",
      "route": "/es-co{baseline_route}",
      "permissions": {"panel_login": false, "company_accounting": false, "evaluate_requests": true},
      "capabilities": []
    },
    {
      "id": "client",
      "browser_ref": "titular-a-cliente",
      "actor": "qa-b04-client@example.test",
      "mode": "prepare",
      "route": "/es-co{baseline_route}",
      "permissions": {"panel_login": false, "company_accounting": false, "evaluate_requests": false},
      "capabilities": ["file_select", "download"]
    }
  ]
}
```

Si aplica un caso previo, incluir `predecessor` con `assignment_id`, `verdict_ref`, `return_ref` y `returned_at_utc` acreditados. Si el precedente está en el mismo expediente, el lanzador coteja su cierre guardado. Para un precedente externo, el reparto aporta los enlaces y las marcas verificadas por Bitácora. El guion independiente se puede preparar antes. La activación requiere que la dupla y las reservas estén libres. B04 reúne a equipo y cliente en el mismo intento. El guion staff usa su reparto y copia propios. Cada contexto del reparto identifica su navegador, actor y permisos. Para un caso que evalúa el acceso, usar `login`, `register` o `recover` y entregar la precondición anónima.

### Preparar, admitir y devolver

```bash
QA_READY_ROOT=$(mktemp -d /var/tmp/projectapp-qa-ready.XXXXXX)
qa_ready() {
    python3.12 scripts/qa/dev-ready.py --root "$QA_READY_ROOT" --node "$QA_NODE22" "$@"
}

qa_ready prepare-version --sha "$QA_SHA" --budget-seconds 600
qa_ready start --assignment "$QA_DISPATCH_JSON" --attempt intento-1
qa_ready bind --id pa-382-t01-cold --attempt intento-1 --context team --browser-instance "$QA_TEAM_INSTANCE" --prepare-proof-sha256 "$QA_TEAM_PROOF_SHA256"
qa_ready admit --id pa-382-t01-cold --attempt intento-1 --context team --receipt "$QA_TEAM_RECEIPT"
qa_ready bind --id pa-382-t01-cold --attempt intento-1 --context client --browser-instance "$QA_BROWSER_INSTANCE" --prepare-proof-sha256 "$QA_BROWSER_PROOF_SHA256"
qa_ready admit --id pa-382-t01-cold --attempt intento-1 --context client --receipt "$QA_BROWSER_RECEIPT"
qa_ready report --id pa-382-t01-cold
qa_ready return --id pa-382-t01-cold --attempt intento-1 --source "$QA_RETURN_REF" --verdict-ref "$QA_VERDICT_REF"
```

En el recorrido frío, omite la preparación previa y añade `--cold` a `start`. El reparto identifica desde R el directorio privado de intercambio para cada contexto. B04 usa uno para el equipo y otro para el cliente. Staff usa el del actor de Panel. Cada directorio corresponde a una sola combinación de reparto, intento y contexto. Conserva los directorios en `0700` y los archivos en `0600`.

1. **Entregar la ruta.** Estabilidad toma de `$QA_READY_ROOT/assignments/<reparto>/<intento>/context-<id>.json` el origen, la ruta resuelta, la referencia de navegador y el modo. El intercambio identifica actor, copia, intento y comprobador. Para B04 en modo `prepare`, la credencial permanece en el catálogo privado de la copia. Staff conserva su entrega ordinaria. Para `login`, `register` y `recover`, entrega los insumos del guion y conserva la sesión anónima hasta el acto evaluado.
2. **Autorizar la pestaña titular en B04.** QA abre `/__qa/admission` en cada navegador asignado. Comparte en `instancia.json` el identificador y la huella de preparación visibles. Estabilidad coteja actor y `browser_ref` con el contexto, ejecuta `bind` con esos datos y deposita `binding.json` en el intercambio del actor. Cada autorización puede usarse una vez. Mantén abierta la pestaña que mostró la huella hasta completar la admisión.
3. **Preparar y verificar la sesión.** QA pega su `binding.json` en el comprobador y pulsa **Preparar sesión**. El productor autentica al actor ficticio mediante el ingreso de Plataforma y la aplicación aplica la sesión nativa en esa misma entrada del navegador. QA verifica la vista y el permiso de evaluación de cada actor en contextos separados, relee ambos después de recargar y deposita `testigo-b04.json` en cada carpeta. El cliente acredita la descarga y selección del mismo archivo. Staff abre su documento en Panel y deja `testigo-historial.json`.
4. **Admitir y devolver.** QA guarda el resultado de **Comprobar admisión** en `preflight.json` de cada contexto. Estabilidad ejecuta `admit` y el lanzador registra `dev_ready` cuando todos los recibos vigentes coinciden. Si falla la preparación o cambia la pestaña, conserva el punto alcanzado y tramita un intento nuevo con su vínculo, cuando proceda. Registra el cierre de los navegadores y la devolución técnica.

Conserva la hora de `services_available`, el aviso, su recepción, el vínculo y el preflight como marcas distintas. El expediente compartido lleva referencias y huellas saneadas. El catálogo, la prueba privada de la pestaña y la sesión de Plataforma permanecen en sus contextos privados.

Desde el checkout del lanzador, deposita cada objeto JSON desde la vía privada por entrada estándar. Usa el escritor de recibos del lanzador para que `instancia.json` y `preflight.json` nazcan en `0600` y lleguen íntegros a su nombre final. Este ejemplo recibe el destino en el directorio privado del contexto.

```bash
qa_private_json() {
    PYTHONPATH=scripts/qa python3.12 -c '
import json
import sys
from pathlib import Path

from dev_ready_records import private_directory, write_json

destination = Path(sys.argv[1])
private_directory(destination.parent)
write_json(destination, json.load(sys.stdin))
' "$1"
}
```

Ante una interrupción, guarda la espera o fallo con su fuente e intenta devolver los procesos propios con `return --for-retry`. Si falló el arranque y ya liberó sus procesos, se puede volver a ejecutar `start --retry-of intento-1 --attempt intento-2 --reason <causa>` con el mismo reparto. Conserva la primera marca de asignación y verifica de nuevo el navegador. `note --phase wait` guarda un tramo con `--at`, `--until`, `--source` y `--reason`. El registro de primer acto se recibe con `note --phase first_action` tras su ejecución autorizada. `report` devuelve todos los intentos y el tiempo real desde el reparto hasta la primera entrega válida. El recibo conserva una muestra UTC y monotónica del mismo arranque. Si su diferencia o la precisión de origen impiden resolver el umbral, el resultado queda N/D. El informe registra si la entrega quedó por debajo de 300 segundos. Para el cierre de PA-382, este tiempo sirve de referencia. La aceptación requiere la admisión del navegador titular, el aislamiento, la identidad de la copia y la devolución comprobada.

Los registros de fase conservan inicio, fin y duración de checkout, instalaciones, migraciones, empaquetado, restauraciones y generación del corpus. El recibo de versión añade CPU e I/O de las migraciones cuando GNU Time está disponible. `report` informa la espera desde S y el tiempo del preflight de cada contexto. Los tramos solapados se conservan con sus horas para calcular cuánto tardó el recorrido completo.

Las referencias privadas y los logs detallados permanecen en la raíz del ensayo. Entrega fuera de ella los recibos saneados, las marcas UTC, la revisión y la medición por modo. La devolución requiere que los grupos propios de preparación y servicios estén cerrados y ambos puertos del intento estén libres. Un timeout de una etapa detiene sus procesos propios antes del reintento. Si persiste algún proceso, el lanzador conserva su identidad y el bloqueo de la reserva. Una invalidación selecciona otra generación de dependencias y conserva la ruta que utilicen los intentos activos.
