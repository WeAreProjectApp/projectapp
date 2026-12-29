import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { h, ref, Suspense } from 'vue'
import BaseSegmented from '../../components/base/BaseSegmented.vue'
import ConsultingProgramView from '../../components/Consulting/ProgramView.vue'
import { useConsultingTheme } from '../../composables/useConsultingTheme'
import ConsultingPage from '../../pages/consulting/index.vue'

enableAutoUnmount(afterEach)

afterEach(() => {
  localStorage.clear()
  for (const name of [
    '$fetch', 'navigateTo', 'useAsyncData', 'useConsultingTheme',
    'useHead', 'useI18n', 'useRuntimeConfig', 'useSwitchLocalePath',
  ]) delete global[name]
})

it('remembers the language selected in the consulting presentation', async () => {
  // Fails if the presentation changes its URL without saving the language.
  global.$fetch = jest.fn().mockResolvedValue({ hero: { title: 'Consulting' } })
  global.navigateTo = jest.fn()
  global.useAsyncData = async (key, handler) => ({ data: ref(await handler()) })
  global.useConsultingTheme = useConsultingTheme
  global.useHead = jest.fn()
  global.useI18n = () => ({ locale: ref('en-us'), t: (key) => key })
  global.useRuntimeConfig = () => ({})
  global.useSwitchLocalePath = () => (code) => `/${code}/consulting`
  const wrapper = mount({
    render: () => h(Suspense, null, { default: () => h(ConsultingPage) }),
  }, {
    global: {
      components: { BaseSegmented, ConsultingProgramView },
      stubs: {
        BaseAlert: true,
        ConsultingProgramSkeleton: true,
        ConsultingOnboarding: { template: '<div />', methods: { start() {} } },
        PublicDocumentAction: true,
        PublicDocumentShareButton: true,
      },
    },
  })
  await flushPromises()

  await wrapper.get('[data-testid="consulting-language-es"]').trigger('click')

  expect(localStorage.getItem('chosen_locale')).toBe('es-co')
  expect(global.navigateTo).toHaveBeenCalledWith('/es-co/consulting')
})
