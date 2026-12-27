import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h, Suspense } from 'vue'

global.definePageMeta = jest.fn()
const RequirementsPage = require('~/pages/platform/projects/[id]/requirements.vue').default

let wrapper
afterEach(() => {
  wrapper.unmount()
  for (const name of ['useRoute', 'useLocalePath', 'navigateTo']) delete global[name]
})

// El levantamiento se lee en Entregas. Los enlaces que ya se enviaron abren allá su caso.
it.each([[{ caso: '12-REQ-002' }], [{}]])('takes a link with %j to the deliveries', async (query) => {
  Object.assign(global, {
    useRoute: () => ({ params: { id: '5' }, query }), useLocalePath: () => to => ({ ...to, path: `/es-co${to.path}` }), navigateTo: jest.fn().mockResolvedValue(undefined),
  })
  wrapper = mount(defineComponent({ render: () => h(Suspense, null, { default: () => h(RequirementsPage) }) }))
  await flushPromises()
  expect(global.navigateTo).toHaveBeenCalledWith({ path: '/es-co/platform/projects/5/delivery', query }, { replace: true, redirectCode: 301 })
})
