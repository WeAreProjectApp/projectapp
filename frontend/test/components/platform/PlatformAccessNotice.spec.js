import { mount } from '@vue/test-utils'
import BaseButton from '~/components/base/BaseButton.vue'
import PlatformAccessNotice from '~/components/platform/PlatformAccessNotice.vue'
import es from '~/locales/platformFeatures/es'

let wrapper
const retry = () => wrapper.findAll('button')[0]

beforeEach(() => {
  global.useI18n = () => ({ t: key => es[key.replace('platformFeatures.', '')] })
  wrapper = mount(PlatformAccessNotice, { attachTo: document.body, global: { components: { BaseButton } } })
})
afterEach(() => { wrapper.unmount(); delete global.useI18n })

// Si pierde el foco, quien repite con Tab y Enter cae en «Cerrar sesión» y sale sin querer.
it('keeps the focus on the button while it checks', async () => {
  await wrapper.setProps({ checking: true })

  retry().element.focus()

  expect(document.activeElement).toBe(retry().element)
  expect(retry().attributes('aria-disabled')).toBe('true')
  expect(retry().text()).toBe('Comprobando…')
})

it('does not ask again until the server answers', async () => {
  await retry().trigger('click')
  await wrapper.setProps({ checking: true })
  await retry().trigger('click')
  expect(wrapper.emitted('retry')).toHaveLength(1)

  await wrapper.setProps({ checking: false })
  await retry().trigger('click')
  expect(wrapper.emitted('retry')).toHaveLength(2)
})
