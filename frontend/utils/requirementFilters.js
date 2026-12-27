const states = { pendiente: 'pending', revision: 'in_review', aprobado: 'approved', objetado: 'objected', rechazado: 'rejected' }
const list = value => (Array.isArray(value) ? value : [value]).filter(Boolean).flatMap(v => String(v).split(','))
const id = value => Number.isSafeInteger(Number(value)) && Number(value) > 0 ? Number(value) : undefined

export function readRequirementFilters(query) {
  const group = String(query.ver || 'stage')
  return {
    group_by: group, phase_id: id(query.fase), stage_id: id(query.etapa),
    status: list(query.estado).map(key => states[key] || key).filter(key => Object.values(states).includes(key)),
    text: String(query.buscar || ''), uncategorized: query.sin === '1', page: id(query.pagina) || 1,
    subcategories: list(query.sub).map(value => {
      const [category, subcategory] = value.includes('.') ? value.split('.') : [group.replace(/^category:/, ''), value]
      return { category, subcategory }
    }),
  }
}

const KEYS = ['ver', 'fase', 'etapa', 'estado', 'buscar', 'sin', 'sub', 'pagina']
export const hasRequirementFilters = query => KEYS.some(key => Boolean(query?.[key]))

export function requirementUrl(query, filters) {
  const next = { ...query }
  for (const key of KEYS) delete next[key]
  if (filters.group_by !== 'stage') next.ver = filters.group_by
  if (filters.phase_id) next.fase = String(filters.phase_id)
  if (filters.stage_id) next.etapa = String(filters.stage_id)
  if (filters.status.length) next.estado = filters.status.map(state => Object.keys(states).find(k => states[k] === state)).join(',')
  if (filters.text) next.buscar = filters.text
  if (filters.uncategorized) next.sin = '1'
  if (filters.page > 1) next.pagina = String(filters.page)
  if (filters.subcategories.length) next.sub = filters.subcategories.map(pair =>
    pair.category === filters.group_by ? pair.subcategory : pair.category + '.' + pair.subcategory).join(',')
  return next
}

export const stateLabels = { pending: 'Pendiente', in_review: 'En revisión', approved: 'Aprobado', objected: 'Con observaciones', rejected: 'Rechazado' }
export const normalize = text => String(text).normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()
export function highlighted(text, search) {
  const value = String(text || '')
  const needle = normalize(search).trim()
  if (!needle) return [value]
  const haystack = normalize(value)
  const parts = []
  let offset = 0
  while (offset < value.length) {
    const index = haystack.indexOf(needle, offset)
    if (index < 0) break
    parts.push(value.slice(offset, index), value.slice(index, index + needle.length))
    offset = index + needle.length
  }
  return [...parts, value.slice(offset)]
}
