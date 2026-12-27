/**
 * Hosting control page, with the real store: only the server is simulated.
 *
 * The store is one for the whole visit to the panel and outlives the page, so most
 * cases open the control of a project, leave it, and look at which production the
 * next page puts within reach: its switches suspend the site of a client.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

jest.mock('~/stores/services/request_http', () => ({ get_request: jest.fn(), patch_request: jest.fn() }))

import BaseAlert from '~/components/base/BaseAlert.vue'
import BaseEmptyState from '~/components/base/BaseEmptyState.vue'
import BaseToggle from '~/components/base/BaseToggle.vue'
import { usePanelNotify } from '~/composables/usePanelNotify'
import HostingPage from '~/pages/panel/projects/hosting.vue'
import { get_request, patch_request } from '~/stores/services/request_http'

const INVENTORY = 'hosting-controls/'

function production(id, name) {
  return {
    id, name, client: 'Cliente ficticio', server: 'Servidor de prueba', version: 3, mode: 'normal',
    suspension_title: 'Servicio suspendido', suspension_text: 'Escribe a tu proveedor.',
    banner_title: 'Pago pendiente', banner_text: 'Escribe a tu proveedor.',
    targets: [{ key: `target-${id}`, origins: [`https://site-${id}.example`], state: 'confirmed' }],
  }
}

const AURORA = production(1, 'Tienda Aurora')
const BRISA = production(2, 'Clínica Brisa')

/** What the server does differently in a case: address -> how it answers. */
let unusual

/** A server with one production per project, project and production sharing their number. */
function serve(url) {
  const [address, query] = url.split('?')
  if (unusual[address]) return unusual[address]()
  if (address.endsWith('/events/')) return Promise.resolve({ data: { results: [] } })
  if (address !== INVENTORY) return Promise.resolve({ data: address === 'hosting-controls/1/' ? AURORA : BRISA })
  const project = new URLSearchParams(query).get('project_id')
  const results = [AURORA, BRISA].filter(({ id }) => !project || project === String(id))
  return Promise.resolve({ data: { results, page: 1, pages: 1 } })
}

const offline = () => Promise.reject(new Error('Network Error'))

/** An answer that arrives, or fails, when the case says so. */
function heldAnswer() {
  let arrive
  let fail
  const promise = new Promise((resolve, reject) => {
    arrive = data => resolve({ data })
    fail = () => reject(new Error('Network Error'))
  })
  return { promise, arrive, fail }
}

const field = template => ({ props: ['modelValue'], emits: ['update:modelValue'], template })

/** Open the control the way the menu of a project does; without one, with the whole inventory. */
async function openControl(project) {
  global.useRoute = () => ({ query: project ? { project: String(project) } : {} })
  const wrapper = mount(HostingPage, {
    global: {
      components: { BaseAlert, BaseEmptyState, BaseToggle },
      stubs: {
        NuxtLink: { template: '<a><slot /></a>' },
        BaseDropdown: {
          props: ['items'],
          template: '<div><slot name="trigger" /><button v-for="item in items" :key="item.testid" :data-testid="item.testid" @click="item.onClick">{{ item.label }}</button></div>',
        },
        BaseFormField: { template: '<div><slot /></div>' },
        BaseInput: field('<input :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)">'),
        BaseTextarea: field('<textarea :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />'),
      },
    },
  })
  await flushPromises()
  return wrapper
}

async function choose(wrapper, { id }) {
  await wrapper.get(`[data-testid="hosting-target-${id}"]`).trigger('click')
  await flushPromises()
}

const suspend = wrapper => wrapper.get('[data-testid="hosting-switch-suspended"]').trigger('click')
const switchesOf = wrapper => wrapper.findAll('[role="switch"]')
const nameOf = wrapper => wrapper.get('section[aria-label="Destino de producción"] h2').text()
const alertOf = wrapper => wrapper.get('[data-testid="hosting-error"]').text()
const bannerTitleOf = wrapper => wrapper.get('[data-testid="hosting-title-banner"]')

describe('hosting control page', () => {
  beforeEach(() => {
    jest.resetAllMocks()
    setActivePinia(createPinia())
    unusual = {}
    get_request.mockImplementation(serve)
    global.definePageMeta = jest.fn()
  })

  afterEach(() => {
    jest.useRealTimers()
    usePanelNotify().clearAll()
    delete global.definePageMeta
    delete global.useRoute
  })

  // Fails if a project whose inventory cannot be read gets the production of the one opened
  // before: its switches would suspend the site of another client.
  it('puts no production within reach when the inventory of the project cannot be read', async () => {
    (await openControl(1)).unmount()
    unusual[INVENTORY] = offline

    const wrapper = await openControl(2)

    expect(alertOf(wrapper)).toBe('No se pudo consultar el inventario de producción.')
    expect(switchesOf(wrapper)).toHaveLength(0)
    expect(wrapper.text()).not.toContain('Tienda Aurora')
    expect(wrapper.text()).not.toContain('Sin producciones registradas')
    wrapper.unmount()
  })

  // Fails if the switches of the previous production stay within reach while the chosen one loads.
  it('takes the previous production off the screen while the chosen one loads', async () => {
    const wrapper = await openControl()
    await choose(wrapper, AURORA)
    expect(nameOf(wrapper)).toBe('Tienda Aurora')
    const detail = heldAnswer()
    unusual['hosting-controls/2/'] = () => detail.promise

    await choose(wrapper, BRISA)
    expect(switchesOf(wrapper)).toHaveLength(0)
    expect(wrapper.get('[role="status"]').text()).toBe('Consultando producciones…')
    detail.arrive(BRISA)
    await flushPromises()

    expect(nameOf(wrapper)).toBe('Clínica Brisa')
    wrapper.unmount()
  })

  // Fails if a production that cannot be opened leaves the previous one ready to be switched in its place.
  it('puts no production within reach when the chosen one cannot be opened', async () => {
    const wrapper = await openControl()
    await choose(wrapper, AURORA)
    unusual['hosting-controls/2/'] = offline

    await choose(wrapper, BRISA)

    expect(alertOf(wrapper)).toBe('No se pudo abrir el control de hosting.')
    expect(switchesOf(wrapper)).toHaveLength(0)
    expect(wrapper.get('[data-testid="hosting-selector"]').text()).toBe('Seleccionar producción')
    wrapper.unmount()
  })

  // Fails if a production that was left for another puts its error over the one on screen.
  it('says nothing about a production that fails after another was chosen', async () => {
    const wrapper = await openControl()
    const detail = heldAnswer()
    unusual['hosting-controls/2/'] = () => detail.promise
    await choose(wrapper, BRISA)
    await choose(wrapper, AURORA)

    detail.fail()
    await flushPromises()

    expect(nameOf(wrapper)).toBe('Tienda Aurora')
    expect(wrapper.find('[data-testid="hosting-error"]').exists()).toBe(false)
    wrapper.unmount()
  })

  // Fails if a change that is still being saved brings its production into the page of another project.
  it('opens the production of its project while the change of another is being saved', async () => {
    const change = heldAnswer()
    patch_request.mockReturnValueOnce(change.promise)
    const left = await openControl(1)
    await suspend(left)
    left.unmount()

    const wrapper = await openControl(2)
    expect(nameOf(wrapper)).toBe('Clínica Brisa')
    change.arrive({ ...AURORA, mode: 'suspended', version: 4 })
    await flushPromises()

    expect(nameOf(wrapper)).toBe('Clínica Brisa')
    expect(wrapper.get('[data-testid="hosting-configured-mode"]').text()).toBe('Configurado: Funcionamiento normal')
    expect(usePanelNotify().notifications.value).toEqual([])
    wrapper.unmount()
  })

  // Fails if a change that does not go through after leaving is lost without a word:
  // the team would take the site for suspended.
  it('names the production of a change that fails after leaving the page', async () => {
    const change = heldAnswer()
    patch_request.mockReturnValueOnce(change.promise)
    const left = await openControl(1)
    await suspend(left)
    left.unmount()

    change.fail()
    await flushPromises()

    expect(usePanelNotify().notifications.value).toEqual([
      expect.objectContaining({ type: 'error', title: 'No se pudo guardar el cambio de «Tienda Aurora»' }),
    ])
  })

  // Fails if the confirmation asked for a production that was left puts its error over the one on screen.
  it('says nothing about a confirmation that fails after another production was chosen', async () => {
    const wrapper = await openControl()
    await choose(wrapper, AURORA)
    const confirmation = heldAnswer()
    unusual['hosting-controls/1/'] = () => confirmation.promise
    const refresh = wrapper.findAll('button').find(button => button.text() === 'Actualizar confirmación')
    await refresh.trigger('click')
    await choose(wrapper, BRISA)

    confirmation.fail()
    await flushPromises()

    expect(nameOf(wrapper)).toBe('Clínica Brisa')
    expect(wrapper.find('[data-testid="hosting-error"]').exists()).toBe(false)
    wrapper.unmount()
  })

  // Fails if leaving before the inventory arrives leaves that page asking for confirmations for good.
  it('asks for confirmations only from the page that is open', async () => {
    jest.useFakeTimers()
    const inventory = heldAnswer()
    unusual[INVENTORY] = () => inventory.promise
    const left = await openControl(1)
    left.unmount()
    inventory.arrive({ results: [AURORA], page: 1, pages: 1 })
    await flushPromises()
    unusual = {}
    const wrapper = await openControl(2)
    get_request.mockClear()

    jest.advanceTimersByTime(10_000)

    expect(get_request.mock.calls).toEqual([['hosting-controls/2/']])
    wrapper.unmount()
  })

  // Fails if choosing again the production on screen counts as opening another: its draft would go away.
  it('keeps the draft on screen when the same production is chosen again', async () => {
    const wrapper = await openControl(1)
    await bannerTitleOf(wrapper).setValue('Aviso sin guardar')
    const detail = heldAnswer()
    unusual['hosting-controls/1/'] = () => detail.promise

    await choose(wrapper, AURORA)
    expect(bannerTitleOf(wrapper).element.value).toBe('Aviso sin guardar')
    detail.arrive(AURORA)
    await flushPromises()

    expect(bannerTitleOf(wrapper).element.value).toBe('Aviso sin guardar')
    wrapper.unmount()
  })
})
