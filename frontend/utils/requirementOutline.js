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

/** The levels above a requirement that have data, from the closest one to the general one. */
export function inheritedLevels(requirement, dimensions, general) {
  const axes = new Map(dimensions.map(axis => [axis.key, axis]))
  const levels = []
  for (const tag of requirement.categories) {
    const sub = axes.get(tag.category)?.subcategories.find(node => node.key === tag.subcategory)
    if (sub?.test_data.length) levels.push({ id: `${tag.category}/${tag.subcategory}`, node: sub, entries: sub.test_data })
  }
  for (const key of new Set(requirement.categories.map(tag => tag.category))) {
    const axis = axes.get(key)
    if (axis?.test_data.length) levels.push({ id: key, node: axis, entries: axis.test_data })
  }
  if (general.length) levels.push({ id: 'general', node: null, entries: general })
  return levels
}

const dataText = entries => entries.map(entry => `${entry.label} ${entry.value}`).join('\n')

function requirementText(row) {
  return [
    row.id, row.title, row.description, row.expected_result,
    ...row.roles.flatMap(role => [role.name, role.actions, role.visibility]),
    ...row.workflows.flatMap(flow => [flow.trigger, flow.note, ...flow.steps]),
    dataText(row.test_data),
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
