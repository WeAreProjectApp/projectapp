import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import PhaseSelectorModal from '~/components/platform/projects/PhaseSelectorModal.vue'

const mockGet = jest.fn()
const mockPost = jest.fn()
jest.mock('~/composables/usePlatformApi', () => ({ usePlatformApi: () => ({ get: mockGet, post: mockPost }) }))
jest.mock('~/composables/useFocusTrap', () => ({ useFocusTrap: () => {} }))

let dialog
const route = 'projects/90/phases/'
const ok = { data: { id: 4 } }
const preflight = (id, v = 1) => ({
  source_etag: 'origin-' + id, target_etag: 'dest-' + v,
  preview_hash: 'preview-' + id + '-' + v, strategy: 'keep_target',
})
function conflict(id, v) {
  return { response: { status: 409, data: {
    detail: 'Revisa y confirma la fusión del catálogo.',
    category_merge: { ...preflight(id, v), proposal_id: id, project_id: 90, requires_confirmation: true,
      incoming: [{ key: 'roles' }], existing: [{ key: 'roles' }],
      collisions: [{ key: 'roles', incoming: 'Participantes', existing: 'Roles', subcategories: ['docente'] }] },
  } } }
}
const confirm = () => dialog.findAll('button').find(b => b.text() === 'Agregar fases')
const choose = i => dialog.findAll('section input')[i].setValue(true)
const authorize = () => dialog.get('aside input').setValue(true)
async function submit() {
  await confirm().trigger('click')
  await flushPromises()
}
beforeEach(async () => {
  mockGet.mockReset().mockResolvedValue({ data: [
    { id: 120, title: 'Inicio', total_amount: 50 }, { id: 122, title: 'Cursos', total_amount: 40 },
  ] })
  mockPost.mockReset()
  setActivePinia(createPinia())
  dialog = mount(PhaseSelectorModal, {
    props: {
      mode: 'add', visible: false, projectId: 90, clientId: 27,
      clients: [{ user_id: 27, first_name: 'Ana', email: 'ana@example.test' }],
    },
    global: { stubs: { teleport: true, BaseButton: { template: '<button><slot /></button>' } } },
  })
  await dialog.setProps({ visible: true })
  await flushPromises()
  expect(mockGet).toHaveBeenCalledWith('clients/27/eligible-proposals/')
})
afterEach(() => dialog.unmount())

// En el flujo de proyecto existente, una colisión requiere aprobación y las dos precondiciones.
it('confirms only the displayed pair of catalogs and the previewed strategy', async () => {
  mockPost.mockRejectedValueOnce(conflict(122)).mockResolvedValueOnce(ok)
  await choose(1)
  await submit()
  expect(mockPost).toHaveBeenCalledWith(route, { proposal_id: 122 })
  expect(dialog.get('aside li').text().replace(/\s+/g, ' ')).toBe('Participantes → Roles (roles) · docente')
  expect(confirm().element.disabled).toBe(true)
  await submit()
  expect(mockPost).toHaveBeenCalledTimes(1)
  await authorize()
  await submit()
  expect(mockPost).toHaveBeenNthCalledWith(2, route, { proposal_id: 122, category_merge: { ...preflight(122), confirm: true } })
  expect(dialog.emitted('phases-added')).toHaveLength(1)
  expect(dialog.emitted('close')).toHaveLength(1)
})

// Una fase ya añadida no se envía otra vez al aprobar la segunda.
it('continues from the pending phase without repeating the first one', async () => {
  mockPost.mockResolvedValueOnce(ok).mockRejectedValueOnce(conflict(122)).mockResolvedValueOnce(ok)
  await choose(0)
  await choose(1)
  await submit()
  expect(mockPost).toHaveBeenCalledTimes(2)
  expect(dialog.emitted('phases-added')).toBeUndefined()
  await authorize()
  await submit()
  expect(mockPost.mock.calls.map(c => c[1].proposal_id)).toEqual([120, 122, 122])
  expect(mockPost.mock.calls[2][1].category_merge).toEqual({ ...preflight(122), confirm: true })
  expect(dialog.emitted('close')).toHaveLength(1)
})

// Cada propuesta con coincidencias exige una aceptación distinta.
it('does not reuse approval after moving to a second conflicting proposal', async () => {
  mockPost.mockRejectedValueOnce(conflict(120)).mockResolvedValueOnce(ok)
    .mockRejectedValueOnce(conflict(122, 2)).mockResolvedValueOnce(ok)
  await choose(0)
  await choose(1)
  await submit()
  await authorize()
  await submit()
  expect(mockPost).toHaveBeenNthCalledWith(3, route, { proposal_id: 122 })
  expect(confirm().element.disabled).toBe(true)
  expect(dialog.get('aside input').element.checked).toBe(false)
  await authorize()
  await submit()
  expect(mockPost).toHaveBeenNthCalledWith(4, route, { proposal_id: 122, category_merge: { ...preflight(122, 2), confirm: true } })
})

// La huella caducada exige una nueva previa y cerrar descarta la aprobación.
it('drops stale confirmation and resets the selection when reopened', async () => {
  mockPost.mockRejectedValueOnce(conflict(122))
    .mockRejectedValueOnce({ response: { status: 409, data: { detail: 'Actualiza la vista previa de categorías.' } } })
    .mockRejectedValueOnce(conflict(122, 2))
  await choose(1)
  await submit()
  await authorize()
  await submit()
  expect(dialog.text()).toContain('Actualiza la vista previa')
  expect(dialog.find('aside').exists()).toBe(false)
  await submit()
  expect(mockPost).toHaveBeenNthCalledWith(3, route, { proposal_id: 122 })
  expect(confirm().element.disabled).toBe(true)
  await authorize()
  await dialog.get('[aria-label="Cerrar"]').trigger('click')
  await dialog.setProps({ visible: false })
  await dialog.setProps({ visible: true })
  await flushPromises()
  expect(dialog.find('aside').exists()).toBe(false)
  expect(confirm().element.disabled).toBe(true)
  expect(dialog.emitted('phases-added')).toBeUndefined()
})

async function prepareCreation() {
  await dialog.setProps({ visible: false })
  await dialog.setProps({ visible: true, mode: 'create', projectId: null })
  const next = async () => {
    await dialog.get('[data-testid="next-step"]').trigger('click')
    await flushPromises()
  }
  await next()
  await choose(1)
  await next()
}
const create = () => dialog.findAll('button').find(b => b.text() === 'Crear proyecto')

// Si falla la creación no se puede enlazar una fase a otro proyecto.
it('keeps the form open and reports a failed project creation before any phase request', async () => {
  await prepareCreation()
  mockPost.mockRejectedValueOnce({ response: { data: { detail: 'Revisa el cliente' } } })
  await create().trigger('click')
  await flushPromises()
  expect(dialog.get('[role="alert"]').text()).toBe('Revisa el cliente')
  expect(mockPost).toHaveBeenCalledTimes(1)
  expect(dialog.emitted('close')).toBeUndefined()
})

// La respuesta de creación contiene el proyecto en data. Una previa no debe duplicar ese proyecto.
it('resumes the ordered phase after confirming the merge for a new project', async () => {
  await prepareCreation()
  mockPost.mockResolvedValueOnce({ data: { id: 90 } }).mockRejectedValueOnce(conflict(122)).mockResolvedValueOnce(ok)
  await create().trigger('click')
  await flushPromises()
  expect(mockPost).toHaveBeenNthCalledWith(1, 'projects/', { client_id: 27, name: 'Cursos' })
  expect(mockPost).toHaveBeenNthCalledWith(2, route, { proposal_id: 122, order: 1 })
  expect(create().element.disabled).toBe(true)
  await authorize()
  await create().trigger('click')
  await flushPromises()
  expect(mockPost).toHaveBeenNthCalledWith(3, route, {
    proposal_id: 122, order: 1, category_merge: { ...preflight(122), confirm: true },
  })
  expect(dialog.emitted('created')).toEqual([[{ id: 90 }]])
})
