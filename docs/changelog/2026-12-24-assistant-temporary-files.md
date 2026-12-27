# Un solo lugar y un solo plazo para los archivos temporales del asistente

Lo que el asistente sube con `begin_upload` y lo que recibe (descargas y
exportaciones) se guarda en almacenamiento privado, en `mcp-temporary/`, y se
retira solo cuando vence: a los quince minutos, o a la hora si es un video. Vale
también para un archivo que una herramienta ya usó, porque el documento, el
recurso o el adjunto que creó guarda su propia copia.

Ningún conector cambia de versión: nombres, argumentos y respuestas son los
mismos. Un `asset_id` se puede usar, y volver a mandar en la misma petición,
durante el mismo plazo.
