import { mount } from '@vue/test-utils'
import { ref } from 'vue'
import PlatformHelpMenu from '~/components/platform/PlatformHelpMenu.vue'
import { usePlatformHelpStore } from '~/stores/platform-help'
import { outlineI18n } from '../helpers/requirementOutline'

jest.mock('~/stores/platform-auth', () => ({ usePlatformAuthStore: () => ({ isClient: true }) }))
jest.mock('~/stores/platform-help', () => ({ usePlatformHelpStore: jest.fn() }))
const tour = (id, context, title) => ({ id, context, slug: `platform-${context}`, status: 'completed', content: { title_es: title } })
const TOURS = [tour(1, 'general', 'Conoce la plataforma'), tour(2, 'delivery', 'Cómo revisar tus entregas'), tour(3, 'voice', 'Reporta con tu voz')]
let wrapper
async function open({ delivery = false, voice = false } = {}) {
  global.useI18n = () => outlineI18n()
  usePlatformHelpStore.mockReturnValue({ tourEnabled: true, videoEnabled: false, tours: TOURS })
  const help = { voiceVisible: ref(voice), deliveryVisible: ref(delivery), videoAvailable: ref(false), start: jest.fn(), openVideo: jest.fn() }
  wrapper = mount(PlatformHelpMenu, { global: { provide: { platformHelp: help } } })
  await wrapper.get('[data-testid="platform-help-trigger"]').trigger('click')
  return help
}
const offered = () => wrapper.findAll('[data-testid^="platform-help-tour-"]').map(button => button.text())
afterEach(() => { wrapper.unmount(); delete global.useI18n })

// Una guía que señala lo que no está en la página empezaría sin mostrar nada.
it.each([
  ['another page', {}, ['Conoce la plataforma']], ['the deliveries', { delivery: true }, ['Conoce la plataforma', 'Cómo revisar tus entregas']],
  ['a page to record', { voice: true }, ['Conoce la plataforma', 'Reporta con tu voz']],
])('offers in %s only the guides that can be followed there', async (_where, visible, titles) => {
  await open(visible)
  expect(offered()).toEqual(titles)
})

it('repeats the guide of the deliveries', async () => {
  const help = await open({ delivery: true })
  await wrapper.get('[data-testid="platform-help-tour-platform-delivery"]').trigger('click')
  expect(help.start).toHaveBeenCalledWith(2)
  // En el celular el menú está encima de la página que la guía va a explicar.
  expect(wrapper.emitted('leave')).toHaveLength(1)
})
