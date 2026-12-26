import { mount } from '@vue/test-utils'
import PlatformHint from '~/components/platform/PlatformHint.vue'
import { outlineI18n } from '../../helpers/requirementOutline'

const TEXT = 'Es lo que debe pasar al terminar.'
let wrapper
const button = () => wrapper.get('button')
const bubble = () => document.querySelector('[role="tooltip"]')

beforeEach(() => {
  global.useI18n = () => outlineI18n()
  wrapper = mount(PlatformHint, { props: { about: 'Resultado esperado', text: TEXT }, attachTo: document.body })
})
afterEach(() => { wrapper.unmount(); delete global.useI18n })

// Un lector de pantalla recibe la explicación sin abrir nada.
it('tells a screen reader what it explains', () => {
  expect(button().attributes('aria-label')).toBe('Ayuda sobre Resultado esperado')
  expect(document.getElementById(button().attributes('aria-describedby')).textContent).toBe(TEXT)
  expect(bubble()).toBeNull()
})

it('opens with a finger', async () => {
  await button().trigger('click')
  expect(bubble().textContent).toContain(TEXT)
})

it('opens with the keyboard', async () => {
  await button().trigger('focusin')
  expect(bubble().textContent).toContain(TEXT)
})

it('closes with Escape', async () => {
  await button().trigger('click')
  await button().trigger('keydown', { key: 'Escape' })
  expect(bubble()).toBeNull()
  expect(button().attributes('aria-label')).toBe('Ayuda sobre Resultado esperado')
})
