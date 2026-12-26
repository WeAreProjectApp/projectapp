import { flushPromises, mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import RequirementOutline from '~/components/requirements/outline/RequirementOutline.vue'
import { datum, library, outlineI18n, used } from '../../helpers/requirementOutline'

let wrapper
async function render(props = {}, options = {}) {
  global.useI18n = () => outlineI18n(options.language)
  wrapper = mount(RequirementOutline, { props: { outline: library(), ...props }, slots: options.slots, attachTo: options.attachTo ?? document.body })
  await flushPromises()
}
const node = key => wrapper.get(`[data-node="${key}"]`)
const caseIn = (place, key) => node(place).get(`[data-requirement="${key}"]`)
const toggleOf = article => article.get('[data-testid="requirement-toggle"]')
const bodies = () => wrapper.findAll('[data-testid="requirement-body"]')
const press = (testId) => wrapper.get(`[data-testid="${testId}"]`).trigger('click')
async function search(text) {
  await wrapper.get('[data-testid="requirement-search"]').setValue(text)
  await jest.advanceTimersByTimeAsync(1000)
}

beforeEach(() => { Element.prototype.scrollIntoView = jest.fn() })
afterEach(() => { wrapper.unmount(); delete global.useI18n; jest.useRealTimers() })

// Al entrar se ven los sitios abiertos y los casos cerrados, cada uno con su código y su título.
it('starts with places open over closed requirements', async () => {
  await render()
  expect(wrapper.findAll('h4 button').map(button => button.attributes('aria-expanded'))).toEqual(['true', 'true', 'true'])
  expect(toggleOf(caseIn('roles/lector', '12-REQ-001')).text().split(/\s{2,}/)).toEqual(['REQ-001', 'Buscar un libro', 'Fase 1'])
  expect(bodies()).toHaveLength(0)
})

// Los títulos bajan de a uno: categoría, sub-categoría, caso y sus partes.
it('keeps the headings in order', async () => {
  await render()
  await toggleOf(caseIn('roles/lector', '12-REQ-001')).trigger('click')
  const levels = wrapper.findAll('h1, h2, h3, h4, h5, h6').map(title => Number(title.element.tagName[1]))
  expect(Math.min(...levels)).toBe(3)
  expect(levels.filter((level, index) => index && level - levels[index - 1] > 1)).toEqual([])
})

it('shows the parts of a requirement in reading order', async () => {
  await render()
  await toggleOf(caseIn('roles/lector', '12-REQ-002')).trigger('click')
  const body = bodies()[0]
  expect(body.findAll('h6').map(title => title.text())).toEqual(['Descripción', 'Roles', 'Flujo', 'Resultado esperado', 'También sirven'])
  expect(body.findAll('ol > li').map(step => step.text())).toEqual(['Se comprueba el préstamo.', 'Se guarda su lugar.'])
  expect(body.text()).toContain('El lector pulsa «Reservar».')
  expect(body.get('[data-testid="requirement-expected"]').element.tagName).toBe('BLOCKQUOTE')
})

// Un nivel sin datos no se nombra: el caso enseña los suyos, los que señala, los dos o ninguno.
it.each([
  ['only its own', { test_data: [datum('d9', 'Libro', 'LIB-0101')] }, ['Datos de prueba de este caso · 1', 'También sirven']],
  ['only what it uses', { uses: [used(datum('r1', 'Cuenta', '`leo@example.test`'), 'roles', 'lector', 'Lector')] }, ['Datos de prueba de Lector · 1', 'También sirven']],
  ['both', { test_data: [datum('d9', 'Libro', 'LIB-0101')], uses: [used(datum('g1', 'Dirección', 'https://biblioteca.example.test'))] },
    ['Datos de prueba de este caso · 1', 'Datos de prueba generales · 1', 'También sirven']],
])('shows %s of the data of a requirement', async (_name, extra, titles) => {
  const outline = library()
  outline.requirements[1] = { ...outline.requirements[1], ...extra }
  await render({ outline, help: true })
  await toggleOf(caseIn('roles/lector', '12-REQ-002')).trigger('click')
  expect(bodies()[0].findAll('h6').map(title => title.text()).slice(4)).toEqual(titles)
})

it('names no data where there are none', async () => {
  const outline = library({ general: [] })
  outline.dimensions[0].subcategories[0].test_data = []
  await render({ outline, help: true })
  await toggleOf(caseIn('roles/lector', '12-REQ-002')).trigger('click')
  expect(bodies()[0].findAll('h6').map(title => title.text())).toEqual(['Descripción', 'Roles', 'Flujo', 'Resultado esperado'])
  expect(wrapper.find('[data-testid="requirement-test-data"]').exists()).toBe(false)
  expect(wrapper.text()).not.toMatch(/datos? de prueba|sin datos/i)
})

// Lo que el caso ya enseña no se ofrece otra vez abajo, y dice a cuántos casos les sirve.
it('says where a used datum comes from', async () => {
  const outline = library()
  outline.requirements[1].uses = [used(datum('r1', 'Cuenta', '`leo@example.test`', { has_password: true }), 'roles', 'lector', 'Lector')]
  await render({ outline })
  const article = caseIn('roles/lector', '12-REQ-002')
  await toggleOf(article).trigger('click')
  expect(article.get('[data-testid="requirement-used-data"]').text()).toContain('Sirve para sus 2 casos.')
  expect(article.get('[data-testid="requirement-inherited"]').findAll('button').map(line => line.text())).toEqual(['1 dato general'])
})

// Lo heredado se resume en una línea por nivel y se despliega ahí mismo.
it('unfolds inherited data where they are named', async () => {
  await render()
  const article = caseIn('roles/lector', '12-REQ-002')
  await toggleOf(article).trigger('click')
  const lines = article.get('[data-testid="requirement-inherited"]').findAll('button')
  expect(lines.map(line => line.text())).toEqual(['1 dato de Lector', '1 dato general'])
  await lines[1].trigger('click')
  expect(article.get('[data-entry="g1"]').text()).toContain('Este caso usa el suyo')
})

// En otra sub-categoría el caso es una referencia que se abre ahí mismo.
it('opens a reference in place', async () => {
  await render()
  const reference = caseIn('roles/bibliotecario', '12-REQ-002')
  expect(node('roles/bibliotecario').text()).toContain('También aplica aquí')
  await toggleOf(reference).trigger('click')
  expect(reference.text()).toContain('Descripción de Reservar un libro.')
  expect(bodies()).toHaveLength(1)
})

// «Abrir todo» no repite el caso que ya está entero en otro sitio.
it('opens each requirement once', async () => {
  jest.useFakeTimers()
  await render()
  await press('requirement-open-all')
  await jest.advanceTimersByTimeAsync(200)
  expect(bodies()).toHaveLength(3)
  await press('requirement-close-all')
  expect(bodies()).toHaveLength(0)
})

it('changes the dimension', async () => {
  await render()
  await wrapper.get('[data-testid="requirement-group-by"]').setValue('modulos')
  expect(wrapper.find('[data-node="modulos/catalogo"]').exists()).toBe(true)
  expect(wrapper.text()).toContain('Interna: el cliente no la ve')
})

it('filters by phase', async () => {
  await render()
  await wrapper.get('[data-testid="requirement-phase"]').setValue('13')
  expect(wrapper.findAll('[data-requirement]').map(item => item.attributes('data-requirement'))).toEqual(['13-REQ-003'])
  expect(wrapper.get('[data-testid="requirement-count"]').text()).toBe('1 caso')
})

it('does not name the only phase', async () => {
  const outline = library()
  await render({ outline: { ...outline, phases: outline.phases.slice(0, 1) } })
  expect(wrapper.find('[data-testid="requirement-phase"]').exists()).toBe(false)
  expect(toggleOf(caseIn('roles/lector', '12-REQ-001')).text()).not.toContain('Fase')
})

// Buscar deja y abre lo que coincide. Al borrar la búsqueda vuelve como estaba.
it('opens what a search finds', async () => {
  jest.useFakeTimers()
  await render()
  await search('ana@example.test')
  expect(wrapper.findAll('[data-requirement]')).toHaveLength(1)
  expect(bodies()).toHaveLength(1)
  await search('')
  expect(wrapper.findAll('[data-requirement]')).toHaveLength(4)
  expect(bodies()).toHaveLength(0)
})

it('explains an empty search', async () => {
  jest.useFakeTimers()
  await render()
  await search('astronauta')
  expect(wrapper.text()).toContain('Nada coincide con la búsqueda.')
})

// Un enlace compartido abre el caso y lleva el foco a su título.
it('takes a shared link to its requirement', async () => {
  await render({ focus: '13-REQ-003' })
  await nextTick()
  expect(caseIn('roles/-', '13-REQ-003').text()).toContain('Descripción de Recibir una devolución.')
  expect(document.activeElement).toBe(toggleOf(caseIn('roles/-', '13-REQ-003')).element)
  expect(bodies()).toHaveLength(1)
})

// Al volver, la página se dibuja aparte hasta que la anterior termina de salir.
it('takes nobody to a requirement until it is on the page', async () => {
  const arriving = document.createElement('div')
  await render({ focus: '13-REQ-003' }, { attachTo: arriving })
  expect(Element.prototype.scrollIntoView).not.toHaveBeenCalled()
  document.body.append(arriving)
  await new Promise(resolve => setTimeout(resolve, 100))
  expect(document.activeElement).toBe(toggleOf(caseIn('roles/-', '13-REQ-003')).element)
  arriving.remove()
})

it('ignores a link to something that is not here', async () => {
  await render({ focus: '99-REQ-001' })
  expect(wrapper.findAll('[data-testid="requirement-toggle"]')).toHaveLength(4)
  expect(bodies()).toHaveLength(0)
})

// El enlace acompaña al título del caso que se está leyendo.
it('shares the address of an open requirement', async () => {
  await render({ linkOf: key => `https://plataforma.example.test/?caso=${key}` })
  const links = () => wrapper.findAll('button[aria-label="Copiar enlace del caso"]')
  expect(links()).toHaveLength(0)
  await toggleOf(caseIn('roles/lector', '12-REQ-001')).trigger('click')
  expect(links()).toHaveLength(1)
})

const hints = () => wrapper.findAll('[data-testid="platform-hint"]').map(hint => hint.attributes('aria-label').replace('Ayuda sobre ', ''))

// La ayuda está sólo donde alguien se puede perder, y sólo para quien viene a probar.
it('explains what a visitor may not know', async () => {
  await render({ help: true })
  const closed = hints()
  await toggleOf(caseIn('roles/lector', '12-REQ-002')).trigger('click')
  expect(closed).toEqual(['Datos de prueba generales', 'Ver por', 'Datos de prueba de Lector', 'También aplica aquí'])
  expect(hints().filter(name => !closed.includes(name))).toEqual(['Resultado esperado', 'También sirven'])
})

it('leaves the team without help icons', async () => {
  await render()
  await toggleOf(caseIn('roles/lector', '12-REQ-002')).trigger('click')
  expect(bodies()).toHaveLength(1)
  expect(hints()).toEqual([])
})

// El reporte lleva el código, el título y la fase, porque un código se puede repetir entre fases.
it('reports a problem with the requirement already named', async () => {
  await render({ reportOf: title => `/bugs?title=${title}` })
  await toggleOf(caseIn('roles/lector', '12-REQ-001')).trigger('click')
  const report = wrapper.get('[data-testid="requirement-report"]')
  expect(report.text()).toBe('Reportar un problema')
  expect(report.attributes('to') ?? report.attributes('href')).toBe('/bugs?title=REQ-001 · Buscar un libro · Fase 1')
})

// Quien sale a reportar vuelve al mismo caso, también si lo leía como referencia.
it.each([['roles/lector', '12-REQ-001'], ['roles/bibliotecario', '12-REQ-002']])('says which requirement of %s is left', async (at, key) => {
  await render({ reportOf: title => `/bugs?title=${title}` })
  await toggleOf(caseIn(at, key)).trigger('click')
  await press('requirement-report')
  expect(wrapper.emitted('leave')).toEqual([[key]])
})

it('speaks the language of the page', async () => {
  await render({}, { language: 'en-us' })
  expect(wrapper.text()).toContain('Profiles')
  expect(node('roles/lector').text()).toContain('Reader')
  expect(wrapper.get('[data-testid="requirement-open-all"]').text()).toBe('Open all')
})

it('says when there is nothing to read yet', async () => {
  await render({ outline: library({ count: 0, requirements: [], dimensions: [], general: [] }) })
  expect(wrapper.text()).toContain('Todavía no hay casos en este levantamiento.')
})

// Quien edita recibe el nivel exacto de cada recuadro.
it('gives each level to whoever edits it', async () => {
  const slot = '<template #level-actions="{ target, label }"><i class="level">{{ JSON.stringify(target) }} {{ label }}</i></template>'
  await render({}, { slots: { 'level-actions': slot } })
  expect(wrapper.findAll('.level').map(item => item.text())).toEqual([
    '{"general":true} todo el levantamiento', '{"category":"roles","subcategory":"lector"} Lector'])
})
