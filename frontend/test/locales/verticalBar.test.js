import { readdirSync } from 'node:fs'
import { join } from 'node:path'
import { createI18n } from 'vue-i18n'

const LOCALES = join(__dirname, '../../locales')
const NAMESPACES = readdirSync(LOCALES)
const readLanguage = (file) => Object.fromEntries(
  NAMESPACES.map((name) => [name, require(join(LOCALES, name, file)).default]),
)
const messages = { 'es-co': readLanguage('es.js'), 'en-us': readLanguage('en.js') }

/** Every text of a language, as [path, text]. */
const textsIn = (node, path) => Object.entries(node ?? {}).flatMap(([key, value]) => (
  typeof value === 'string' ? [[`${path}.${key}`, value]] : textsIn(value, `${path}.${key}`)
))

/** A bare bar splits the text in "singular | plural"; without a count, only the first part is shown. */
const losesText = ([, text]) => text.replaceAll("{'|'}", '').includes('|') && !/\{(n|count)\}/.test(text)

describe('texts with a vertical bar', () => {
  // Bug caught: the title of the tab, or the help of a filter, stops at the bar and the rest is never seen.
  it.each([
    ['es-co', 'secureLinks.pageTitle', 'Enlace seguro | Project App.'],
    ['en-us', 'secureLinks.pageTitle', 'Secure link | Project App.'],
    ['es-co', 'financing.metaTitle', 'Programa de Alianza para productos de software | Project App.'],
    ['es-co', 'buildingWithUs.metaTitle', 'Building with Us | Incuba tu producto con Project App.'],
    ['es-co', 'buildingOnDemand.metaTitle', 'Building on Demand | Tu célula Scrum con Project App.'],
    ['en-us', 'consulting.metaTitle', 'Business consulting and advisory | ProjectApp'],
    ['en-us', 'procurement.keywordHelp', 'Keywords or UNSPSC codes. All other configured filters must also match. Separate phrases with | and selections with commas.'],
  ])('shows the whole text in %s: %s', (locale, key, text) => {
    const { t } = createI18n({ legacy: false, locale, messages }).global

    expect(t(key)).toBe(text)
  })

  // Bug caught: a new title written as "Page | Project App." loses the brand again, in either language.
  it('has a bare bar only between a singular and its plural', () => {
    expect(textsIn(messages, 'texts').filter(losesText)).toEqual([])
  })

  // Bug caught: escaping every bar would leave "1 día | 1 días" in the validity of a secure link.
  it('still picks the singular or the plural of a real count', () => {
    const { t } = createI18n({ legacy: false, locale: 'es-co', messages }).global

    expect([1, 7].map((days) => t('secureLinks.days', days))).toEqual(['1 día', '7 días'])
  })
})
