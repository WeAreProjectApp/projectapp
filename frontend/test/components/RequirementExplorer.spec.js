import { flushPromises, mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import RequirementExplorer from '~/components/requirements/RequirementExplorer.vue'
import RequirementCatalog from '~/components/requirements/RequirementCatalog.vue'
import RequirementPicker from '~/components/requirements/RequirementPicker.vue'
import { highlighted, readRequirementFilters, requirementUrl } from '~/utils/requirementFilters'
import { datum, outlineI18n } from '../helpers/requirementOutline'

const mockReplace = jest.fn()
const mockRoute = { query: {} }
jest.mock('vue-router', () => ({ useRoute: () => mockRoute, useRouter: () => ({ replace: mockReplace }) }))

const teacher = { category: 'roles', subcategory: 'docente' }
const option = { key: 'docente', name: 'Docente', count: 1, id: 2, aliases: ['Profesor'] }
const axis = { key: 'roles', name: 'Roles', id: 1, count: 1, selection: 'multiple', subcategories: [option] }
const row = { key: 'REQ-009', id: 9, title: 'Revisar curso', description: 'Curso de verano',
  expected_result: 'Acceso confirmado', review_status: 'in_review', categories: [teacher] }
const catalog = { categories: [axis], categories_etag: 'v1' }
const group = { key: 'docente', name: 'Docente', count: 1, progress: { in_review: 1 },
  phases: [{ id: 1, name: 'Fase 1', count: 1, requirements: [9] }] }
const result = { facets: { categories: [axis], status: { in_review: 1 } }, requirements: [row], count: 1,
  tree: [{ ...axis, children: [group] }], page_size: 50 }
const stubs = { BaseButton: { template: '<button><slot /></button>' } }
let wrapper
let request

async function render(props = {}, handler) {
  mockRoute.query = { ver: 'roles' }
  request = jest.fn(handler || (async op => ({ query: result, catalog, suggest: { assignments: [] } })[op] || catalog))
  wrapper = mount(RequirementExplorer, { props: { request, scope: 'test', ...props }, global: { stubs } })
  await flushPromises()
}
function button(label) { return wrapper.findAll('button').find(b => b.text() === label) }

const previousUuid = Object.getOwnPropertyDescriptor(global.crypto, 'randomUUID')
beforeEach(() => {
  jest.clearAllMocks()
  Object.defineProperty(global.crypto, 'randomUUID', { configurable: true, value: () => 'request' })
})
afterEach(() => {
  wrapper?.unmount()
  if (previousUuid) Object.defineProperty(global.crypto, 'randomUUID', previousUuid)
  else delete global.crypto.randomUUID
  jest.useRealTimers()
  sessionStorage.clear()
})

// El enlace compartido conserva pestañas de propuesta ajenas a los filtros.
it('restores the same selection from a shared URL', () => {
  const query = { tab: 'requirements-discovery', ver: 'roles', sub: 'docente,modulos.venta', estado: 'pendiente', fase: '3', etapa: '7', pagina: '2', buscar: 'Curso', sin: '1' }
  const filters = readRequirementFilters(query)
  expect(filters.status).toEqual(['pending'])
  expect(filters.subcategories).toEqual([teacher, { category: 'modulos', subcategory: 'venta' }])
  expect(requirementUrl(query, filters)).toEqual(query)
})

// La búsqueda debe resaltar con tildes sin convertir el texto en HTML.
it('marks all normalized matches in plain text', () => {
  expect(highlighted('Árbol <b>árbol</b>', 'arbol')).toEqual(['', 'Árbol', ' <b>', 'árbol', '</b>'])
})

// La misma tarjeta debe abrir la acción existente de revisión.
it('opens the published item for review', async () => {
  await render()
  await button('Validar requerimiento').trigger('click')
  expect(wrapper.emitted('review')[0][0]).toEqual(row)
  expect(wrapper.text()).toContain('Acceso confirmado')
  expect(wrapper.text()).not.toContain('Administrar catálogo')
})

// La búsqueda rápida no debe generar consultas por cada tecla.
it('debounces server search for a quarter second', async () => {
  await render()
  jest.useFakeTimers()
  const input = wrapper.get('input[placeholder="Clave, título, descripción o guía"]')
  await input.setValue('cur')
  await input.setValue('curso')
  jest.advanceTimersByTime(249)
  expect(request).toHaveBeenCalledTimes(1)
  jest.advanceTimersByTime(1)
  await nextTick()
  expect(request).toHaveBeenLastCalledWith('query', expect.objectContaining({ text: 'curso' }))
  expect(mockReplace).toHaveBeenCalledWith(expect.objectContaining({ query: { ver: 'roles', buscar: 'curso' } }))
})

// Una asignación no debe invocar la edición del cuerpo.
it('assigns categories independently of the discovery text', async () => {
  await render({ admin: true, discovery: true })
  await wrapper.get('[aria-label="Clasificar REQ-009"]').setValue(true)
  const picker = label => wrapper.findAllComponents(RequirementPicker).find(p => p.props('label') === label)
  picker('Asignar categoría').vm.$emit('update:modelValue', ['roles'])
  await nextTick()
  picker('Asignar subcategoría').vm.$emit('update:modelValue', ['docente'])
  await nextTick()
  await button('Asignar').trigger('click')
  expect(request).toHaveBeenCalledWith('assign', expect.objectContaining({
    if_match: 'v1', assignments: [{ req_id: 9, mode: 'add', categories: [teacher] }],
  }))
})

// Al clasificar un levantamiento se ven también los datos de prueba del caso.
it('shows the test data of a discovery requirement', async () => {
  global.useI18n = () => outlineI18n()
  const withData = { ...result, requirements: [{ ...row, test_data: [datum('d1', 'Cuenta', '`ana@example.test`')] }] }
  await render({ admin: true, discovery: true }, async op => ({ query: withData, catalog, suggest: { assignments: [] } })[op])
  expect(wrapper.get('[data-testid="requirement-test-data"]').text()).toContain('ana@example.test')
  delete global.useI18n
})

// El historial dice qué cambió en los datos, sin valores.
it('explains a change of test data in the history', () => {
  const history = [{ id: 1, created_at: '2026-12-25', action: 'test_data', detail: { category: 'roles', subcategory: 'docente', added: 2, updated: 1, removed: 0 } }]
  wrapper = mount(RequirementCatalog, { props: { catalog: { ...catalog, history } }, global: { stubs } })
  expect(wrapper.text()).toContain('Datos de prueba de roles › docente: 2 agregados, 1 cambiados, 0 quitados')
})

// El historial dice quién vio una contraseña, nunca cuál es.
it('tells who saw a password in the history', () => {
  const history = [{ id: 2, created_at: '2026-12-26', action: 'password', detail: { general: true, person: 'nora' } }]
  wrapper = mount(RequirementCatalog, { props: { catalog: { ...catalog, history } }, global: { stubs } })
  expect(wrapper.text()).toContain('nora vio una contraseña de los datos de prueba generales')
})

// La plantilla es para quien todavía no tiene categorías. Lo que dejó un cliente anterior no cuenta.
it.each([
  ['there is none', [], true], ['the only one is of a previous client', [{ ...axis, key: 'cliente-anterior-1' }], true],
  ['there is one', [axis], false],
])('offers the template of categories when %s', (_name, categories, offered) => {
  wrapper = mount(RequirementCatalog, { props: { catalog: { ...catalog, categories } }, global: { stubs } })
  expect(Boolean(button('Usar plantilla global'))).toBe(offered)
})

// Antes de fusionar se dice cuántos datos se mueven y cuáles quedarán dos veces.
it('explains what a merge does with test data', () => {
  const preview = { from: option, into: { name: 'Estudiante' }, assignments: 1, test_data: { moved: 3, repeated: 1, only_password_differs: ['Cuenta'] } }
  wrapper = mount(RequirementCatalog, { props: { catalog, preview }, global: { stubs } })
  const text = wrapper.get('[data-testid="requirement-data-move"]').text()
  expect(text).toContain('se agregan al destino: 3.')
  expect(text).toContain('con distinta contraseña: Cuenta')
  expect(text).not.toContain('El cliente ya lee')
})

// Si el cliente ya lee el proyecto, la previa de la fusión lo avisa.
it('warns that a merge shows the data to the client', () => {
  const preview = {
    from: option, into: { name: 'Estudiante' }, assignments: 1, client_reads_target: true,
    test_data: { moved: 3, repeated: 0, only_password_differs: [] },
  }
  wrapper = mount(RequirementCatalog, { props: { catalog, preview }, global: { stubs } })
  expect(wrapper.get('[data-testid="requirement-data-move"]').text()).toContain('El cliente ya lee el levantamiento de ese proyecto: verá estos datos al confirmar.')
})

// Fusionar cambia de grupo casos que el cliente ya lee: se dice cuántos, y si no lee ninguno no se dice nada.
it.each([[1, 'El cliente ya ve 1 de esos casos: cambia de grupo para él al confirmar.'], [4, 'El cliente ya ve 4 de esos casos: cambian de grupo para él al confirmar.'], [undefined, null]])('with %s published requirements a merge says so', (count, text) => {
  const preview = { from: option, into: { name: 'Estudiante' }, assignments: 4, published_cases: count }
  wrapper = mount(RequirementCatalog, { props: { catalog, preview }, global: { stubs } })
  expect(wrapper.findAll('aside p').map(line => line.text()).find(line => line.startsWith('El cliente')) ?? null).toBe(text)
})

// El botón accesible identifica la etiqueta y sólo retira esa asignación.
it('removes a single label from the named requirement', async () => {
  await render({ admin: true })
  await wrapper.get('[aria-label="Quitar Roles › Docente de REQ-009"]').trigger('click')
  await flushPromises()
  expect(request).toHaveBeenCalledWith('assign', expect.objectContaining({
    assignments: [{ delivery_requirement_id: 9, mode: 'remove', categories: [teacher] }],
  }))
  expect(wrapper.text()).toContain('Clasificación guardada.')
})

// Al editar un alias se debe usar la clave estable del padre.
it('updates aliases without copying counters into the patch', async () => {
  wrapper = mount(RequirementCatalog, { props: { catalog }, global: { stubs } })
  await wrapper.get('[aria-label="Editar Docente"]').trigger('click')
  await wrapper.findAll('form label').find(l => l.text().startsWith('Alias')).get('input').setValue('Profesor, Tutor')
  await wrapper.get('form').trigger('submit')
  expect(wrapper.emitted('save')[0][0].entries).toEqual([{
    key: 'docente', name: 'Docente', category: 'roles', aliases: ['Profesor', 'Tutor'],
  }])
})

// El buscador de la segunda lista respeta la selección múltiple.
it('preserves earlier selections during option search', async () => {
  wrapper = mount(RequirementPicker, { props: { label: 'Roles', options: [option], modelValue: ['estudiante'], multiple: true } })
  await wrapper.get('input[type="search"]').setValue('dócent')
  await wrapper.get('input[type="checkbox"]').setValue(true)
  expect(wrapper.emitted('update:modelValue')[0][0]).toEqual(['estudiante', 'docente'])
})

const student = { id: 3, name: 'Estudiante', key: 'estudiante' }
const suggestions = ['REQ-009', 'REQ-010'].map(req_id => ({ req_id, mode: 'add', categories: [teacher] }))
const mergeRequest = { action: 'merge', category: 'roles', from: 'docente', into: 'estudiante' }

async function previewMerge() {
  const options = { ...catalog, categories: [{ ...axis, subcategories: [option, student] }] }
  await render({ admin: true, discovery: true }, async (op, payload) => {
    if (op === 'manage' && !payload.confirm) return {
      requires_confirmation: true, preview_hash: 'merge-only',
      preview: { from: option, into: student, assignments: 1 },
    }
    return { query: result, catalog: options, suggest: { assignments: suggestions } }[op] || options
  })
  await button('Fusionar').trigger('click')
  const target = wrapper.findAll('label').find(l => l.text().includes('Fusionar Docente con'))
  await target.get('select').setValue('estudiante')
  await button('Vista previa').trigger('click')
  await flushPromises()
  expect(request).toHaveBeenCalledWith('manage', expect.objectContaining(mergeRequest))
  expect(button('Confirmar')).toBeTruthy()
  request.mockClear()
}

async function acceptFromPreview(label, assignments) {
  await previewMerge()
  await button(label).trigger('click')
  await flushPromises()
  expect(request).toHaveBeenCalledWith('assign', {
    action: 'assign', assignments, accept_suggestions: true, confirm: true, request_id: 'request', if_match: 'v1',
  })
  expect(request).not.toHaveBeenCalledWith('manage', expect.anything())
  expect(button('Confirmar')).toBeUndefined()
}

// Una sugerencia individual sólo autoriza las etiquetas de ese requerimiento.
it('isolates a single suggestion from a pending merge', async () => {
  await acceptFromPreview('Aceptar', suggestions.filter(s => s.req_id === 'REQ-009'))
  expect(wrapper.text()).toContain('Clasificación guardada.')
})

// Aceptar todas no debe reutilizar la huella del catálogo.
it('isolates all suggested tags from a pending merge', async () => {
  await acceptFromPreview('Aceptar todas', suggestions)
  expect(wrapper.emitted('changed')).toHaveLength(1)
})

// Cancelar descarta la previa sin iniciar ninguna escritura.
it('dismisses the catalog preview without changes', async () => {
  await previewMerge()
  await button('Cancelar').trigger('click')
  expect(button('Confirmar')).toBeUndefined()
  expect(request.mock.calls).toEqual([])
  expect(wrapper.emitted('changed')).toBeUndefined()
})

// La huella sólo viaja cuando se confirma la operación del catálogo.
it('confirms only the catalog action shown in the preview', async () => {
  await previewMerge()
  await button('Confirmar').trigger('click')
  await flushPromises()
  expect(request).toHaveBeenCalledWith('manage', {
    ...mergeRequest, confirm: true, preview_hash: 'merge-only', request_id: 'request', if_match: 'v1',
  })
  expect(request).not.toHaveBeenCalledWith('assign', expect.anything())
  expect(button('Confirmar')).toBeUndefined()
})

const selectedRoles = [teacher, { category: 'roles', subcategory: 'estudiante' }]
const options = { ...axis, subcategories: [option, student] }
const rolesResult = { ...result, facets: { ...result.facets, categories: [options] } }
const stagesResult = { ...rolesResult, tree: [
  { id: 7, phase: 'Fase 1', name: 'Etapa revisada', count: 1, progress: { in_review: 1 }, requirements: [9] },
] }

async function withActiveRoles() {
  await render({}, async () => rolesResult)
  for (const name of ['Docente', 'Estudiante']) {
    const picker = wrapper.findAllComponents(RequirementPicker).find(p => p.props('label') === 'Subcategorías')
    await picker.findAll('label').find(l => l.text().includes(name)).get('input').setValue(true)
    await flushPromises()
  }
  return wrapper.findAll('label').find(l => l.text().startsWith('Ver por')).get('select')
}

function holdNextQuery() {
  let send
  request.mockImplementationOnce(() => new Promise(resolve => { send = resolve }))
  return async data => { send(data); await flushPromises() }
}

// No se interpreta un grupo de Roles como etapa mientras sigue pendiente la nueva consulta.
it('preserves active role filters through both view changes', async () => {
  const view = await withActiveRoles()
  const showStages = holdNextQuery()
  await view.setValue('stage')
  expect(request).toHaveBeenLastCalledWith('query', expect.objectContaining({ group_by: 'stage', subcategories: selectedRoles }))
  expect(wrapper.find('article').exists()).toBe(false)
  await showStages(stagesResult)
  expect(wrapper.text()).toContain('Fase 1 · Etapa revisada')
  const showRoles = holdNextQuery()
  await view.setValue('roles')
  expect(wrapper.text()).not.toContain('Etapa revisada')
  await showRoles(rolesResult)
  expect(wrapper.text()).toContain('Roles · 1')
  expect(wrapper.text()).toContain('REQ-009')
  expect(mockReplace).toHaveBeenLastCalledWith(expect.objectContaining({ query: { ver: 'roles', sub: 'docente,estudiante' } }))
})

// Una respuesta retrasada de Etapas no puede reemplazar la última vista de Roles.
it('ignores a stage response arriving after the latest role query', async () => {
  const view = await withActiveRoles()
  const stale = holdNextQuery()
  await view.setValue('stage')
  const latest = holdNextQuery()
  await view.setValue('roles')
  await latest({ ...rolesResult, requirements: [{ ...row, title: 'Curso actualizado' }] })
  await stale(stagesResult)
  expect(wrapper.text()).toContain('Curso actualizado')
  expect(wrapper.text()).not.toContain('Etapa revisada')
  expect(wrapper.get('[aria-label="Quitar Roles › Estudiante"]').exists()).toBe(true)
})
