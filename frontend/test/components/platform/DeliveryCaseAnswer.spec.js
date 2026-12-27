import { mount } from '@vue/test-utils'
import { reactive } from 'vue'
import DeliveryCaseAnswer from '~/components/platform/delivery/DeliveryCaseAnswer.vue'
import { outlineI18n, requirement } from '../../helpers/requirementOutline'

const place = (extra = {}) => ({ requirement_id: 20, stage_id: 3, stage: 'Préstamos', status: 'in_review', version: 1, edition: 4, answer: null, changed: null, ...extra })
const said = (decision, message = '') => ({ decision, message, version: 1, by: 'Nora Díaz', at: '2026-12-20T15:00:00Z', is_external: false })
const newDraft = () => reactive({ decision: '', message: '', seen: null, changed: false })
let wrapper
function render(delivery = {}, props = {}) {
  global.useI18n = () => outlineI18n()
  wrapper = mount(DeliveryCaseAnswer, {
    props: { requirement: requirement('REQ-002', 'Reservar un libro', { delivery: place(delivery) }), projectId: 5, draft: newDraft(), ...props },
    attachTo: document.body,
    global: { stubs: { VoiceReportInput: true, PlatformHint: true, NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } } },
  })
  return wrapper.props('draft')
}
const get = id => wrapper.get(`[data-testid="delivery-answer-${id}"]`)
const has = id => wrapper.find(`[data-testid="delivery-answer-${id}"]`).exists()
const choose = async option => { await get(option).setValue(true) }
const save = () => wrapper.get('form').trigger('submit')
afterEach(() => { wrapper.unmount(); delete global.useI18n })

// Cada opción dice qué significa: «con observaciones» no es aprobar.
it('explains the three options', () => {
  render()
  expect(wrapper.findAll('label strong').map(text => text.text())).toEqual(['Aprobar', 'Con observaciones', 'Rechazar'])
  expect(wrapper.text()).toContain('No queda aprobado: lo volverás a revisar.')
})

it('approves without asking for a reason', async () => {
  const draft = render()
  await choose('approved')
  expect(has('why')).toBe(false)
  await save()
  expect(wrapper.emitted('submit')).toHaveLength(1)
  expect(draft.decision).toBe('approved')
})

it('asks for an option before saving', async () => {
  render()
  await save()
  expect(wrapper.get('[role="alert"]').text()).toBe('Elige una de las tres opciones.')
  expect(wrapper.emitted('submit')).toBeUndefined()
})

it.each(['objected', 'rejected'])('asks why when it is %s, and takes the focus there', async (decision) => {
  render()
  await choose(decision)
  await save()
  await wrapper.vm.$nextTick()
  expect(wrapper.text()).toContain('Escribe por qué, para que el equipo lo pueda corregir.')
  expect(document.activeElement).toBe(get('why').element)
  expect(wrapper.emitted('submit')).toBeUndefined()
})

it('sends the reason and offers to show what was seen', async () => {
  const draft = render({}, { report: '/bugs?from_req=20' })
  await choose('rejected')
  await get('why').setValue('No aparece el botón.')
  expect(get('report').attributes('href')).toBe('/bugs?from_req=20')
  await save()
  expect(wrapper.emitted('submit')).toHaveLength(1)
  expect(draft.message).toBe('No aparece el botón.')
})

// Se envía la marca del texto que está en la página, no la última que llegue.
it('keeps the mark of the text that he opened', () => {
  expect(render({ version: 2, edition: 7 }).seen).toEqual({ version: 2, edition: 7 })
})

// Si el texto cambia mientras lo lee, lo elegido era sobre otro texto. Lo escrito se conserva.
it('drops the choice and keeps the words when the text changes', async () => {
  const draft = render()
  await choose('objected')
  await get('why').setValue('Falta el plazo.')
  await wrapper.setProps({ requirement: requirement('REQ-002', 'Reservar un libro', { delivery: place({ edition: 5 }) }) })
  expect(draft).toMatchObject({ decision: '', message: 'Falta el plazo.', changed: true, seen: { version: 1, edition: 5 } })
  expect(get('changed').text()).toContain('El equipo cambió este caso mientras lo leías.')
})

it('says it too when he had closed the case and opens it again', () => {
  const draft = reactive({ decision: 'approved', message: '', seen: { version: 1, edition: 3 }, changed: false })
  render({}, { draft })
  expect(draft).toMatchObject({ decision: '', changed: true })
})

it('shows what he said, what the team answered and what comes next', () => {
  render({ status: 'objected', answer: said('objected', 'Falta el plazo.') }, { messages: [
    { id: 1, message: 'Un mensaje de antes.', created_at: '2026-12-01T10:00:00Z' }, { id: 2, message: 'Ya dice tres días.', created_at: '2026-12-21T10:00:00Z' }] })
  expect(wrapper.findAll('blockquote').map(block => block.findAll('p')[1].text())).toEqual(['Falta el plazo.', 'Ya dice tres días.'])
  expect(wrapper.text()).toContain('Te avisaremos cuando puedas probarlo otra vez.')
  expect(wrapper.find('form').exists()).toBe(false)
})

it('takes the focus to the result and offers the next case', async () => {
  render({ status: 'approved', answer: said('approved') }, { answered: true, hasNext: true })
  await wrapper.vm.$nextTick()
  expect(document.activeElement).toBe(get('result').element)
  expect(get('result').text()).toContain('Listo, quedó aprobado.')
  await get('next').trigger('click')
  expect(wrapper.emitted('next')).toHaveLength(1)
})

// Lo respondió en otra pestaña: se le dice al lado de lo que respondió, sin darle las gracias otra vez.
it('says that he had already answered it, and offers the next case', async () => {
  render({ status: 'approved', answer: said('approved') }, { told: 'Ya lo habías aprobado.', hasNext: true })
  await wrapper.vm.$nextTick()
  expect(document.activeElement).toBe(get('result').element)
  expect(get('result').findAll('p').map(line => line.text())).toEqual(['Ya lo habías aprobado.', 'Lo aprobaste: Dom, 20 dic 2026'])
  expect(has('next')).toBe(true)
})

it('an approved case still lets him report a problem', () => {
  render({ status: 'approved', answer: said('approved') }, { report: '/bugs' })
  expect(get('result').text()).toContain('Lo aprobaste: Dom, 20 dic 2026')
  expect(get('report').text()).toBe('Reportar un problema')
})
