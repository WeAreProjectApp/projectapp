import { flushPromises, mount } from '@vue/test-utils'
import { createI18n, useI18n } from 'vue-i18n'
import IssueScreenshot from '../../../../components/platform/issues/IssueScreenshot.vue'
import platformIssues from '../../../../locales/platformIssues/es'
import { usePlatformApi } from '../../../../composables/usePlatformApi'

jest.mock('../../../../composables/usePlatformApi', () => ({ usePlatformApi: jest.fn() }))

const FIRST = '/api/accounts/projects/1/issue-reports/bug/2/screenshot/'
const SECOND = '/api/accounts/projects/1/issue-reports/bug/5/screenshot/'

function deferred() {
  let resolve
  const promise = new Promise((complete) => { resolve = complete })
  return { promise, resolve }
}

describe('IssueScreenshot', () => {
  const original = { create: URL.createObjectURL, revoke: URL.revokeObjectURL }
  let get
  let released

  beforeEach(() => {
    released = []
    get = jest.fn()
    usePlatformApi.mockReturnValue({ get })
    global.useI18n = useI18n
    URL.createObjectURL = (content) => `blob:${content}`
    URL.revokeObjectURL = (address) => { released.push(address) }
  })

  afterEach(() => {
    delete global.useI18n
    URL.createObjectURL = original.create
    URL.revokeObjectURL = original.revoke
  })

  function show(url = FIRST) {
    const i18n = createI18n({ legacy: false, locale: 'es-co', messages: { 'es-co': { platformIssues } } })
    return mount(IssueScreenshot, { props: { url }, global: { plugins: [i18n] } })
  }

  it('asks for the screenshot with the session and shows what came back', async () => {
    // Falla si la imagen se pide directo: el servidor la niega y queda un recuadro roto.
    get.mockResolvedValue({ data: 'bug-2' })

    const wrapper = show()
    await flushPromises()

    expect(get).toHaveBeenCalledWith(FIRST, { responseType: 'blob', baseURL: '' })
    expect(wrapper.get('img').attributes('src')).toBe('blob:bug-2')
    expect(wrapper.get('a').attributes('href')).toBe('blob:bug-2')
  })

  it('says that the screenshot could not be loaded', async () => {
    // Falla si el detalle se queda en «Cargando» o no dice nada.
    get.mockRejectedValue(new Error('404'))

    const wrapper = show()
    await flushPromises()

    expect(wrapper.get('[role="alert"]').text()).toBe('No pudimos cargar la captura. Cierra este detalle y vuelve a abrirlo.')
    expect(wrapper.find('img').exists()).toBe(false)
  })

  it('does not show the screenshot of the previous ticket when it arrives late', async () => {
    // Falla si al pasar de un ticket a otro queda la imagen del anterior.
    const late = deferred()
    get.mockImplementationOnce(() => late.promise).mockResolvedValueOnce({ data: 'bug-5' })
    const wrapper = show()

    await wrapper.setProps({ url: SECOND })
    await flushPromises()
    late.resolve({ data: 'bug-2' })
    await flushPromises()

    expect(wrapper.get('img').attributes('src')).toBe('blob:bug-5')
  })

  it('releases the image when the detail closes', async () => {
    // Falla si cada detalle que se abre deja su imagen ocupando memoria.
    get.mockResolvedValue({ data: 'bug-2' })
    const wrapper = show()
    await flushPromises()

    wrapper.unmount()

    expect(released).toEqual(['blob:bug-2'])
  })
})
