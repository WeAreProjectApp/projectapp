import { mount } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'
import ProjectsTable from '../../components/platform/projects/ProjectsTable.vue'

// Fuerza el breakpoint móvil (useIsMobile usa window.matchMedia).
function mockViewport({ mobile }) {
  window.matchMedia = jest.fn().mockReturnValue({
    matches: mobile,
    addEventListener: jest.fn(),
    removeEventListener: jest.fn(),
  })
}

describe('ProjectsTable', () => {
  beforeEach(() => { setActivePinia(createPinia()) })
  afterEach(() => { delete window.matchMedia })

  const rows = [
    {
      id: 1, name: 'Project A', status: 'active', progress: 40,
      status_label: 'Activo',
      current_state: { id: 2, name: 'Activo', color: 'emerald' },
      client_name: 'Ada Lovelace', client_email: 'ada@e.co', client_id: 9,
      bugs_open_count: 3, changes_pending_count: 1,
      next_deliverable: null,
      last_activity_at: '2026-05-15T10:00:00Z',
    },
  ]

  it('renders one row per project with the expected columns', () => {
    const w = mount(ProjectsTable, { props: { projects: rows, role: 'admin' } })
    expect(w.text()).toContain('Project A')
    expect(w.text()).toContain('Ada Lovelace')
    expect(w.text()).toContain('40')
    expect(w.text()).toContain('3') // bugs_open_count
    expect(w.text()).toContain('Activo')
  })

  it('shows the value of a project in the currency of its proposal', () => {
    const project = { ...rows[0], phases_totals: [{ currency: 'USD', amount: 4000 }] }

    const w = mount(ProjectsTable, { props: { projects: [project], role: 'client' } })

    expect(w.get('[data-testid="project-value-1"]').text().replace(/\s/g, ' ')).toBe('US$ 4.000')
  })

  // Would catch a phase in dollars added to another one in pesos.
  it.each([['table', false], ['card', true]])('lists pesos and dollars apart in the %s', async (_name, mobile) => {
    mockViewport({ mobile })
    const project = {
      ...rows[0],
      phases_totals: [{ currency: 'COP', amount: 15000000 }, { currency: 'USD', amount: 4000.5 }],
    }

    const w = mount(ProjectsTable, { props: { projects: [project], role: 'admin' } })
    await w.vm.$nextTick()

    const amounts = w.get('[data-testid="project-value-1"]').findAll('span.block')
    expect(amounts.map((amount) => amount.text().replace(/\s/g, ' '))).toEqual(['$ 15.000.000', 'US$ 4.000,50'])
  })

  it('emits navigate event on row click with the project id', async () => {
    const w = mount(ProjectsTable, { props: { projects: rows, role: 'admin' } })
    await w.find('[data-testid="project-row-1"]').trigger('click')
    expect(w.emitted('navigate')[0]).toEqual([1])
  })

  it('hides admin-only columns when role is client', () => {
    const w = mount(ProjectsTable, { props: { projects: rows, role: 'client' } })
    expect(w.text()).toContain('Project A')
    expect(w.text()).not.toContain('Ada Lovelace')
  })

  it('renders a mobile card per project that emits navigate on click', async () => {
    mockViewport({ mobile: true })
    const w = mount(ProjectsTable, { props: { projects: rows, role: 'admin' } })
    await w.vm.$nextTick()
    const card = w.find('[data-testid="project-card-1"]')
    expect(card.exists()).toBe(true)
    await card.trigger('click')
    expect(w.emitted('navigate')[0]).toEqual([1])
  })
})
