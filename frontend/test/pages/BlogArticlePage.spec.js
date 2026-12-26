/**
 * Tests for the public article page of the blog.
 *
 * Covers: an article that loads, one that does not load and its second try, one
 * that does not exist, what is on screen in the meantime, and going back to one
 * that was already read.
 *
 * The page runs with the real blog store: only the HTTP call and what surrounds
 * the article are replaced. Unless a test says otherwise, the reader arrives from
 * another page of the site, so the browser is the one that asks for the article.
 */
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { defineComponent, h, reactive, ref, Suspense } from 'vue'

jest.mock('../../stores/services/request_http', () => ({
  get_request: jest.fn(),
  create_request: jest.fn(),
  patch_request: jest.fn(),
  delete_request: jest.fn(),
}))
jest.mock('../../animations', () => ({ fadeUp: () => {} }))
jest.mock('../../composables/usePageEntrance', () => ({ usePageEntrance: () => {} }))
jest.mock('../../components/sections/ContactSection.vue', () => ({ template: '<section />' }))
jest.mock('../../components/sections/FooterSection.vue', () => ({ template: '<footer />' }))
jest.mock('../../components/blog/BlogContentRenderer.vue', () => ({
  props: ['htmlContent'],
  template: '<div>{{ htmlContent }}</div>',
}))

import ArticlePage from '../../pages/blog/[slug].vue'
import { useBlogStore } from '../../stores/blog'

const { get_request } = require('../../stores/services/request_http')

enableAutoUnmount(afterEach)
const GLOBAL_NAMES = [
  '$fetch', 'useAsyncData', 'useHead', 'useI18n', 'useLocaleHead', 'useLocalePath', 'useRoute', 'useRuntimeConfig',
  'useState',
]
const originalGlobals = Object.fromEntries(GLOBAL_NAMES.map((name) => [name, global[name]]))

const READ_BEFORE = { id: 1, slug: 'read-before', title: 'Read before', excerpt: 'The previous one.' }
const REQUESTED = { id: 2, slug: 'requested', title: 'Requested', excerpt: 'The one asked for.' }
const NEUTRAL_TITLE = 'Blog — Project App.'
const ONLY_THE_WAY_BACK = 'Volver al blog'

let pinia
let locale
let route
let server
let answers

const loads = (data) => async () => ({ data })
const fails = (status) => async () => { throw Object.assign(new Error('Request failed'), { response: { status } }) }

async function mountPage() {
  const Host = defineComponent({
    render: () => h(Suspense, null, { default: () => h(ArticlePage) }),
  })
  const wrapper = mount(Host, {
    global: {
      plugins: [pinia],
      stubs: {
        NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
        BaseRichTextContent: { props: ['source'], template: '<p>{{ source }}</p>' },
      },
    },
  })
  await flushPromises()
  return wrapper
}

const tabTitle = () => global.useHead.mock.calls[0][0].title.value
const structuredData = () => global.useHead.mock.calls[1][0]().script
const timesAsked = () => get_request.mock.calls.filter(([url]) => url.startsWith('blog/requested/')).length

describe('blog article page', () => {
  beforeEach(() => {
    jest.spyOn(console, 'error').mockImplementation(() => {})
    jest.spyOn(window, 'scrollTo').mockImplementation(() => {})
    pinia = createPinia()
    setActivePinia(pinia)
    locale = ref('es-co')
    route = reactive({ params: { slug: 'requested' }, fullPath: '/es-co/blog/requested' })
    server = null
    answers = { list: loads({ results: [] }), requested: loads(REQUESTED) }
    get_request.mockImplementation((url) => answers[url.startsWith('blog/?') ? 'list' : url.split('/')[1]]())

    // Mirrors Nuxt: what the server left, or what the handler gives in the browser, where a failure
    // is not thrown. Its own way of asking gets the same answers as the store, whichever the page uses.
    global.useAsyncData = async (key, handler) => {
      if (server) return server
      try {
        return { data: ref(await handler()), error: ref(null) }
      } catch ({ response }) {
        return { data: ref(null), error: ref({ statusCode: response.status }) }
      }
    }
    global.$fetch = async (url) => (await get_request(url.replace('/api/', ''))).data
    const states = {}
    global.useState = (key, init) => { states[key] ||= ref(init()); return states[key] }
    global.useHead = jest.fn()
    global.useI18n = () => ({ locale })
    global.useLocaleHead = () => ref({ htmlAttrs: { lang: 'es-CO' }, link: [] })
    global.useLocalePath = () => (path) => `/es-co${path}`
    global.useRoute = () => route
    global.useRuntimeConfig = () => ({})
  })

  afterEach(() => {
    get_request.mockReset()
    jest.restoreAllMocks()
  })

  afterAll(() => {
    Object.entries(originalGlobals).forEach(([name, value]) => {
      if (value === undefined) delete global[name]
      else global[name] = value
    })
  })

  it.each([
    ['es-co', 'No pudimos cargar este artículo.', 'Reintentar'],
    ['en-us', "We couldn't load this article.", 'Try again'],
  ])('%s: says that the article did not load, instead of showing the one read before', async (code, message, retry) => {
    // Bug caught: the previous article stays, with its title and its data, as if it were the one that failed.
    locale.value = code
    useBlogStore().currentPost = READ_BEFORE
    answers.requested = fails(500)

    const wrapper = await mountPage()

    expect(wrapper.get('h1').text()).toBe(message)
    expect(wrapper.get('[role="alert"] button').text()).toBe(retry)
    expect(wrapper.text()).not.toContain(READ_BEFORE.title)
    expect(tabTitle()).toBe(NEUTRAL_TITLE)
    expect(structuredData()).toEqual([])
  })

  it('shows the requested article when the second try loads', async () => {
    // Bug caught: the button does nothing, or the message stays over an article that did load.
    answers.requested = fails(500)
    const wrapper = await mountPage()
    answers.requested = loads(REQUESTED)

    await wrapper.get('[role="alert"] button').trigger('click')
    await flushPromises()

    expect(wrapper.get('h1').text()).toBe('Requested')
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    expect(tabTitle()).toBe('Requested — Project App.')
    expect(JSON.parse(structuredData()[0].innerHTML)['@graph'][0].headline).toBe('Requested')
  })

  it('opens an article whose first request failed, without telling the reader', async () => {
    // Bug caught: a single failure, as short as the server restarting, is told as an article that did not load.
    const inTurn = [fails(502), loads(REQUESTED)]
    answers.requested = () => inTurn.shift()()

    const wrapper = await mountPage()

    expect(wrapper.get('h1').text()).toBe('Requested')
    expect(timesAsked()).toBe(2)
  })

  it('asks twice at most, on its own and every time the reader tries again', async () => {
    // Bug caught: the request that the page repeats adds up with each try, against a server that is down.
    answers.requested = fails(500)
    const wrapper = await mountPage()
    expect(timesAsked()).toBe(2)

    await wrapper.get('[role="alert"] button').trigger('click')
    await flushPromises()

    expect(timesAsked()).toBe(4)
    expect(wrapper.get('h1').text()).toBe('No pudimos cargar este artículo.')
  })

  it('still says that an article does not exist, with nothing to try again', async () => {
    // Bug caught: a wrong address is asked for again, or offers a second try, that can never work.
    answers.requested = fails(404)

    const wrapper = await mountPage()

    expect(wrapper.get('h1').text()).toBe('Artículo no encontrado')
    expect(wrapper.findAll('button')).toHaveLength(0)
    expect(timesAsked()).toBe(1)
  })

  it('waits for the article without showing the one read before', async () => {
    // Bug caught: until it loads, the previous article passes for the new one, or the page says that it failed.
    useBlogStore().currentPost = READ_BEFORE
    answers.requested = () => new Promise(() => {})

    const wrapper = await mountPage()

    expect(wrapper.text()).toBe(ONLY_THE_WAY_BACK)
    expect(tabTitle()).toBe(NEUTRAL_TITLE)
  })

  it('asks again from the browser for what the server could not load', async () => {
    // Bug caught: the generated page says that the article did not load before the browser had a chance.
    let answer
    server = { data: ref(null), error: ref({ statusCode: 500 }) }
    answers.requested = () => new Promise((resolve) => { answer = resolve })
    const wrapper = await mountPage()
    expect(wrapper.text()).toBe(ONLY_THE_WAY_BACK)

    answer({ data: REQUESTED })
    await flushPromises()

    expect(wrapper.get('h1').text()).toBe('Requested')
  })

  it('keeps the article of the server when the list of others does not load', async () => {
    // Bug caught: the failure of the related articles hides an article that is fine, or it is asked for twice.
    server = { data: ref(REQUESTED), error: ref(null) }
    answers.list = fails(500)

    const wrapper = await mountPage()

    expect(wrapper.get('h1').text()).toBe('Requested')
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    expect(get_request.mock.calls).toEqual([['blog/?lang=es&page=1&page_size=6']])
  })

  it.each([
    ['came with the page', () => ({ data: ref(REQUESTED), error: ref(null) })],
    ['the browser asked for', () => null],
  ])('shows at once, when going back, an article that %s', async (_origin, fromServer) => {
    // Bug caught: the page waits for the server again, too short to leave the reader where they stopped.
    server = fromServer()
    const firstTime = await mountPage()
    firstTime.unmount()
    server = null
    answers.requested = () => new Promise(() => {})

    const wrapper = await mountPage()

    expect(wrapper.get('h1').text()).toBe('Requested')
  })

  it('asks for the article in a language in which it was not read', async () => {
    // Bug caught: the article in Spanish shows up under the address of the English one.
    const inSpanish = await mountPage()
    inSpanish.unmount()
    locale.value = 'en-us'
    answers.requested = loads({ ...REQUESTED, title: 'Requested, in English' })

    const wrapper = await mountPage()

    expect(wrapper.get('h1').text()).toBe('Requested, in English')
  })

  it('ignores the answer for an article that is no longer the one asked for', async () => {
    // Bug caught: a slow answer replaces the article that the reader opened after it.
    let answerLate
    answers.requested = () => new Promise((resolve) => { answerLate = resolve })
    answers.next = loads({ ...REQUESTED, id: 3, slug: 'next', title: 'Next' })
    const wrapper = await mountPage()

    route.params.slug = 'next'
    await flushPromises()
    answerLate({ data: REQUESTED })
    await flushPromises()

    expect(wrapper.get('h1').text()).toBe('Next')
  })
})
