import { createPanelOutlineApi, createPlatformOutlineApi } from '~/services/requirementOutlineApi'

const transport = { get: jest.fn(), post: jest.fn() }
beforeEach(() => {
  jest.resetAllMocks()
  transport.get.mockResolvedValue({ data: 'reading' })
  transport.post.mockResolvedValue({ data: { password: 'secreta' } })
})

it('reads the project of the client through Platform', async () => {
  expect(await createPlatformOutlineApi(transport, 5).read()).toBe('reading')
  expect(transport.get).toHaveBeenCalledWith('projects/5/delivery/discovery/')
})

it('asks Platform for a single password', async () => {
  expect(await createPlatformOutlineApi(transport, 5).reveal('d1')).toBe('secreta')
  expect(transport.post).toHaveBeenCalledWith('projects/5/delivery/discovery/password/', { id: 'd1' })
})

it.each([
  ['read', [], 'get', ['proposals/12/requirements-discovery/outline/']],
  ['readAsClient', [], 'get', ['proposals/12/requirements-discovery/outline/?view=client']],
  ['write', [{ changes: [] }], 'post', ['proposals/12/requirements-discovery/test-data/', { changes: [] }]],
  ['reveal', ['d1'], 'post', ['proposals/12/requirements-discovery/test-data/password/', { id: 'd1' }]],
  ['share', [true], 'post', ['proposals/12/requirements-discovery/visibility/', { shared: true }]],
])('sends %s through the Panel', async (action, args, method, expected) => {
  await createPanelOutlineApi(transport, 12)[action](...args)
  expect(transport[method]).toHaveBeenCalledWith(...expected)
})
