/** Reading helpers for the ordered discovery. No markup here: only what goes where. */
import { Marked } from 'marked'
import { normalize } from '~/utils/requirementFilters'

/** HTML written in a requirement is text: these tokenizers would turn it into markup. */
const reader = new Marked({ gfm: true, breaks: true, tokenizer: { html() {}, tag() {} } })
export const readText = source => reader.lexer(String(source ?? ''))

const EMAIL = /^[\w.+-]+@[\w-]+(?:\.[\w-]+)+$/
const PASSWORD_NAMES = ['contrasena', 'clave', 'password']
/** A box with more data than these starts folded. */
export const FOLD_AFTER = 6

export const kindOf = text => (EMAIL.test(text) ? 'email' : /^https?:\/\//i.test(text) ? 'link' : 'code')
/** A lone asterisk is read as italics. Between backticks, in bold or as a bullet it is safe. */
export const losesAsterisks = value => /\*/.test(String(value ?? '')
  .replace(/`[^`\n]*`/g, '').replace(/\*\*[^*\n]+\*\*/g, '').replace(/^\s*\*\s/gm, ''))
export const isPasswordName = label => PASSWORD_NAMES.includes(normalize(label).trim())

const DISCOVERY_FIELDS = ['requirements_discovery', 'requirement_cases', 'requirement_test_data', 'requirements_visibility']
/** The history of a discovery keeps marks as its values. What people read is the sentence that goes with them. */
export const isDiscoveryChange = log => DISCOVERY_FIELDS.includes(log.field_name)

/** What a previous client of the project left. Only the team reads it. */
export const isApart = key => String(key ?? '').startsWith('cliente-anterior-')
/** Whether a new case can start in a group. The server classifies nothing in an archived one. */
export const takesCases = (axis, node) => Boolean(node.key) && !axis.archived && !node.archived && !isApart(axis.key)

/** Category names follow the language of the page and fall back to the shared one. */
export const localName = (node, locale) => (String(locale).startsWith('en') ? node.name_en : node.name_es) || node.name || ''

/** Data that are read together. Consecutive data with the same name share it. */
export function dataGroups(entries) {
  const groups = []
  for (const entry of entries) {
    if (groups.at(-1)?.group !== entry.group) groups.push({ group: entry.group, rows: [] })
    const { rows } = groups.at(-1)
    if (entry.label && rows.at(-1)?.label === entry.label) rows.at(-1).entries.push(entry)
    else rows.push({ label: entry.label, entries: [entry] })
  }
  return groups
}

/** The upper data that a requirement points to, together when they come from the same level. */
export function usedGroups(requirement, dimensions) {
  const groups = []
  for (const entry of requirement.uses || []) {
    const { category, subcategory } = entry.from
    const id = [category, subcategory].filter(Boolean).join('/') || 'general'
    if (groups.at(-1)?.id !== id) {
      const axis = dimensions.find(node => node.key === category)
      const sub = subcategory && axis?.subcategories.find(node => node.key === subcategory)
      groups.push({ id, node: category ? entry.from : null, whole: Boolean(category && !subcategory), count: sub?.count || 0,
        hiddenIn: axis?.client_visible === false ? axis : null, entries: [] })
    }
    groups.at(-1).entries.push(entry)
  }
  return groups
}

/**
 * Every upper level with data that a requirement can point to. An internal category has nothing to test with: there
 * only what the requirement already uses (``kept``) is listed, so that somebody can take it away.
 */
export const upperLevels = (outline, kept = []) => [
  { id: 'general', name: 'Datos generales', entries: outline.general },
  ...outline.dimensions.filter(axis => axis.key).flatMap(axis => [
    { id: axis.key, name: axis.name, entries: axis.test_data },
    ...axis.subcategories.map(sub => ({ id: `${axis.key}/${sub.key}`, name: `${axis.name} › ${sub.name}`, entries: sub.test_data })),
  ].map(level => (axis.client_visible === false
    ? { ...level, hidden: true, entries: level.entries.filter(entry => kept.includes(entry.id)) } : level))),
].filter(level => level.entries.length)

/** The levels above a requirement that have more data, from the closest one to the general one. */
export function inheritedLevels(requirement, dimensions, general) {
  const axes = new Map(dimensions.map(axis => [axis.key, axis]))
  const shown = new Set((requirement.uses || []).map(entry => entry.id))
  const levels = []
  for (const tag of requirement.categories) {
    const sub = axes.get(tag.category)?.subcategories.find(node => node.key === tag.subcategory)
    if (sub?.test_data.length) levels.push({ id: `${tag.category}/${tag.subcategory}`, node: sub, whole: false, count: sub.count, entries: sub.test_data })
  }
  for (const key of new Set(requirement.categories.map(tag => tag.category))) {
    const axis = axes.get(key)
    if (axis?.test_data.length) levels.push({ id: key, node: axis, whole: true, count: 0, entries: axis.test_data })
  }
  if (general.length) levels.push({ id: 'general', node: null, entries: general })
  // What the requirement already shows whole is not offered again.
  return levels.map(level => ({ ...level, entries: level.entries.filter(entry => !shown.has(entry.id)) }))
    .filter(level => level.entries.length)
}

const dataText = entries => entries.map(entry => `${entry.label} ${entry.value}`).join('\n')

function requirementText(row) {
  return [
    row.id, row.title, row.description, row.expected_result,
    ...row.roles.flatMap(role => [role.name, role.actions, role.visibility]),
    ...row.workflows.flatMap(flow => [flow.trigger, flow.note, ...flow.steps]),
    dataText([...row.test_data, ...(row.uses || [])]),
  ].join('\n')
}

/** Every word must appear, in any order and without minding accents. */
export function matcher(search) {
  const words = normalize(search).split(/\s+/).filter(Boolean)
  return text => {
    const target = words.length ? normalize(text) : ''
    return words.every(word => target.includes(word))
  }
}

/** One dimension, filtered by phase and search, with whole requirements and references resolved. */
export function visibleDimension(outline, axisKey, { phase = null, search = '' } = {}) {
  const axis = outline.dimensions.find(node => node.key === axisKey) || outline.dimensions[0]
  if (!axis) return null
  const matches = matcher(search)
  const filtering = Boolean(search.trim())
  const rows = new Map(outline.requirements
    .filter(row => (!phase || row.proposal_id === phase) && (!filtering || matches(requirementText(row))))
    .map(row => [row.key, row]))
  const nodes = axis.subcategories.map(node => {
    const requirements = node.requirements.map(key => rows.get(key)).filter(Boolean)
    const references = node.references.map(key => rows.get(key)).filter(Boolean)
    const dataFound = filtering && node.test_data.length > 0 && matches(dataText(node.test_data))
    return { ...node, requirements, references, dataFound, shown: requirements.length + references.length }
  }).filter(node => node.shown || node.dataFound || (!filtering && !phase))
  return {
    ...axis, nodes, shown: rows.size,
    dataFound: filtering && axis.test_data.length > 0 && matches(dataText(axis.test_data)),
    generalFound: filtering && outline.general.length > 0 && matches(dataText(outline.general)),
  }
}

/** Where a shared link points: the place that shows the requirement whole. */
export function placeOf(axis, key) {
  return axis?.subcategories.find(node => node.requirements.includes(key)) ?? null
}
