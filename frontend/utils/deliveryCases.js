/** What is left to do with the cases of a delivery. No markup here: only who moves next, how many and in which order. */
const TURNS = { in_review: 'client', objected: 'team', rejected: 'team' }

/** Who has to move now. An approved case, or one that nobody published, waits for no one. */
export const turnOf = status => TURNS[status] || ''

/** Three numbers that always add up to every published case. */
export function progressOf(requirements) {
  const count = { approved: 0, client: 0, team: 0, total: 0 }
  for (const { delivery } of requirements) {
    if (!delivery || delivery.status === 'pending') continue
    count.total += 1
    count[delivery.status === 'approved' ? 'approved' : turnOf(delivery.status)] += 1
  }
  return count
}

/** The cases in the order in which one category shows them, each one where it is whole. */
export const readingOrder = axis => (axis ? axis.subcategories.flatMap(node => node.requirements) : [])

/** The next case that waits for somebody, after another one and starting over at the end. */
export function nextCase(outline, axis, { turn = 'client', after = '', stage = null } = {}) {
  const rows = new Map(outline.requirements.map(row => [row.key, row.delivery]))
  const order = readingOrder(axis)
  const from = order.indexOf(after) + 1
  return [...order.slice(from), ...order.slice(0, from)].find((key) => {
    const place = rows.get(key)
    return key !== after && place && turnOf(place.status) === turn && (!stage || place.stage_id === stage)
  }) || ''
}
