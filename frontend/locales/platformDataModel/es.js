export default {
  title: 'Modelo de datos',
  loadError: 'No pudimos cargar el modelo de datos.',
  retry: 'Reintentar',
  empty: 'No hay modelo de datos definido para este proyecto.',
  emptyHint: 'Sube un JSON con las entidades para empezar.',
  columns: {
    entity: 'Entidad', description: 'Descripción', keyFields: 'Campos clave', relationship: 'Relación',
  },
  upload: {
    submit: 'Subir modelo de datos', submitting: 'Subiendo...',
    detected: '{count} entidad detectada: {names} | {count} entidades detectadas: {names}',
    success: 'Modelo de datos actualizado correctamente.',
    error: 'No pudimos subir el modelo de datos.',
    rejected: 'La entidad #{number}, en "{field}": {reason}',
  },
  template: {
    copy: 'Copiar plantilla', copied: 'Copiado', download: 'Descargar plantilla',
    error: 'No pudimos obtener la plantilla.',
    copyError: 'No pudimos copiar la plantilla. Puedes descargarla.',
  },
  validation: {
    json: 'JSON inválido: {reason}',
    entities: 'El JSON debe contener una clave "entities" con un array.',
    name: 'La entidad #{number} debe tener un campo "name" (string).',
    text: 'La entidad #{number}: "{field}" tiene que ser un texto.',
  },
}
