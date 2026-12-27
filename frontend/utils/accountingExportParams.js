/**
 * Relation filters shared by the lists of incomes and hostings. The server reads
 * them alike: comma-separated ids, or `none` for the rows without one.
 */
export const RELATION_EXPORT_PARAMS = { clients: 'client', projects: 'project' };

/**
 * Map the page's local filter state to the server-side query params of
 * the accounting list/export endpoints (mapping: localKey -> serverKey).
 * Empty values are skipped; arrays join with commas (multi choice → OR).
 */
export function buildExportParams(filters, mapping) {
  const params = {};
  for (const [localKey, serverKey] of Object.entries(mapping)) {
    const value = filters[localKey];
    if (value === '' || value === null || value === undefined) continue;
    if (Array.isArray(value)) {
      if (value.length) params[serverKey] = value.join(',');
      continue;
    }
    params[serverKey] = String(value);
  }
  return params;
}
