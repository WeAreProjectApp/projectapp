# Adjuntos privados en el historial común de correos

La captura común conserva cuerpo y adjuntos antes del transporte. Todo adjunto
nuevo se escribe en el storage `private`, bajo
`private-email-history/<delivery_id>/`. No hay una opción para guardarlo en otro
lugar: no la reciben los llamadores del gateway, los formularios, las cargas de
archivos ni los schemas MCP.

El nombre persistido permite resolver ese mismo storage después de volver a
consultar la fila. Las rutas de descarga del historial mantienen su autorización
administrativa y entregan los bytes retenidos mediante `FileResponse`. Un archivo
privado ausente nunca se busca en el storage público.

Los adjuntos históricos con prefijo `email-history/` se siguen leyendo de su
storage original: no se mueve ningún archivo. Al reenviar uno de esos correos, la
copia del nuevo envío queda privada.

El campo sigue siendo `models.FileField` con el mismo contrato de migración.
La selección del storage utiliza únicamente un `FieldFile` específico y el
prefijo persistido, sin columnas ni migraciones nuevas.

La regresión focal vive en
`backend/content/tests/services/test_email_snapshot_private_attachments.py`:
captura privada, lectura después de recarga, descarga autorizada y rechazo
anónimo, reenvío privado, lectura y reenvío de un adjunto histórico, y limpieza
cuando la captura falla antes del transporte. Las pruebas usan correo en memoria
y archivos temporales; no contactan SMTP.
