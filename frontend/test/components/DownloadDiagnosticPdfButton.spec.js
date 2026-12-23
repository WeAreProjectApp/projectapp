import { mount } from '@vue/test-utils'
import DownloadDiagnosticPdfButton from '../../components/WebAppDiagnostic/public/DownloadDiagnosticPdfButton.vue'

async function flushMicrotasks() {
  await Promise.resolve()
  await Promise.resolve()
  await Promise.resolve()
}

function mountButton(diagnostic = { uuid: 'test-uuid-123', title: 'Mi Diagnóstico', client_name: 'Acme Corp' }) {
  return mount(DownloadDiagnosticPdfButton, { props: { diagnostic } })
}

function mockSuccessfulFetch() {
  const mockBlob = new Blob(['pdf'], { type: 'application/pdf' })
  global.fetch = jest.fn().mockResolvedValue({
    ok: true,
    blob: jest.fn().mockResolvedValue(mockBlob),
  })
  return mockBlob
}

describe('DownloadDiagnosticPdfButton', () => {
  let capturedLink

  beforeEach(() => {
    capturedLink = null

    const origAppend = document.body.appendChild.bind(document.body)
    jest.spyOn(document.body, 'appendChild').mockImplementation((el) => {
      capturedLink = el
      return origAppend(el)
    })
    jest.spyOn(document.body, 'removeChild').mockImplementation((el) => el)
    jest.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})

    global.URL.createObjectURL = jest.fn(() => 'blob:mock-url')
    global.URL.revokeObjectURL = jest.fn()

    jest.useFakeTimers()
    jest.setSystemTime(new Date('2026-04-25T12:00:00'))
  })

  afterEach(() => {
    jest.restoreAllMocks()
    jest.useRealTimers()
  })

  it('renders button with data-testid="download-diagnostic-pdf-btn"', () => {
    global.fetch = jest.fn()
    const wrapper = mountButton()
    expect(wrapper.find('[data-testid="download-diagnostic-pdf-btn"]').exists()).toBe(true)
  })

  it('button title is "Descargar PDF" when not generating', () => {
    global.fetch = jest.fn()
    const wrapper = mountButton()
    expect(wrapper.find('[data-testid="download-diagnostic-pdf-btn"]').attributes('title')).toBe('Descargar PDF')
  })

  it('button is not disabled when not generating', () => {
    global.fetch = jest.fn()
    const wrapper = mountButton()
    expect(wrapper.find('[data-testid="download-diagnostic-pdf-btn"]').attributes('disabled')).toBeUndefined()
  })

  it('button is disabled while fetch is in progress', async () => {
    global.fetch = jest.fn(() => new Promise(() => {}))
    const wrapper = mountButton()
    await wrapper.find('[data-testid="download-diagnostic-pdf-btn"]').trigger('click')
    expect(wrapper.find('[data-testid="download-diagnostic-pdf-btn"]').element.disabled).toBe(true)
  })

  it('downloadPdf fetches from the correct URL using the diagnostic UUID', async () => {
    mockSuccessfulFetch()
    const wrapper = mountButton()
    await wrapper.find('[data-testid="download-diagnostic-pdf-btn"]').trigger('click')
    expect(global.fetch).toHaveBeenCalledWith('/api/diagnostics/public/test-uuid-123/pdf/')
  })

  it('downloadPdf creates an object URL from the response blob', async () => {
    const mockBlob = mockSuccessfulFetch()
    const wrapper = mountButton()
    await wrapper.find('[data-testid="download-diagnostic-pdf-btn"]').trigger('click')
    await flushMicrotasks()
    expect(global.URL.createObjectURL).toHaveBeenCalledWith(mockBlob)
  })

  it('downloadPdf revokes the object URL after triggering the download', async () => {
    mockSuccessfulFetch()
    const wrapper = mountButton()
    await wrapper.find('[data-testid="download-diagnostic-pdf-btn"]').trigger('click')
    await flushMicrotasks()
    expect(global.URL.revokeObjectURL).toHaveBeenCalledWith('blob:mock-url')
  })

  it('downloadPdf sets filename from title and the current date', async () => {
    mockSuccessfulFetch()
    const wrapper = mountButton()
    await wrapper.find('[data-testid="download-diagnostic-pdf-btn"]').trigger('click')
    await flushMicrotasks()
    expect(capturedLink.download).toBe('Diagnostico_Mi_Diagnóstico_25-04-26.pdf')
  })

  it('downloadPdf re-enables button after successful download', async () => {
    mockSuccessfulFetch()
    const wrapper = mountButton()
    await wrapper.find('[data-testid="download-diagnostic-pdf-btn"]').trigger('click')
    await flushMicrotasks()
    expect(wrapper.find('[data-testid="download-diagnostic-pdf-btn"]').attributes('disabled')).toBeUndefined()
  })

  it('downloadPdf catches fetch errors and re-enables the button', async () => {
    global.fetch = jest.fn().mockRejectedValue(new Error('Network error'))
    jest.spyOn(console, 'error').mockImplementation(() => {})
    const wrapper = mountButton()
    await wrapper.find('[data-testid="download-diagnostic-pdf-btn"]').trigger('click')
    await flushMicrotasks()
    expect(wrapper.find('[data-testid="download-diagnostic-pdf-btn"]').attributes('disabled')).toBeUndefined()
  })

  // Bug caught: the button spins and comes back with no file and no word about it.
  it.each([
    ['es', 'No se pudo descargar el PDF. Inténtalo nuevamente.'],
    ['en', 'The PDF could not be downloaded. Please try again.'],
  ])('tells the client in %s that the PDF failed, until the next try works', async (language, notice) => {
    jest.spyOn(console, 'error').mockImplementation(() => {})
    global.fetch = jest.fn().mockResolvedValue({ ok: false, status: 500 })
    const wrapper = mountButton({ uuid: 'test-uuid-123', title: 'Mi Diagnóstico', language })
    const button = wrapper.get('[data-testid="download-diagnostic-pdf-btn"]')

    await button.trigger('click')
    await flushMicrotasks()
    expect(wrapper.get('[role="status"]').text()).toBe(notice)

    mockSuccessfulFetch()
    await button.trigger('click')
    await flushMicrotasks()
    expect(wrapper.find('[role="status"]').exists()).toBe(false)
  })

  // Bug caught: the page of a proxy is saved with the name of a PDF, and it does not open.
  it('an answer that is not a PDF shows the notice and saves no file', async () => {
    jest.spyOn(console, 'error').mockImplementation(() => {})
    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      blob: jest.fn().mockResolvedValue(new Blob(['<html></html>'], { type: 'text/html' })),
    })
    const wrapper = mountButton()
    const button = wrapper.get('[data-testid="download-diagnostic-pdf-btn"]')

    await button.trigger('click')
    await flushMicrotasks()

    const notice = wrapper.get('[role="status"]')
    expect(notice.text()).toBe('No se pudo descargar el PDF. Inténtalo nuevamente.')
    expect(button.attributes('aria-describedby')).toBe(notice.attributes('id'))
    expect(capturedLink).toBeNull()
  })

  it('downloadPdf does nothing when the diagnostic has no UUID', async () => {
    global.fetch = jest.fn()
    const button = mountButton({ uuid: null }).get('[data-testid="download-diagnostic-pdf-btn"]')
    await button.trigger('click')
    expect(button.attributes('aria-label')).toBe('Descargar PDF')
    expect(capturedLink).toBeNull()
    expect(global.fetch).not.toHaveBeenCalled()
  })
})
