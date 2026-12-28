/**
 * Public-only analytics/marketing loader.
 *
 * GTM, Microsoft Clarity, Google Ads (gtag.js) and the Facebook Pixel are
 * injected here — lazily and ONLY while the user is on a public marketing
 * route. Private areas (panel, platform, proposal, diagnostic) never load any
 * of these tags, so they are never reported to Analytics/Ads/Clarity/Meta.
 *
 * The tags previously lived in nuxt.config.ts `head`, which loaded them on
 * every route. They were moved here so the route can gate them.
 *
 * A document belongs to one area, public or private, from the first page to the
 * last. Going to the other area opens a new document, and only a public one
 * loads the tags.
 *
 * Note: Cal.com (the booking widget) is NOT analytics and stays global in
 * nuxt.config.ts. The Google Ads conversion helpers in useGtagConversions.js
 * keep working because `window.gtag` is defined here before any conversion can
 * fire (conversions only happen on public pages).
 */
import { openDocument } from '~/utils/openDocument'
import { isPrivateRoute } from '~/utils/privateRoute'

const loadGoogleTagManager = () => {
  /* eslint-disable */
  ;(function (w, d, s, l, i) {
    w[l] = w[l] || []
    w[l].push({ 'gtm.start': new Date().getTime(), event: 'gtm.js' })
    const f = d.getElementsByTagName(s)[0]
    const j = d.createElement(s)
    const dl = l != 'dataLayer' ? '&l=' + l : ''
    j.async = true
    j.src = 'https://www.googletagmanager.com/gtm.js?id=' + i + dl
    f.parentNode.insertBefore(j, f)
  })(window, document, 'script', 'dataLayer', 'GTM-564CMQCG')
  /* eslint-enable */
}

const loadClarity = () => {
  /* eslint-disable */
  ;(function (c, l, a, r, i, t, y) {
    c[a] = c[a] || function () {
      ;(c[a].q = c[a].q || []).push(arguments)
    }
    t = l.createElement(r)
    t.async = 1
    t.src = 'https://www.clarity.ms/tag/' + i
    y = l.getElementsByTagName(r)[0]
    y.parentNode.insertBefore(t, y)
  })(window, document, 'clarity', 'script', 'vm01q8i9wc')
  /* eslint-enable */
}

const loadGoogleAds = () => {
  window.dataLayer = window.dataLayer || []
  // Keep the canonical gtag signature so useGtagConversions.js can call it.
  function gtag() {
    window.dataLayer.push(arguments)
  }
  window.gtag = window.gtag || gtag

  const s = document.createElement('script')
  s.async = true
  s.src = 'https://www.googletagmanager.com/gtag/js?id=AW-16942315762'
  document.head.appendChild(s)

  window.gtag('js', new Date())
  window.gtag('config', 'AW-16942315762')
}

const loadFacebookPixel = () => {
  /* eslint-disable */
  ;(function (f, b, e, v, n, t, s) {
    if (f.fbq) return
    n = f.fbq = function () {
      n.callMethod ? n.callMethod.apply(n, arguments) : n.queue.push(arguments)
    }
    if (!f._fbq) f._fbq = n
    n.push = n
    n.loaded = !0
    n.version = '2.0'
    n.queue = []
    t = b.createElement(e)
    t.async = !0
    t.src = v
    s = b.getElementsByTagName(e)[0]
    s.parentNode.insertBefore(t, s)
  })(window, document, 'script', 'https://connect.facebook.net/en_US/fbevents.js')
  /* eslint-enable */
  window.fbq('init', '1870177640258815')
  window.fbq('track', 'PageView')
}

const loadTags = () => {
  // They read where a visit comes from, and the pages of this site are not for them to know.
  if (document.referrer.startsWith(`${window.location.origin}/`)) {
    Reflect.defineProperty(document, 'referrer', { value: '', configurable: true })
  }
  loadGoogleTagManager()
  loadClarity()
  loadGoogleAds()
  loadFacebookPixel()
}

export default defineNuxtPlugin(() => {
  // The area comes from the address: the router stays on "/" when the first page fails to load.
  const isPrivate = isPrivateRoute(window.location.pathname)
  if (!isPrivate) loadTags()

  useRouter().beforeEach((to) => {
    const sameArea = isPrivateRoute(to.path) === isPrivate
    if (!sameArea) openDocument(to.fullPath)
    return sameArea
  })
})
