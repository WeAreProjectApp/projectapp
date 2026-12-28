import { flushPromises, mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import RequirementOutline from '~/components/requirements/outline/RequirementOutline.vue'
import { datum, leftApart, library, outlineI18n, singleList, used } from '../../helpers/requirementOutline'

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

const said = element => element.text().replace(/\s+/g, ' ')

// Al entrar se ven los sitios abiertos y los casos cerrados. Primero el título, y al lado su código.
it('starts with places open over closed requirements', async () => {
  await render()
  expect(wrapper.findAll('h4 button').map(button => button.attributes('aria-expanded'))).toEqual(['true', 'true', 'true'])
  expect(said(toggleOf(caseIn('roles/lector', '12-REQ-001')))).toBe('Buscar un libro REQ-001 Fase 1')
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
  expect(body.findAll('h6').map(said)).toEqual(['Descripción', 'Pasos', 'Resultado esperado', 'También te sirven · 2'])
  expect(said(body.get('[data-testid="requirement-roles"]'))).toBe('Quién lo hace: Lector')
  expect(body.findAll('ol > li').map(step => step.text())).toEqual(['Se comprueba el préstamo.', 'Se guarda su lugar.'])
  expect(body.text()).toContain('El lector pulsa «Reservar».')
  expect(body.get('[data-testid="requirement-expected"]').element.tagName).toBe('BLOCKQUOTE')
})

// Quién lo hace va en un renglón. Lo que puede hacer y ver se abre ahí mismo.
it('unfolds what a role can do', async () => {
  await render()
  await toggleOf(caseIn('roles/lector', '12-REQ-002')).trigger('click')
  const roles = bodies()[0].get('[data-testid="requirement-roles"]')
  expect(roles.text()).not.toContain('Filtrar')
  await roles.get('button').trigger('click')
  expect(roles.findAll('li').map(item => item.text())).toEqual(['Buscar', 'Filtrar'])
})

// Un nivel sin datos no se nombra: el caso enseña los suyos, los que señala, los dos o ninguno.
it.each([
  ['only its own', { test_data: [datum('d9', 'Libro', 'LIB-0101')] }, ['Datos para este caso', 'Sólo para este caso · 1', 'También te sirven · 2']],
  ['only what it uses', { uses: [used(datum('r1', 'Cuenta', '`leo@example.test`'), 'roles', 'lector', 'Lector')] }, ['Datos para este caso', 'De Lector · 1', 'También te sirven · 1']],
  ['both', { test_data: [datum('d9', 'Libro', 'LIB-0101')], uses: [used(datum('g1', 'Dirección', 'https://biblioteca.example.test'))] },
    ['Datos para este caso', 'Sólo para este caso · 1', 'Datos de prueba generales · 1', 'También te sirven · 1']],
])('shows %s of the data of a requirement', async (_name, extra, titles) => {
  const outline = library()
  outline.requirements[1] = { ...outline.requirements[1], ...extra }
  await render({ outline, help: true })
  await toggleOf(caseIn('roles/lector', '12-REQ-002')).trigger('click')
  expect(bodies()[0].findAll('h6').map(said).slice(3)).toEqual(titles)
})

it('names no data where there are none', async () => {
  const outline = library({ general: [] })
  outline.dimensions[0].subcategories[0].test_data = []
  await render({ outline, help: true })
  await toggleOf(caseIn('roles/lector', '12-REQ-002')).trigger('click')
  expect(bodies()[0].findAll('h6').map(said)).toEqual(['Descripción', 'Pasos', 'Resultado esperado'])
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
  expect(said(article.get('[data-testid="requirement-inherited"] button'))).toBe('También te sirven · 1')
})

// Un dato que el cliente no ve no puede parecerse a uno que sí.
it('tells the team that the client does not see a used datum', async () => {
  const outline = library()
  outline.dimensions.push(leftApart(datum('a1', 'Cuenta', 'La de antes')))
  outline.requirements[1].uses = [used(datum('a1', 'Cuenta', 'La de antes'), 'cliente-anterior-1', 'nivel-1', 'Roles: Lector')]
  await render({ outline, team: true })
  const article = caseIn('roles/lector', '12-REQ-002')
  await toggleOf(article).trigger('click')
  const box = article.get('[data-testid="requirement-used-data"]')
  expect(said(box.get('h6'))).toBe('De Roles: Lector · 1')
  expect(box.get('[data-testid="requirement-data-warning"]').text()).toBe('Está en «Cliente anterior 1: Nora Díaz, hasta el 27/12/2026»: el cliente no lo ve')
})

it('gives no warning about a used datum that the client sees', async () => {
  const outline = library()
  outline.requirements[1].uses = [used(datum('r1', 'Cuenta', '`leo@example.test`'), 'roles', 'lector', 'Lector')]
  await render({ outline, team: true })
  await toggleOf(caseIn('roles/lector', '12-REQ-002')).trigger('click')
  expect(wrapper.find('[data-testid="requirement-data-warning"]').exists()).toBe(false)
})

// Cada nivel dice con palabras a quién le sirven sus datos.
it('says for whom the data of each level work', async () => {
  const outline = library()
  outline.dimensions[0].test_data = [datum('x', 'Ingreso', 'Con correo')]
  await render({ outline })
  expect(wrapper.findAll('[data-testid="requirement-data-note"]').map(note => note.text())).toEqual([
    'Sirven para todos los casos.', 'Sirven para todos los grupos de esta lista.', 'Sirven para los 2 casos de Lector.'])
})

// Lo que no hace falta para el caso espera cerrado, y al abrirlo cada recuadro dice de dónde viene.
it('unfolds the other data that also work', async () => {
  await render()
  const article = caseIn('roles/lector', '12-REQ-002')
  await toggleOf(article).trigger('click')
  const others = article.get('[data-testid="requirement-inherited"]')
  expect(others.find('[data-testid="requirement-test-data"]').exists()).toBe(false)
  await others.get('button').trigger('click')
  expect(others.findAll('[data-testid="requirement-test-data"]').map(box => said(box.get('h6')))).toEqual(['De Lector · 1', 'Datos de prueba generales · 1'])
  expect(others.findAll('[data-testid="requirement-data-note"]').map(note => note.text())).toEqual(['Sirve para sus 2 casos.', 'Sirve para todos los casos.'])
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

// Sin clasificar, lo primero son los casos. Lo del cliente anterior se elige aparte, y se puede volver.
it('starts with the cases before what a previous client left', async () => {
  const keys = library().requirements.map(row => row.key)
  await render({ outline: library({ dimensions: [singleList(keys), leftApart(datum('a1', 'Cuenta', 'La de antes'))] }) })
  const list = wrapper.get('[data-testid="requirement-group-by"]')
  expect(list.findAll('option').map(option => option.text())).toEqual(['Todos los casos', 'Cliente anterior 1: Nora Díaz, hasta el 27/12/2026'])
  expect([list.element.value, wrapper.findAll('h3').at(-1).text()]).toEqual(['', 'Todos los casos'])
  await list.setValue('cliente-anterior-1')
  expect(wrapper.text()).toContain('La de antes')
  await list.setValue('')
  expect(wrapper.text()).not.toContain('La de antes')
  expect(wrapper.findAll('[data-testid="requirement-toggle"]')).toHaveLength(3)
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
  expect(hints().filter(name => !closed.includes(name))).toEqual(['Resultado esperado', 'También te sirven'])
})

it('leaves the team without help icons', async () => {
  await render()
  await toggleOf(caseIn('roles/lector', '12-REQ-002')).trigger('click')
  expect(bodies()).toHaveLength(1)
  expect(hints()).toEqual([])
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

// ── En una entrega: cada caso dice cómo va, y sólo se abre lo que toca ──

const place = (status, extra = {}) => ({ requirement_id: 1, stage_id: 3, stage: 'Préstamos', status, version: 1, edition: 1, answer: null, changed: null, ...extra })
function delivered(...places) {
  const outline = library()
  outline.requirements.forEach((row, index) => { row.delivery = typeof places[index] === 'string' ? place(places[index]) : places[index] })
  return outline
}
const nodes = () => wrapper.findAll('[data-testid="requirement-node-toggle"]').map(button => button.attributes('aria-expanded'))

it('starts with only the group of the next case open', async () => {
  await render({ outline: delivered('approved', 'approved', 'in_review'), turn: 'client' })
  expect(nodes()).toEqual(['false', 'false', 'true'])
})

// Al responder, el grupo no se cierra debajo de quien está leyendo.
it('keeps the group open after its case is answered', async () => {
  await render({ outline: delivered('in_review', 'approved', 'in_review'), turn: 'client' })
  await wrapper.setProps({ outline: delivered('approved', 'approved', 'in_review') })
  expect(nodes()).toEqual(['true', 'false', 'false'])
})

it('counts what is approved in each group', async () => {
  await render({ outline: delivered('approved', 'in_review', 'rejected'), turn: 'client' })
  expect(wrapper.findAll('[data-testid="requirement-node-count"]').map(count => count.text())).toEqual([
    '2 casos · 1 aprobado', '1 caso · ninguno aprobado', '1 caso · ninguno aprobado'])
})

it.each([
  ['the client', false, ['Aprobado', 'En revisión te toca probarlo', 'Rechazado lo corrige el equipo']],
  ['the team', true, ['Aprobado', 'En revisión espera al cliente', 'Rechazado te toca corregirlo']],
])('tells %s whose turn it is', async (_who, team, states) => {
  await render({ outline: delivered('approved', 'in_review', 'rejected'), turn: team ? 'team' : 'client', team })
  expect(wrapper.findAll('[data-requirement] [data-testid="requirement-state"]').map(said)).toEqual(states)
})

// Un caso de dos grupos se responde en uno. En el otro dice cómo va y lleva allá.
it('takes a reference to the place where it is answered', async () => {
  await render({ outline: delivered('approved', 'in_review', 'in_review'), turn: 'client' })
  const reference = wrapper.get('[data-reference="12-REQ-002"]')
  expect(said(reference.get('button'))).toBe('Reservar un libro REQ-002')
  expect(reference.get('button + span').text()).toBe('Se lee y se responde en «Lector»')
  expect(said(reference.get('[data-testid="requirement-state"]'))).toBe('En revisión te toca probarlo')
  await reference.get('button').trigger('click')
  await flushPromises()
  expect(document.activeElement).toBe(toggleOf(caseIn('roles/lector', '12-REQ-002')).element)
})

it('goes on with the next case that waits', async () => {
  await render({ outline: delivered('in_review', 'approved', 'in_review'), turn: 'client' })
  await wrapper.vm.goNext({ after: '12-REQ-001' })
  await flushPromises()
  expect(caseIn('roles/-', '13-REQ-003').find('[data-testid="requirement-body"]').exists()).toBe(true)
})

/** REQ-002, open, with another version of what was approved. */
async function renewed() {
  const content = { title: 'Reservar un libro prestado', description: 'Antes.', roles: [], workflows: [], expected_result: 'Tres días.' }
  await render({ outline: delivered('approved', place('in_review', { version: 2, approved: { decision: 'approved', at: '2026-12-20T15:00:00Z', by: 'Nora', content, parts: ['workflows', 'expected_result'] } }), 'approved'), turn: 'client' })
  await toggleOf(caseIn('roles/lector', '12-REQ-002')).trigger('click')
  return wrapper.get('[data-testid="requirement-news"]')
}

// Una versión nueva dice qué cambió y deja leer lo que se aprobó. Una corrección, sólo qué cambió.
it('says what changed in a new version', async () => {
  const news = await renewed()
  expect(news.get('h6').text()).toBe('Versión nueva')
  expect(said(news)).toContain('Qué cambió: los pasos y el resultado esperado')
  expect(news.text()).not.toContain('Tres días.')
})

// Quien baje no debe dudar cuál tiene que probar.
it('reads what was approved apart from what has to be tested', async () => {
  const news = await renewed()
  await news.get('[data-testid="requirement-approved-text"]').trigger('click')
  const before = news.get('[data-testid="requirement-approved-content"]').text()
  expect(before).toContain('Lo que aprobaste el 20 dic')
  expect(before).toContain('No es lo que tienes que probar ahora.')
  expect(before).toContain('Tres días.')
  expect(wrapper.get('[data-testid="requirement-in-force"]').text()).toBe('Esto es lo que tienes que probar ahora')
})

it('closes what was approved from its own end', async () => {
  const news = await renewed()
  const toggle = news.get('[data-testid="requirement-approved-text"]')
  await toggle.trigger('click')
  await news.get('[data-testid="requirement-approved-close"]').trigger('click')
  await flushPromises()
  expect(news.find('[data-testid="requirement-approved-content"]').exists()).toBe(false)
  expect(document.activeElement).toBe(toggle.element)
})

it('says what the team corrected', async () => {
  await render({ outline: delivered('approved', place('in_review', { changed: { at: '2026-12-26T15:00:00Z', parts: ['description'] } }), 'approved'), turn: 'client' })
  await toggleOf(caseIn('roles/lector', '12-REQ-002')).trigger('click')
  expect(said(wrapper.get('[data-testid="requirement-news"]'))).toBe('El equipo lo cambióQué cambió: la descripciónCuándo: Sáb, 26 dic 2026')
})
