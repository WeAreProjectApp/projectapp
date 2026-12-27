export default {
  title: 'Data model',
  loadError: 'We could not load the data model.',
  retry: 'Retry',
  empty: 'This project does not have a data model yet.',
  emptyHint: 'Upload a JSON file with the entities to get started.',
  columns: {
    entity: 'Entity', description: 'Description', keyFields: 'Key fields', relationship: 'Relationship',
  },
  upload: {
    submit: 'Upload data model', submitting: 'Uploading...',
    detected: '{count} entity found: {names} | {count} entities found: {names}',
    success: 'Data model updated.',
    error: 'We could not upload the data model.',
    rejected: 'Entity #{number}, in "{field}": {reason}',
  },
  template: {
    copy: 'Copy template', copied: 'Copied', download: 'Download template',
    error: 'We could not get the template.',
    copyError: 'We could not copy the template. You can download it.',
  },
  validation: {
    json: 'Invalid JSON: {reason}',
    entities: 'The JSON must have an "entities" key with an array.',
    name: 'Entity #{number} must have a "name" field (string).',
    text: 'Entity #{number}: "{field}" must be text.',
  },
}
