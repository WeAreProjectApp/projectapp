### Platform: reportar y seguir bugs de proyecto

El cliente puede reportar un bug general aunque no existan guías publicadas. Si
elige una entrega, el ticket conserva contrato, otrosí, alcance, fase, etapa,
publicación, ronda y versión del requerimiento originales. Los datos, pasos,
resultado esperado/real, entorno, pantallazo y comentarios permanecen en el ticket.

Entrada después de iniciar sesión: `/es-co/platform/projects`; abrir el proyecto,
la pestaña Bugs y el ticket mediante la interfaz.

Para PA-229, DevQA identificó el requerimiento publicado 80 del proyecto 1:
título sin espacios de 300 caracteres. Los requerimientos 1 y 2 comparten
su contrato y etapa. La reprueba debe identificar el título completo con el
selector cerrado en móvil y escritorio; ver sólo su inicio no acredita el caso.

| Resultado | Interacción | Evidencia esperada |
|---|---|---|
| display | Abrir Bugs desde un proyecto y consultar el detalle. | Origen general, publicado o legado; respuestas, PDFs e historia visibles según el rol. |
| display | Leer la guía «Cómo reportar un problema» y plegarla. | Tres líneas: qué contar, qué adjuntar y qué pasa después. Queda plegada para quien la cerró. |
| display | Elegir una entrega y cerrar el selector, incluso entre opciones de la misma etapa. | Nombre completo del requerimiento visible debajo del selector, seguido del contrato y la etapa. Cambiar o limpiar la selección actualiza el resumen. |
| success | Reportar con título, sin guía seleccionada. | Bug general reportado; no se exige contrato ni etapa. |
| success | Llegar desde «Reportar un problema», en un caso del levantamiento. | El formulario se abre con el código y el título del caso; el reporte es general, sin entrega. El entorno es «Staging», o «Producción» si el proyecto está Activo o Completado. |
| success | Enviar o cerrar un reporte que venía de un enlace y abrir otro. | El segundo empieza vacío, con «Producción» como entorno. La dirección queda limpia: recargar no abre el formulario. |
| success | Reportar desde una entrega publicada. | La guía autocompleta los datos vacíos; queda congelada la publicación seleccionada. |
| success | El equipo responde y marca «Resuelto por equipo». | Respuesta y documentos opcionales quedan en la historia; no cambia ninguna aprobación. |
| success | Seleccionar fuentes, preparar y verificar borrador, revisar texto final y guardar. | Citas verificadas por el motor compartido; conclusión de alcance pública y procedencia privada conservada. |
| success | El cliente explica «Sigue fallando». | Comentario público y reapertura a Reportado; se conservan respuestas anteriores. |
| error | Enviar sin título o reabrir sin explicación. | Validación visible; el estado no cambia. |
| error | Usar un documento, contrato o requerimiento de otro contexto. | Rechazo sin guardar respuesta, adjunto ni cambio de estado. |
| error | Guardar sin revisión humana o con conversación/versiones antiguas. | No se crea respuesta ni cambia el estado; preparar un contexto actualizado. |
| failure | Responder, evaluar o reabrir cuando otra persona ya escribió en el ticket. | Rechazo visible; el ticket se actualiza solo y el texto queda para volver a enviarlo. |
| failure | Fallar la API o la descarga. | Error visible y datos anteriores conservados; el cliente puede recargar y reintentar. |

El administrador puede evaluar, comentar y archivar. El cliente sólo opera sus
proyectos y no recibe notas ni adjuntos internos. Un PDF se descarga mediante JWT
y conserva los bytes adjuntos aunque el documento fuente cambie después. El
pantallazo también se pide con la sesión: lo ve quien puede leer el ticket, y si
no carga, el detalle lo dice.

La revisión contractual usa el motor de P3. Sin contrato o fuentes suficientes,
el resultado sigue indeterminado; preparar no modifica estados. El cliente no
recibe fuentes, citas ni contexto privado de autoría. La ruta global
`/platform/bugs` redirige a proyectos.

Código: `frontend/pages/platform/projects/[id]/bugs.vue`, componentes
`frontend/components/platform/issues/`, servicios `backend/accounts/services/issue_*.py`.
