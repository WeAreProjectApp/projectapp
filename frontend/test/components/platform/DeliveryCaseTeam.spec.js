import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import DeliveryCaseTeam from '~/components/platform/delivery/DeliveryCaseTeam.vue'
import { usePlatformDeliveryStore } from '~/stores/platform-delivery'
import { resolveProposalSection } from '~/utils/proposalNavigation'
import { outlineI18n, requirement } from '../../helpers/requirementOutline'

const said = (decision, message = '') => ({ decision, message, version: 1, by: 'Nora Díaz', at: '2026-12-20T15:00:00Z', is_external: false })
let wrapper, store
function render(delivery = {}, place = {}) {
  global.useI18n = () => outlineI18n()
  global.useLocalePath = () => to => `/es-co${to.path}?${new URLSearchParams(to.query)}`
  setActivePinia(createPinia())
  store = usePlatformDeliveryStore()
  store.sendMessage = jest.fn().mockResolvedValue({ success: true })
  store.leaveOut = jest.fn().mockResolvedValue({ success: true })
  wrapper = mount(DeliveryCaseTeam, {
    props: { projectId: 5, place: { id: 20, messages: [], ...place }, requirement: requirement('REQ-002', 'Reservar un libro', {
      delivery: { requirement_id: 20, stage_id: 3, stage: 'Préstamos', status: 'in_review', version: 1, edition: 1, answer: null, changed: null, ...delivery } }) },
    global: { stubs: { teleport: true, NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } } },
  })
}
const find = id => wrapper.find(`[data-testid="delivery-case-${id}"]`)
afterEach(() => { wrapper.unmount(); delete global.useI18n; delete global.useLocalePath })

it('shows who answered, when and why', () => {
  render({ status: 'rejected', answer: said('rejected', 'No aparece el botón.') })
  expect(find('answer').text()).toContain('Nora Díaz lo rechazó:')
  expect(find('answer').text()).toContain('Dom, 20 dic 2026, 10:00')
  expect(find('answer').get('blockquote').text()).toBe('Su motivoNo aparece el botón.')
})

// Lo que es sólo del equipo se reconoce antes de leerlo.
it('tells an internal note from what the client reads', () => {
  render({}, { messages: [
    { id: 1, message: 'Ya dice tres días.', actor_name: 'Laura Gil', created_at: '2026-12-21T10:00:00Z', is_internal: false },
    { id: 2, message: 'Falta revisarlo.', actor_name: 'Laura Gil', created_at: '2026-12-21T11:00:00Z', is_internal: true }] })
  expect(wrapper.findAll('[data-testid="delivery-case-message"]').map(message => message.text().includes('Nota interna del equipo'))).toEqual([false, true])
})

it.each([['a reply for the client', false], ['an internal note', true]])('sends %s from the case', async (_what, internal) => {
  render({ status: 'objected', answer: said('objected', 'Falta el plazo.') })
  await find('reply').trigger('click')
  await find('reply-text').setValue('  Ya dice tres días.  ')
  await wrapper.get('input[type="checkbox"]').setValue(internal)
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(store.sendMessage).toHaveBeenCalledWith({ level: 'requirement', target_id: 20, message: 'Ya dice tres días.', is_internal: internal })
  expect(wrapper.find('form').exists()).toBe(false)
})

it('keeps the reply that could not be sent', async () => {
  render()
  store.sendMessage.mockResolvedValue({ success: false, message: 'No se pudo guardar.' })
  await find('reply').trigger('click')
  await find('reply-text').setValue('Ya dice tres días.')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(wrapper.text()).toContain('No se pudo guardar.')
  expect(find('reply-text').element.value).toBe('Ya dice tres días.')
})

it('does not send an empty reply', async () => {
  render()
  await find('reply').trigger('click')
  await wrapper.get('form').trigger('submit')
  expect(wrapper.text()).toContain('Escribe un mensaje.')
  expect(store.sendMessage).not.toHaveBeenCalled()
})

// El texto se cambia en el levantamiento, así que el enlace abre allá ese caso.
it.each([
  ['a case in review', {}, 'Cambiarlo en el levantamiento'],
  ['an approved case', { status: 'approved', locked: true, answer: said('approved') }, 'Crear una versión nueva en el levantamiento'],
])('goes to the discovery to change %s', (_what, delivery, text) => {
  render(delivery)
  expect(find('source').text()).toBe(text)
  const link = new URL(find('source').attributes('href'), 'https://example.test')
  expect(link.pathname).toBe('/es-co/panel/proposals/12/edit')
  expect(resolveProposalSection(Object.fromEntries(link.searchParams), 'accepted', true)).toBe('requirements-discovery')
  expect(link.searchParams.get('caso')).toBe('12-REQ-002')
})

it('says that what was approved does not change', () => {
  render({ status: 'approved', locked: true, answer: said('approved') })
  expect(find('locked').text()).toContain('no se puede cambiar')
})

// Quien responde en la entrega lee ahí mismo por qué cambió un caso. Uno que nunca cambió ni se aprobó no tiene qué enseñar.
it.each([[{ version: 2 }, true], [{ status: 'approved', locked: true }, true], [{}, false]])('offers the versions of a case like %j: %s', async (delivery, offered) => {
  render(delivery)
  expect(find('versions').exists()).toBe(offered)
})

it('reads the versions with their note', async () => {
  render({ version: 2 })
  store.readVersions = jest.fn().mockResolvedValue({ in_force: 2, versions: [{ number: 2, title: 'Reservar un libro', description: '', roles: [], workflows: [], expected_result: '',
    change_note: 'La biblioteca bajó el plazo.', parts: ['workflows'], created_by: 'Laura Gil', created_at: '2026-12-20T15:00:00Z', approved: false, answers: [], test_data: [] }] })
  await find('versions').trigger('click')
  await flushPromises()
  expect(store.readVersions).toHaveBeenCalledWith(20)
  expect(wrapper.get('[data-testid="requirement-version-2"]').text()).toContain('Por qué cambió: La biblioteca bajó el plazo.')
})

// Lo que nadie ha publicado se puede sacar del borrador. No hay nada que responder todavía.
it('leaves out a case that was never published', async () => {
  render({ status: 'pending' })
  expect(find('reply').exists()).toBe(false)
  await find('leave-out').trigger('click')
  await flushPromises()
  expect(store.leaveOut).toHaveBeenCalledWith([20])
})

it.each([['in_review', true], ['pending', false], ['objected', false], ['approved', false]])('records an outside approval of a case %s: %s', async (status, offered) => {
  render({ status })
  expect(find('historical-20').exists()).toBe(offered)
})

it('hands over its place to record an outside approval', async () => {
  render()
  await find('historical-20').trigger('click')
  expect(wrapper.emitted('historical')[0][0]).toMatchObject({ id: 20 })
})
