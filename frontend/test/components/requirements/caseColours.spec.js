/**
 * What somebody follows to test a case has to be seen with every colour that an account can choose. With one of them the
 * numbers of the steps ended up white on white, and whoever tested believed that there was no list.
 */
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { mount } from '@vue/test-utils'
import RequirementBody from '~/components/requirements/outline/RequirementBody.vue'
import RequirementTestData from '~/components/requirements/outline/RequirementTestData.vue'
import { usePlatformCustomTheme } from '~/composables/usePlatformCustomTheme'
import { usePlatformTheme } from '~/composables/usePlatformTheme'
import { contrastRatio } from '~/utils/themeContrast'
import tailwind from '../../../tailwind.config'
import { datum, outlineI18n } from '../../helpers/requirementOutline'

jest.mock('~/stores/platform-auth', () => ({ usePlatformAuthStore: () => ({ user: null }) }))
jest.mock('~/composables/usePlatformApi', () => ({ usePlatformApi: () => ({ request: jest.fn() }) }))

const css = readFileSync(resolve(__dirname, '../../../assets/styles/theme.css'), 'utf8')
/** The tokens that theme.css gives to each theme. The dark ones go over the light ones. */
const tokensOf = opening => Object.fromEntries([...css.slice(css.indexOf(opening), css.indexOf('\n}', css.indexOf(opening)))
  .matchAll(/(--color-[\w-]+-rgb):\s*(\d+) (\d+) (\d+);/g)].map(([, name, ...channels]) => [name, channels.map(Number)]))
const light = tokensOf(':root,')
const THEMES = { light, dark: { ...light, ...tokensOf('.dark,') } }
const hex = channels => '#' + channels.map(channel => Math.round(channel).toString(16).padStart(2, '0')).join('')
/** The raised box is a solid colour by day and a veil over the card at night. */
const RAISED = { light: '#f8fafc', dark: hex(THEMES.dark['--color-surface-rgb'].map(channel => channel * 0.96 + 255 * 0.04)) }

const body = { description: '', roles: [{ name: 'Lector', actions: '- Buscar', visibility: '' }], expected_result: '',
  workflows: [{ trigger: '', note: '', steps: Array.from({ length: 12 }, (_item, index) => `Paso número ${index + 1}`) }] }
let wrappers
/** What has to be seen, with the classes that paint it: the measure follows them if somebody changes them. */
async function painted() {
  const read = mount(RequirementBody, { props: { content: body } })
  const data = mount(RequirementTestData, { props: { title: 'Datos', entries: [datum('g1', 'Dirección', 'https://biblioteca.example.test')] } })
  wrappers = [read, data]
  await read.get('[data-testid="requirement-roles"] button').trigger('click')
  return {
    numbers: read.get('ol').classes().filter(name => name.startsWith('marker:')).map(name => name.slice(7)),
    role: read.get('[data-testid="requirement-roles"] .font-semibold:not(strong)').classes(),
    icon: data.get('header svg').classes(), address: data.get('a').classes(),
  }
}
/** The colour of some classes on the page as it is now. Without one of its own, a text takes the one of the page. */
function colourOf(classes, theme) {
  const name = classes.map(item => item.match(/^text-(text-[a-z]+)$/)?.[1]).find(Boolean) || 'text-default'
  const token = tailwind.theme.extend.colors[name].match(/--color-[\w-]+/)[0]
  const own = document.documentElement.style.getPropertyValue(token)
  return hex(own ? own.split(' ').map(Number) : THEMES[theme][token])
}
const measured = (parts, theme) => {
  const [card, raised] = [hex(THEMES[theme]['--color-surface-rgb']), RAISED[theme]]
  return { numbers: contrastRatio(colourOf(parts.numbers, theme), card), role: contrastRatio(colourOf(parts.role, theme), card),
    icon: contrastRatio(colourOf(parts.icon, theme), raised), address: contrastRatio(colourOf(parts.address, theme), raised) }
}
const hidden = ({ numbers, role, icon, address }) => numbers < 4.5 || role < 4.5 || icon < 3 || address < 4.5

beforeEach(() => { global.useI18n = () => outlineI18n() })
afterEach(() => { wrappers.forEach(wrapper => wrapper.unmount()); document.documentElement.removeAttribute('style'); delete global.useI18n })

it.each(['light', 'dark'])('keeps the steps and their data in sight with the 81 colours of an account, in the %s theme', async (theme) => {
  const parts = await painted()
  const custom = usePlatformCustomTheme()
  usePlatformTheme().isDark.value = theme === 'dark'
  const seen = custom.THEME_COLORS.flatMap(({ shades }) => shades).map((shade) => {
    custom.themeColor.value = shade
    custom.applyTheme()
    return { shade, ...measured(parts, theme) }
  })
  expect(seen).toHaveLength(81)
  expect(seen.filter(hidden)).toEqual([])
})

// Lo que pasó: el color de la cuenta quedó igual al de la tarjeta, y los números desaparecieron.
it.each(['light', 'dark'])('keeps them in sight when the colour of the account is the one of the card, in the %s theme', async (theme) => {
  const parts = await painted()
  const card = THEMES[theme]['--color-surface-rgb'].join(' ')
  for (const token of ['text-brand', 'primary', 'primary-strong', 'accent', 'accent-strong', 'focus-ring', 'on-primary', 'on-accent', 'on-brand']) {
    document.documentElement.style.setProperty(`--color-${token}-rgb`, card)
  }
  expect(hidden(measured(parts, theme))).toBe(false)
})

it('writes the numbers of the steps in bold', async () => {
  expect((await painted()).numbers).toContain('font-bold')
})
