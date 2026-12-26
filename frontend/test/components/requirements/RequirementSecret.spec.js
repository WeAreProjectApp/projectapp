import { flushPromises, mount } from '@vue/test-utils'
import RequirementSecret from '~/components/requirements/outline/RequirementSecret.vue'
import { outlineI18n } from '../../helpers/requirementOutline'

const SECRET = 'Estante*2026*'
const writeText = jest.fn()
const reveal = jest.fn()
let wrapper
const button = name => wrapper.get(`button[aria-label="${name}"]`)
const click = async (name) => { await button(name).trigger('click'); await flushPromises() }

beforeEach(() => {
  jest.resetAllMocks()
  global.useI18n = () => outlineI18n()
  reveal.mockResolvedValue(SECRET)
  writeText.mockResolvedValue()
  Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText } })
  wrapper = mount(RequirementSecret, { props: { id: 'd1', reveal } })
})
afterEach(() => { wrapper.unmount(); delete global.useI18n; jest.useRealTimers() })

// Los asteriscos son siempre ocho: no delatan el largo, y nada se pide al abrir la página.
it('starts covered without asking for the password', () => {
  expect(wrapper.get('[data-testid="requirement-password-covered"] [aria-hidden]').text()).toBe('********')
  expect(wrapper.text()).toContain('Contraseña oculta')
  expect(reveal).not.toHaveBeenCalled()
})

it('shows the exact password on demand', async () => {
  await click('Ver contraseña')
  expect(reveal).toHaveBeenCalledWith('d1')
  expect(wrapper.get('[data-testid="requirement-password"]').text()).toBe(SECRET)
})

it('covers it again with the crossed eye', async () => {
  await click('Ver contraseña')
  await click('Ocultar contraseña')
  expect(wrapper.get('[data-testid="requirement-password-covered"]').text()).toContain('********')
  expect(wrapper.text()).not.toContain(SECRET)
})

it('covers it by itself after thirty seconds', async () => {
  jest.useFakeTimers()
  await button('Ver contraseña').trigger('click')
  await jest.advanceTimersByTimeAsync(29999)
  const before = wrapper.text()
  await jest.advanceTimersByTimeAsync(1)
  expect(before).toContain(SECRET)
  expect(wrapper.text()).not.toContain(SECRET)
})

it('covers it when the page is left', async () => {
  await click('Ver contraseña')
  Object.defineProperty(document, 'hidden', { configurable: true, value: true })
  document.dispatchEvent(new Event('visibilitychange'))
  await flushPromises()
  delete document.hidden
  expect(wrapper.get('[data-testid="requirement-password-covered"]').text()).toContain('********')
  expect(wrapper.text()).not.toContain(SECRET)
})

// Copiar funciona sin destaparla.
it('copies it while it stays covered', async () => {
  await click('Copiar contraseña')
  expect(writeText).toHaveBeenCalledWith(SECRET)
  expect(wrapper.text()).not.toContain(SECRET)
  expect(wrapper.get('[role="status"]').text()).toBe('Copiado')
})

it('does not ask twice for a visible password', async () => {
  await click('Ver contraseña')
  await click('Copiar contraseña')
  expect(reveal).toHaveBeenCalledTimes(1)
})

it('asks once however many times the eye is pressed', async () => {
  reveal.mockReturnValue(new Promise(() => {}))
  await button('Ver contraseña').trigger('click')
  await button('Ver contraseña').trigger('click')
  expect(reveal).toHaveBeenCalledTimes(1)
  expect(button('Ver contraseña').attributes('aria-busy')).toBe('true')
})

it.each([['Ver contraseña', 'No se pudo consultar la contraseña.'], ['Copiar contraseña', 'No se pudo copiar']])(
  'explains a failure of «%s»', async (name, message) => {
    reveal.mockRejectedValue(new Error('sin red'))
    await click(name)
    expect(wrapper.text()).toContain(message)
  },
)

// Una respuesta que llega tarde no destapa la contraseña de otro dato.
it('ignores an answer for a previous datum', async () => {
  let arrive
  reveal.mockReturnValue(new Promise((resolve) => { arrive = resolve }))
  await button('Ver contraseña').trigger('click')
  await wrapper.setProps({ id: 'd2' })
  arrive(SECRET)
  await flushPromises()
  expect(wrapper.get('[data-testid="requirement-password-covered"]').text()).toContain('********')
  expect(wrapper.text()).not.toContain(SECRET)
})

it('asks for the own session when passwords are not available', async () => {
  await wrapper.setProps({ reveal: null })
  expect(wrapper.text()).toContain('Entra con tu propia cuenta')
  expect(wrapper.findAll('button')).toHaveLength(0)
})
