import { copyPending } from '~/utils/copyPending'

const write = jest.fn()
const writeText = jest.fn()
const text = blob => new Promise((resolve) => {
  const reader = new FileReader()
  reader.onload = () => resolve(reader.result)
  reader.readAsText(blob)
})

beforeEach(() => {
  jest.resetAllMocks()
  Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { write, writeText } })
  global.ClipboardItem = class { constructor(items) { this.items = items } }
})
afterEach(() => { delete global.ClipboardItem })

// Safari pierde el gesto si se espera: recibe la promesa antes de que llegue el texto.
it('hands the clipboard a text that has not arrived yet', async () => {
  let arrive
  const pending = new Promise((resolve) => { arrive = resolve })
  write.mockImplementation(async ([item]) => text(await item.items['text/plain']))
  const copied = copyPending(pending)
  expect(write).toHaveBeenCalledTimes(1)
  arrive('Estante*2026*')
  await copied
  expect(await write.mock.results[0].value).toBe('Estante*2026*')
  expect(writeText).not.toHaveBeenCalled()
})

it('waits for the text when the browser rejects a promise', async () => {
  write.mockRejectedValue(new TypeError('unsupported'))
  await copyPending(Promise.resolve('Estante*2026*'))
  expect(writeText).toHaveBeenCalledWith('Estante*2026*')
})

it('works without ClipboardItem', async () => {
  delete global.ClipboardItem
  await copyPending(Promise.resolve('Estante*2026*'))
  expect(writeText).toHaveBeenCalledWith('Estante*2026*')
})

// Si el servidor no responde, no se copia nada y quien llama lo sabe.
it('reports a text that never arrives', async () => {
  write.mockImplementation(async ([item]) => item.items['text/plain'])
  await expect(copyPending(Promise.reject(new Error('sin red')))).rejects.toThrow('sin red')
  expect(writeText).not.toHaveBeenCalled()
})
