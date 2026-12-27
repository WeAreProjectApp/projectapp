import { mount } from '@vue/test-utils'
import DeliveryStages from '~/components/platform/delivery/DeliveryStages.vue'
import { outlineI18n } from '../../helpers/requirementOutline'

const row = (status, extra = {}) => ({ id: 20, key: 'REQ-002', review_status: status, ...extra })
const stage = (rows, extra = {}) => ({ id: 3, title: 'Préstamos', status: 'in_review', editorial_status: 'published', publication_id: 2, requirements: rows, moves: {}, closure_emails: 0, ...extra })
let wrapper
function render(...stages) {
  global.useI18n = () => outlineI18n()
  wrapper = mount(DeliveryStages, { props: { stages }, global: { stubs: { teleport: true, DeliveryClosureEmail: { props: ['stage'], template: '<p>Correo de {{ stage.title }}</p>' } } } })
}
const find = id => wrapper.find(`[data-testid="${id}"]`)
afterEach(() => { wrapper.unmount(); delete global.useI18n })

// Otra ronda sólo cuando hay algo nuevo o corregido que llevarle al cliente.
it.each([['pending', true], ['objected', true], ['rejected', true], ['in_review', false], ['approved', false]])('with a case %s offers another round: %s', (status, offered) => {
  render(stage([row('approved'), row(status)]))
  expect(find('delivery-publish-3').exists()).toBe(offered)
})

it('publishes a draft for the first time', async () => {
  const draft = stage([row('pending')], { editorial_status: 'draft', publication_id: null, status: 'pending' })
  render(draft)
  expect(find('delivery-publish-3').text()).toBe('Publicar para revisión')
  await find('delivery-publish-3').trigger('click')
  expect(wrapper.emitted('publish')).toEqual([[draft]])
})

// Un caso retirado del levantamiento conserva su respuesta, y no cuenta ni pide otra ronda.
it('does not count what was withdrawn', () => {
  render(stage([row('approved'), row('objected', { case: { withdrawn: true } })], { status: 'approved', moves: { withdrawn: 1 } }))
  expect(wrapper.findAll('li').map(line => line.text())).toEqual(['1 caso', '1 se retiró del levantamiento'])
  expect(find('delivery-publish-3').exists()).toBe(false)
  expect(find('delivery-closure-email-open-3').exists()).toBe(true)
})

it('says nothing about what did not move', () => {
  render(stage([row('in_review')]))
  expect(wrapper.findAll('li').map(line => line.text())).toEqual(['1 caso'])
})

// Una versión nueva reabre la entrega. Los correos que ya salieron se pueden leer.
it.each([['approved', 0, true], ['in_review', 2, true], ['in_review', 0, false]])('with the delivery %s and %i emails opens them: %s', (status, sent, offered) => {
  render(stage([row(status)], { status, closure_emails: sent }))
  expect(find('delivery-closure-email-open-3').exists()).toBe(offered)
})

it('opens the emails of that delivery', async () => {
  render(stage([row('approved')], { status: 'approved' }))
  await find('delivery-closure-email-open-3').trigger('click')
  expect(wrapper.text()).toContain('Correo de Préstamos')
})
