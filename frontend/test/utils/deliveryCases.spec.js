import { nextCase, progressOf, turnOf } from '~/utils/deliveryCases'

const row = (key, status, stage = 1) => ({ key, delivery: status && { status, stage_id: stage } })
const axis = { subcategories: [{ requirements: ['a', 'b'] }, { requirements: ['c', 'd', 'e'] }] }
const outline = { requirements: [row('a', 'approved'), row('b', 'in_review'), row('c', 'rejected'), row('d', 'in_review', 2), row('e', 'pending')] }

it.each([['in_review', 'client'], ['objected', 'team'], ['rejected', 'team'], ['approved', ''], ['pending', '']])('a case in %s waits for «%s»', (status, who) => {
  expect(turnOf(status)).toBe(who)
})

// Lo que falta y lo hecho siempre suman todo lo publicado. Un borrador no cuenta.
it('counts every published case once', () => {
  expect(progressOf([...outline.requirements, row('f', null)])).toEqual({ approved: 1, client: 2, team: 1, total: 4 })
})

it.each([
  ['the first one', {}, 'b'], ['the one after another', { after: 'b' }, 'd'], ['the first again at the end', { after: 'd' }, 'b'],
  ['one of a stage', { stage: 2 }, 'd'], ['one for the team', { turn: 'team' }, 'c'],
])('finds %s in reading order', (_name, options, found) => {
  expect(nextCase(outline, axis, options)).toBe(found)
})

it.each([['the only one that waits', { requirements: [row('b', 'in_review')] }, { after: 'b' }], ['a stage without any', outline, { stage: 9 }]])('finds none after %s', (_name, source, options) => {
  expect(nextCase(source, axis, options)).toBe('')
})
