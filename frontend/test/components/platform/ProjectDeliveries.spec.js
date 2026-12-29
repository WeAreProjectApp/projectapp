import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import ProjectDeliveries from '~/components/platform/delivery/ProjectDeliveries.vue'
import { usePlatformAuthStore } from '~/stores/platform-auth'
import { usePlatformDeliveryStore } from '~/stores/platform-delivery'
import { usePlatformHelpStore } from '~/stores/platform-help'
import { library, outlineI18n } from '../../helpers/requirementOutline'

let mockAskForAnotherPage
jest.mock('vue-router', () => ({ ...jest.requireActual('vue-router'), onBeforeRouteLeave: (leave) => { mockAskForAnotherPage = leave } }))
jest.mock('~/composables/usePlatformApi', () => ({ usePlatformApi: jest.fn() }))
jest.mock('~/composables/useClipboardFeedback', () => ({ useClipboardFeedback: () => ({ copyText: jest.fn(), feedbackFor: () => ({}), isCopied: () => false, isPending: () => false }) }))
const { usePlatformApi } = require('~/composables/usePlatformApi')

const place = (id, status, extra = {}) => ({ requirement_id: id, stage_id: 3, stage: 'Préstamos', status, version: 1, edition: 1, answer: null, changed: null, ...extra })
const NOTHING = { phases: [], count: 0, general: [], dimensions: [], requirements: [] }
function delivered(statuses = ['approved', 'in_review', 'rejected']) {
  const outline = library()
  outline.requirements.forEach((row, index) => { row.delivery = place(20 + index, statuses[index]) })
  return outline
}
const contract = extra => ({ id: 1, key: 'contrato', title: 'Contrato de la biblioteca', signature_status: 'portal', documents: [], amendments: [], ...extra })
const byHand = { id: 9, key: 'mano', title: 'Escrita a mano', status: 'in_review', editorial_status: 'published', publication_id: 4, documents: [], messages: [],
  requirements: [{ id: 90, key: 'uno', title: 'Guardar registro', version: 1, review_status: 'in_review', guide: {}, documents: [], reviews: [] }] }
const joined = { id: 3, key: 'entrega-1', title: 'Préstamos', status: 'in_review', editorial_status: 'published', publication_id: 2, from_discovery: true, documents: [], messages: [],
  requirements: [{ id: 21, key: 'REQ-002', review_status: 'in_review', messages: [], documents: [] }] }
const workspace = ({ stages = [joined], contracts = [contract()], ...extra } = {}) => ({
  project: { id: 5, name: 'Biblioteca del Parque', documents: [] }, version: 4, is_admin: false, contracts,
  scopes: [{ id: 2, key: 'alcance', title: 'Alcance', contract_id: 1, documents: [], phases: [{ id: 6, key: 'fase', title: 'Fase 1', status: 'in_review', documents: [], stages }] }], ...extra })

let wrapper, api, transport
async function render({ outline = delivered(), space = workspace(), admin = false, language = 'es-co', ...props } = {}) {
  global.useI18n = () => outlineI18n(language)
  global.useSwitchLocalePath = () => page => `/${page}/platform/projects/5/delivery?caso=12-REQ-002`
  global.navigateTo = jest.fn().mockResolvedValue()
  global.useLocalePath = () => to => (typeof to === 'string' ? to : `${to.path}?${new URLSearchParams(to.query)}`)
  global.useRoute = () => ({ query: {} })
  setActivePinia(createPinia())
  Object.assign(usePlatformAuthStore(), { role: admin ? 'admin' : 'client', user: { user_id: 1 } })
  transport = { get: jest.fn().mockResolvedValue({ data: space }), post: jest.fn(), request: jest.fn() }
  usePlatformApi.mockReturnValue(transport)
  api = { read: jest.fn().mockResolvedValue(outline), reveal: jest.fn() }
  wrapper = mount(ProjectDeliveries, { props: { projectId: 5, api, ...props }, attachTo: document.body,
    global: { stubs: { teleport: true, VoiceReportInput: true, DeliveryNoticeHistory: true, NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } } } })
  await flushPromises()
}
const find = id => wrapper.find(`[data-testid="${id}"]`)
const caseAt = key => wrapper.get(`[data-requirement="${key}"]`)
const openCase = key => caseAt(key).get('[data-testid="requirement-toggle"]').trigger('click')
beforeEach(() => { Element.prototype.scrollIntoView = jest.fn() })
afterEach(() => { wrapper.unmount(); document.body.innerHTML = ''; for (const name of ['useI18n', 'useLocalePath', 'useRoute', 'useSwitchLocalePath', 'navigateTo']) delete global[name] })

it('says that there is nothing to test yet', async () => {
  await render({ outline: NOTHING, space: workspace({ stages: [], contracts: [] }) })
  expect(find('delivery-nothing').text()).toContain('Te avisaremos por correo')
  expect(wrapper.text()).not.toContain('ya puedes probar')
  expect(find('delivery-progress').exists()).toBe(false)
})

// El avance cuadra: lo aprobado, lo que le toca y lo que corrige el equipo suman todo lo publicado.
it('tells how far she is and opens only the group of the next case', async () => {
  await render()
  expect(find('delivery-progress-text').text()).toBe('1 aprobado · 1 por probar · 1 lo corrige el equipo')
  expect(wrapper.findAll('[data-testid="requirement-node-toggle"]').map(button => button.attributes('aria-expanded'))).toEqual(['true', 'false', 'false'])
})

// ── La página se lee en el idioma de sus casos ──

const writtenIn = (...languages) => Object.assign(delivered(), { phases: languages.map((language, index) => ({ proposal_id: 12 + index, title: 'Biblioteca', order: index + 1, count: 3, language })) })
const IN_SPANISH = ['/es-co/platform/projects/5/delivery?caso=12-REQ-002', { replace: true }]

// El caso tiene un solo texto, el que el cliente aprueba. En la dirección en inglés salía entre rótulos en inglés.
it('goes to the language of its cases before drawing any', async () => {
  await render({ language: 'en-us', outline: writtenIn('es') })
  expect(global.navigateTo.mock.calls).toEqual([IN_SPANISH])
  expect(wrapper.findAll('[data-requirement]')).toHaveLength(0)
})

// Cuando el equipo prepara la primera entrega, los casos llegan sin que nadie recargue la página.
it('goes to the language of the first cases that the team prepares', async () => {
  const space = { is_admin: true, undelivered: [{ proposal_id: 12, title: 'Biblioteca', count: 3 }] }
  await render({ admin: true, language: 'en-us', outline: NOTHING, space: workspace({ ...space, stages: [] }) })
  api.read.mockResolvedValue(writtenIn('es'))
  usePlatformDeliveryStore().workspace = { ...workspace(space), version: 5 }
  await flushPromises()
  expect(global.navigateTo.mock.calls).toEqual([IN_SPANISH])
  expect(wrapper.findAll('[data-requirement]')).toHaveLength(0)
})

// Una lectura lenta puede terminar cuando la persona ya está en otra página, o de camino. Ahí perdería lo que lleva escrito.
it.each([
  ['asked for another page', () => mockAskForAnotherPage()],
  ['closed this one', () => wrapper.unmount()],
])('moves nobody who %s before the cases arrived', async (_name, leave) => {
  let arrive
  await render({ language: 'en-us', outline: new Promise((resolve) => { arrive = resolve }) })
  expect(wrapper.get('[role="status"]').text()).toBe('Loading deliveries…')
  leave()
  arrive(writtenIn('es'))
  await flushPromises()
  expect(global.navigateTo).not.toHaveBeenCalled()
})

it.each([
  ['it is already the one of its cases', 'es-co', ['es']],
  ['it has cases in both', 'en-us', ['es', 'en']],
  ['nobody says in which one they are', 'en-us', []],
])('stays in its address when %s', async (_name, language, languages) => {
  await render({ language, outline: writtenIn(...languages) })
  expect(wrapper.findAll('[data-requirement]')).toHaveLength(3)
  expect(global.navigateTo).not.toHaveBeenCalled()
})

// La guía breve queda a la mano para quien saltó el recorrido, y plegada para quien ya lo hizo.
it.each([['skipped', 'true'], ['completed', 'false']])('after a tour that was %s, the guide open is %s', async (status, open) => {
  await render()
  usePlatformHelpStore().tours = [{ id: 9, context: 'delivery', status }]
  await flushPromises()
  expect(find('platform-guide-delivery-cases').get('button').attributes('aria-expanded')).toBe(open)
})

it('goes to the next case that waits for her', async () => {
  await render()
  await find('delivery-next-case').trigger('click')
  await flushPromises()
  expect(caseAt('12-REQ-002').find('[data-testid="requirement-body"]').exists()).toBe(true)
  expect(document.activeElement).toBe(caseAt('12-REQ-002').get('button').element)
})

it('each case says how it is doing and whose turn it is', async () => {
  await render()
  expect(wrapper.findAll('[data-requirement] [data-testid="requirement-state"]').map(state => state.text().replace(/\s+/g, ' '))).toEqual([
    'Aprobado', 'En revisión te toca probarlo', 'Rechazado lo corrige el equipo'])
})

it('answers inside the case, without reading everything again', async () => {
  await render()
  transport.request.mockResolvedValue({ data: { version: 5, result: { cases: [place(21, 'approved', { answer: { decision: 'approved', message: '', at: '2026-12-26T15:00:00Z', by: 'Nora Díaz' } })] } } })
  await openCase('12-REQ-002')
  await caseAt('12-REQ-002').get('[data-testid="delivery-answer-approved"]').setValue(true)
  await caseAt('12-REQ-002').get('form').trigger('submit')
  await flushPromises()
  expect(transport.request.mock.calls[0][0]).toMatchObject({ url: 'projects/5/delivery/stages/3/review/', data: { decisions: [{ requirement_id: 21, version: 1, edition: 1, decision: 'approved' }] } })
  expect(api.read).toHaveBeenCalledTimes(1)
  expect(find('delivery-progress-text').text()).toBe('2 aprobados · 1 lo corrige el equipo')
})

// El equipo cambió el caso mientras ella lo leía: se trae el texto nuevo y sus palabras siguen ahí.
it('brings the new text when the case changed under her', async () => {
  await render()
  await openCase('12-REQ-002')
  await caseAt('12-REQ-002').get('[data-testid="delivery-answer-rejected"]').setValue(true)
  await caseAt('12-REQ-002').get('[data-testid="delivery-answer-why"]').setValue('No dice cuánto dura.')
  transport.request.mockRejectedValue({ response: { status: 409, data: { code: 'case_changed', detail: 'Cambió.' } } })
  const now = delivered()
  Object.assign(now.requirements[1], { expected_result: 'Dura tres días.', delivery: place(21, 'in_review', { edition: 2 }) })
  api.read.mockResolvedValue(now)
  await caseAt('12-REQ-002').get('form').trigger('submit')
  await flushPromises()
  expect(caseAt('12-REQ-002').text()).toContain('Dura tres días.')
  expect(find('delivery-answer-changed').exists()).toBe(true)
  expect(usePlatformDeliveryStore().caseDrafts[21]).toMatchObject({ decision: '', message: 'No dice cuánto dura.' })
})

// ── Lo que pasó mientras respondía ──

const refusal = (code, detail) => ({ response: { status: 400, data: { code, detail } } })
/** She answers the case of the middle, and by then the server knows something that her page does not. */
async function answersLate(failure, now) {
  await openCase('12-REQ-002')
  await caseAt('12-REQ-002').get('[data-testid="delivery-answer-approved"]').setValue(true)
  transport.request.mockRejectedValue(failure)
  if (now) api.read.mockResolvedValue(now)
  await caseAt('12-REQ-002').get('form').trigger('submit')
  await flushPromises()
}

it('puts the page up to date when she had already approved it', async () => {
  await render()
  const now = delivered()
  now.requirements[1].delivery = place(21, 'approved', { answer: { decision: 'approved', message: '', at: '2026-12-26T15:00:00Z', by: 'Nora Díaz' } })
  await answersLate(refusal('approved_frozen', 'Ya lo habías aprobado.'), now)
  expect(caseAt('12-REQ-002').get('[data-testid="delivery-answer-result"]').text()).toContain('Ya lo habías aprobado.')
  expect(find('delivery-progress-text').text()).toBe('2 aprobados · 1 lo corrige el equipo')
})

// El caso ya no está, así que se lo dice la página. En un celular ella está más abajo: el aviso la lleva hasta él.
it.each([['others are left', outline => outline.requirements.splice(1, 1)], ['it was the only one', outline => Object.assign(outline, NOTHING)]])(
  'tells her that the case was withdrawn when %s', async (_name, leave) => {
    await render()
    const now = delivered()
    leave(now)
    await answersLate(refusal('case_withdrawn', 'El equipo retiró este caso mientras respondías. No tienes que hacer nada.'), now)
    expect(wrapper.find('[data-requirement="12-REQ-002"]').exists()).toBe(false)
    expect(find('delivery-case-unavailable').text()).toBe('El equipo retiró este caso mientras respondías. No tienes que hacer nada.')
    expect(document.activeElement).toBe(find('delivery-case-unavailable').element)
    expect(Element.prototype.scrollIntoView.mock.contexts.at(-1)).toBe(find('delivery-case-unavailable').element)
  })

it('says it in the case when the page could not be read again', async () => {
  await render()
  api.read.mockRejectedValue(new Error('sin conexión'))
  await answersLate(refusal('approved_frozen', 'Ya lo habías aprobado.'))
  expect(caseAt('12-REQ-002').get('form [role="alert"]').text()).toBe('Ya lo habías aprobado.')
})

// Quien vuelve a un caso necesita saber por qué, antes de leerlo otra vez.
it('a case that came back starts with what she said', async () => {
  const outline = delivered()
  outline.requirements[1].delivery.answer = { decision: 'objected', message: 'Falta el plazo.', version: 1, by: 'Nora Díaz', at: '2026-12-20T15:00:00Z', is_external: false }
  await render({ outline })
  await openCase('12-REQ-002')
  expect(caseAt('12-REQ-002').get('[data-testid="requirement-body"]').element.firstElementChild.dataset.testid).toBe('delivery-case-said')
})

it('puts the signature first', async () => {
  await render({ space: workspace({ contracts: [contract({ signature_status: 'unsigned', document_uuid: 'a-b' })] }) })
  expect(find('delivery-sign-first').text()).toContain('«Contrato de la biblioteca» espera tu firma.')
})

it('an email opens the next case of its stage', async () => {
  await render({ stage: 3 })
  expect(caseAt('12-REQ-002').find('[data-testid="requirement-body"]').exists()).toBe(true)
})

// Lo escrito a mano está plegado abajo: el enlace de su aviso lo abre.
it('an email about a delivery written by hand opens it below', async () => {
  await render({ stage: 9, space: workspace({ stages: [joined, byHand] }) })
  expect(find('delivery-others-toggle').attributes('aria-expanded')).toBe('true')
  expect(Element.prototype.scrollIntoView.mock.contexts.at(-1).id).toBe('stage-9')
  expect(find('requirement-body').exists()).toBe(false)
})

it('says when the case of a link is not published', async () => {
  await render({ focus: '12-REQ-099' })
  expect(find('delivery-case-unavailable').text()).toContain('Ese caso no está disponible.')
  expect(document.activeElement).toBe(find('delivery-case-unavailable').element)
})

// Lo escrito a mano sigue con su pantalla: sola, si no hay nada más, o debajo.
it('keeps the page of a delivery written by hand', async () => {
  await render({ outline: NOTHING, space: workspace({ stages: [byHand] }) })
  expect(find('project-deliveries').exists()).toBe(false)
  expect(find('delivery-review-open-9').exists()).toBe(true)
})

it('puts what was written by hand below, and says if it waits for an answer', async () => {
  await render({ space: workspace({ stages: [joined, byHand] }) })
  expect(find('delivery-others-toggle').text()).toMatch(/Otras entregas\s*· 1 por responder/)
  expect(find('delivery-review-open-9').exists()).toBe(false)
  await find('delivery-others-toggle').trigger('click')
  expect(find('delivery-review-open-9').exists()).toBe(true)
  expect(find('delivery-stage-rest-3').exists()).toBe(true)
})

// Un mensaje sobre toda la etapa no está en ningún caso: plegado y sin decirlo, nadie lo encontraría.
it('says how many messages are folded below', async () => {
  const message = { id: 1, message: 'Mañana no habrá acceso.', actor_name: 'Equipo', created_at: '2026-12-20T10:00:00Z', is_internal: false }
  await render({ space: workspace({ stages: [{ ...joined, messages: [message] }] }) })
  expect(find('delivery-rest-toggle').text()).toMatch(/Contrato, documentos y mensajes\s*· 1 mensaje$/)
})

// Antes de publicar, el equipo ve cuánto va a recibir el cliente y qué falta por escribir.
it('the team sees what the client will receive before publishing', async () => {
  const draft = { ...joined, editorial_status: 'draft', publication_id: null, status: 'pending', moves: {}, closure_emails: 0, requirements: [{ ...joined.requirements[0], review_status: 'pending' }] }
  const space = workspace({ is_admin: true, stages: [draft] })
  await render({ admin: true, space, outline: delivered(['pending', 'pending', 'pending']) })
  transport.get.mockImplementation(url => Promise.resolve({ data: url.endsWith('/reach/') ? { requirements: 3, test_data: 2, passwords: 0, incomplete: [{ req_id: 'REQ-002', missing: ['workflows', 'expected_result'] }] } : space }))
  await find('delivery-publish-3').trigger('click')
  await flushPromises()
  expect(transport.get).toHaveBeenLastCalledWith('projects/5/delivery/stages/3/reach/')
  expect(find('delivery-reach').findAll('li').map(line => line.text())).toEqual(['3 casos', '2 datos de prueba'])
  expect(wrapper.get('[role="dialog"]').text()).toContain('REQ-002: los pasos, el resultado esperado')
  expect(find('delivery-confirm-action').attributes('disabled')).toBe('')
  expect(transport.request).not.toHaveBeenCalled()
})

// Publicar a ciegas le entregaría al cliente más, o menos, de lo que el equipo cree.
it('the team cannot publish before the count arrives', async () => {
  const draft = { ...joined, editorial_status: 'draft', publication_id: null, status: 'pending', moves: {}, closure_emails: 0, requirements: [{ ...joined.requirements[0], review_status: 'pending' }] }
  await render({ admin: true, space: workspace({ is_admin: true, stages: [draft] }), outline: delivered(['pending', 'pending', 'pending']) })
  let arrive
  transport.get.mockReturnValue(new Promise((resolve) => { arrive = resolve }))
  await find('delivery-publish-3').trigger('click')
  await flushPromises()
  const before = find('delivery-confirm-action').element.disabled
  arrive({ data: { requirements: 3, test_data: 2, passwords: 0, incomplete: [] } })
  await flushPromises()
  expect([before, find('delivery-confirm-action').element.disabled]).toEqual([true, false])
})

// Con más de una fase, no se adivina cuál.
it('the team chooses what to prepare when there are several phases', async () => {
  await render({ admin: true, space: workspace({ is_admin: true, undelivered: [{ proposal_id: 12, title: 'Biblioteca', count: 2 }, { proposal_id: 13, title: 'Préstamos', count: 1 }] }) })
  expect(find('delivery-undelivered').text()).toBe('Hay 3 casos sin entregar.')
  await find('delivery-prepare').trigger('click')
  await flushPromises()
  expect(find('delivery-prepare-form').exists()).toBe(true)
  await find('delivery-prepare-form').trigger('submit')
  expect(transport.request).not.toHaveBeenCalled()
  expect(wrapper.get('[role="dialog"]').text()).toContain('Completa este campo.')
})

it('the team prepares what is still out and sees what moved', async () => {
  await render({ admin: true, outline: delivered(), space: workspace({ is_admin: true, undelivered: [{ proposal_id: 12, title: 'Biblioteca', count: 2 }],
    stages: [{ ...joined, moves: { new: 1, changed: 2, withdrawn: 0 }, closure_emails: 0 }] }) })
  expect(find('delivery-undelivered').text()).toBe('Hay 2 casos sin entregar.')
  expect(find('delivery-stage-3').text()).toContain('1 caso nuevo sin publicar')
  expect(find('delivery-stage-3').text()).toContain('2 cambiaron después de publicarse')
  transport.request.mockResolvedValue({ data: { ...workspace({ is_admin: true }), result: { added: ['REQ-004', 'REQ-005'] } } })
  await find('delivery-prepare').trigger('click')
  await flushPromises()
  expect(transport.request.mock.calls[0][0]).toMatchObject({ url: 'projects/5/delivery/prepare/', data: { proposal_id: 12, contract_id: 1 } })
  // The section that did it is folded, so the page says it where it can be read.
  expect(find('delivery-said').text()).toBe('Quedaron 2 casos en el borrador.')
})

// Con un levantamiento largo, sacar un grupo caso por caso serían decenas de clics.
it('the team takes a whole group out of the draft', async () => {
  await render({ admin: true, outline: delivered(['pending', 'pending', 'in_review']), space: workspace({ is_admin: true }) })
  transport.request.mockResolvedValue({ data: workspace({ is_admin: true }) })
  expect(wrapper.findAll('[data-testid^="delivery-group-leave-out"]').map(button => button.text())).toEqual(['Quitar de esta entrega los 2 casos sin publicar de este grupo'])
  await find('delivery-group-leave-out-lector').trigger('click')
  await flushPromises()
  expect(transport.request.mock.calls[0][0]).toMatchObject({ url: 'projects/5/delivery/leave-out/', data: { requirement_ids: [20, 21] } })
})

// Alguien más cambió la entrega: se dice arriba, y al actualizar se lee otra vez.
it('the team hears that somebody else changed the delivery', async () => {
  const space = workspace({ is_admin: true, undelivered: [{ proposal_id: 12, title: 'Biblioteca', count: 2 }] })
  await render({ admin: true, space })
  transport.request.mockRejectedValue({ response: { status: 409, data: { detail: 'El seguimiento cambió.', code: 'delivery_conflict' } } })
  await find('delivery-prepare').trigger('click')
  await flushPromises()
  expect(wrapper.findAll('[role="alert"], [data-testid="delivery-said"]').filter(notice => notice.text().includes('El contenido cambió'))).toHaveLength(1)
  await find('delivery-conflict').get('button').trigger('click')
  await flushPromises()
  expect(api.read).toHaveBeenCalledTimes(2)
  expect(find('delivery-conflict').exists()).toBe(false)
})
