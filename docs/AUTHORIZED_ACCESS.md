# Accesos autorizados

Panel y plataforma conservan contraseña y añaden código por correo y Google. Ningún login registra usuarios. El estado `User.is_active` es la autoridad de habilitación; el panel también exige `is_staff`. Clientes comerciales/proyectos no conceden acceso por existir. Accesos permite registrar un cliente sin proyecto ni habilitación, y habilitarlo después. Invitar a un cliente desde la plataforma sí lo habilita, porque el correo lleva una contraseña temporal. Los controles anteriores reutilizan la misma autoridad. Las APIs existentes de administradores de plataforma conservan sus permisos sobre clientes; el módulo Accesos exige sesión staff. El equipo administra clientes; sólo superusuarios administran equipo, con protección contra autobloqueo y último superusuario.

El acceso exige un perfil de cuenta preexistente. Los flujos de alta y su señal de confirmación ya lo provisionan; la autenticación no crea perfiles ni recupera cuentas incompletas. Una sesión antigua sin versión se valida como versión cero contra el perfil vigente.

## Código y Google

`GET /api/auth/config/` prepara CSRF y navegador y publica el ID de cliente Google (público). `POST /api/auth/{panel|platform}/{email-request|email-verify|google-challenge|google-verify}/` exige CSRF. Solicitar código o preparar Google exige el captcha vigente; verificar usa el desafío ligado al navegador. La respuesta pública de solicitud es genérica.

Código: seis dígitos generados con secrets, diez minutos, cinco intentos, una utilización, sustitución global entre superficies. Se conserva HMAC con clave del servidor; el worker Huey sólo recibe el identificador y genera el código en memoria. No hay código en argumentos persistidos. Cada desafío liga identidad, versión de acceso, navegador y superficie. Emisión: 60 segundos entre envíos, cinco por correo/15 minutos, 30 por IP/15 minutos. Los buckets DB compartidos se bloquean en orden estable. La limpieza diaria retira desafíos y buckets antiguos; no retira auditoría.

Recuperación de contraseña: código de seis dígitos, diez minutos, cinco intentos y una utilización. El pedido contesta enseguida y hace lo mismo con cualquier dirección: una consulta, una tarea y un pase. El pase lleva la dirección escrita y un sello de la cuenta y de su versión de acceso, distinto en cada pase, que sólo comprueba el servidor. El código lo emite y lo manda el worker Huey, que sólo recibe el identificador de la cuenta. Emisión: 60 segundos entre envíos y cinco códigos por cuenta y hora, contados en la base con la cuenta bloqueada; el correo sale después de soltarla, y recién entonces el código sirve y reemplaza al anterior. Al llegar al límite la respuesta pública no cambia y el último código enviado sigue vigente hasta vencer. Un envío fallido no consume el límite ni anula ese último código, y queda en el historial de correos. Un código que no sirve tiene una sola respuesta, sin el motivo ni los intentos que quedan. El ingreso con contraseña, con código o con Google no depende de este límite.

Google Identity Services verifica firma/audiencia/emisor/expiración, email_verified y nonce de cinco minutos consumido mediante escritura condicional. Admite Gmail y Workspace con hd. Vincula sub sólo con correo local habilitado y único. No descarga avatares ni pide acceso a Gmail. El primer acceso por código/Google verifica correo, completa onboarding, invalida contraseña temporal y conserva el requisito de perfil. Contraseñas definitivas permanecen. Recuperación permite establecer una contraseña opcional. Si la cuenta todavía no había entrado, recuperarla es su primer acceso por código: verifica correo, completa onboarding y conserva la contraseña recién elegida.

Referencia: [validación oficial de Google ID tokens](https://developers.google.com/identity/gsi/web/guides/verify-google-id-token), incluida la autoridad del correo de Gmail/Workspace y el identificador estable sub.

La versión de acceso invalida sesiones y JWT/refresh anteriores cuando cambia identidad, contraseña, habilitación o permisos; desvincular Google también revoca. Sesiones/tokens anteriores a esta versión se consideran versión cero. Deshabilitar y reactivar no recupera las sesiones previas.

El ingreso nativo toma la versión vigente del perfil al crear la sesión. Las cuentas sin perfil no obtienen autoridad de recuperación: reciben la misma respuesta neutra que un correo no registrado, sin código ni envío.

## Administración y MCP

`/panel/access`: clientes/equipo, búsqueda, dropdowns combinables, vistas guardadas, orden, paginación y actividad. API con sesión/CSRF: `/api/accounts/access/` GET/POST y `/api/accounts/access/{user_id}/` GET/PATCH. Crear recibe nombre/correo/empresa; el PATCH sólo acepta enabled y unlink_google. La actividad está paginada por cuenta y conserva fecha, acción, método, superficie, IP y navegador sin credenciales.

MCP projects incorpora list_accesses, get_access, create_client_access y change_access (sensible). Usa el actor y la confirmación del conector, los servicios del panel y esquemas cerrados. El catálogo no expone desafíos, huellas ni identificadores privados Google.

La fusión de clientes conserva auditoría y desafíos con su usuario original; los códigos del usuario retirado dejan de servir. Una identidad Google vinculada bloquea la fusión hasta desvincularla expresamente desde Accesos. Los datos de demostración no fabrican desafíos, límites de solicitudes, identidades Google ni eventos de seguridad.

## Correo y despliegue

El gateway aplica por canal una excepción obligatoria para login_code, client_invitation, admin_invitation, verification_code_* y magic_link. Entrega sólo al destinatario primario, sin copias. El snapshot se genera desde una constancia neutra antes de SMTP. El escritor adicional del historial también neutraliza cuerpo/metadatos. Historial, adjuntos y reenvío rechazan canales protegidos aunque el registro sea histórico. No se elimina evidencia histórica ni se retiran copias de buzones previos. password_changed conserva copias porque no contiene credenciales.

Aplicar la migración aditiva accounts.0091 por el deploy, nunca desde un worktree. Configurar GOOGLE_OAUTH_CLIENT_ID propio de ProjectApp y sus orígenes HTTPS autorizados en Google; no reutilizar configuración de GM ni los proyectos base. No requiere client secret para el flujo GIS de ID token. Sin configuración Google queda deshabilitado y siguen disponibles código/contraseña. Mantener captcha de producción.

La IP de cada pedido es la que nginx agrega al final de X-Forwarded-For. Sale de `content.utils.get_client_ip`, y los límites por visitante cuentan la misma (`NUM_PROXIES`, en los ajustes de REST_FRAMEWORK). No hay nada que configurar: Django sólo escucha en un socket local, detrás de nginx. Si se suma otro proxy delante, cambiar los 2 lugares. No registrar cuerpos de solicitudes de /api/auth/ en observabilidad o proxies. Reiniciar aplicación y Huey tras desplegar. Verificar en staging ingreso por los tres métodos y revocación antes de activar en producción.
