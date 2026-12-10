import { flushPromises, mount } from '@vue/test-utils';
import { reactive } from 'vue';
import PdfDownloadButton from '../../components/BusinessProposal/PdfDownloadButton.vue';
import ProposalClosing from '../../components/BusinessProposal/ProposalClosing.vue';

jest.mock('../../composables/useSectionAnimations', () => ({ useSectionAnimations: jest.fn() }));
jest.mock('canvas-confetti', () => jest.fn());

const expiredMessage = 'Esta propuesta está vencida. Solicita una versión actualizada para descargar el PDF.';
let proposal;
let wrapper;

beforeEach(() => {
  proposal = reactive({ uuid: 'proposal-uuid', title: 'Sample', language: 'es', status: 'sent', created_at: '2026-01-01T12:00:00Z' });
  global.useProposalStore = jest.fn(() => ({ currentProposal: proposal }));
  global.fetch = jest.fn().mockResolvedValue({ ok: true, status: 200, blob: async () => new Blob(['%PDF'], { type: 'application/pdf' }) });
  global.URL.createObjectURL = jest.fn(() => 'blob:download');
  global.URL.revokeObjectURL = jest.fn();
  jest.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
});

afterEach(() => {
  wrapper?.unmount();
  jest.restoreAllMocks();
});

it.each(['detailed', 'technical'])('explains expired %s downloads without requesting a file', async (viewMode) => {
  proposal.status = 'expired';
  wrapper = mount(PdfDownloadButton, { props: { viewMode } });

  await wrapper.get('button').trigger('click');

  expect(wrapper.get('button').element.disabled).toBe(true);
  expect(wrapper.get('[role="status"]').text()).toBe(expiredMessage);
  expect(global.fetch).not.toHaveBeenCalled();
});

it('explains a date-based expiry in English', () => {
  proposal.language = 'en';
  proposal.expires_at = '2000-01-01T00:00:00Z';
  wrapper = mount(PdfDownloadButton);

  expect(wrapper.get('button').element.disabled).toBe(true);
  expect(wrapper.get('[role="status"]').text()).toBe('This proposal has expired. Request an updated version to download the PDF.');
});

it('blocks another attempt after a late expiry response', async () => {
  global.fetch.mockResolvedValue({ ok: false, status: 410 });
  wrapper = mount(PdfDownloadButton);

  await wrapper.get('button').trigger('click');
  await flushPromises();
  await wrapper.get('button').trigger('click');

  expect(wrapper.get('[role="status"]').text()).toBe(expiredMessage);
  expect(global.fetch).toHaveBeenCalledTimes(1);
  expect(global.URL.createObjectURL).not.toHaveBeenCalled();
});

it.each([500, 429])('allows a successful retry after HTTP %s', async (status) => {
  global.fetch.mockResolvedValueOnce({ ok: false, status });
  wrapper = mount(PdfDownloadButton);
  await wrapper.get('button').trigger('click');
  await flushPromises();
  expect(wrapper.get('[role="status"]').text()).toBe('No se pudo descargar el PDF. Inténtalo nuevamente.');

  await wrapper.get('button').trigger('click');
  await flushPromises();

  expect(wrapper.find('[role="status"]').exists()).toBe(false);
  expect(HTMLAnchorElement.prototype.click).toHaveBeenCalledTimes(1);
});

it.each([
  ['text/html', 'Unexpected page'],
  ['application/pdf', ''],
])('keeps a %s response without a PDF from creating a download', async (type, body) => {
  global.fetch.mockResolvedValueOnce({
    ok: true,
    status: 200,
    blob: async () => new Blob(body ? [body] : [], { type }),
  });
  wrapper = mount(PdfDownloadButton);

  await wrapper.get('button').trigger('click');
  await flushPromises();

  expect(wrapper.get('[role="status"]').text()).toContain('Inténtalo nuevamente');
  expect(global.URL.createObjectURL).not.toHaveBeenCalled();
  expect(wrapper.get('button').element.disabled).toBe(false);
});

function incompletePdfResponse() {
  return {
    ok: true,
    status: 200,
    blob: async () => { throw new TypeError('Response body interrupted'); },
  };
}

it('retries an interrupted HTTP 200 PDF once and downloads only the complete response', async () => {
  global.fetch.mockResolvedValueOnce(incompletePdfResponse());
  wrapper = mount(PdfDownloadButton);

  await wrapper.get('button').trigger('click');
  await flushPromises();

  expect(global.fetch).toHaveBeenCalledTimes(2);
  expect(global.fetch).toHaveBeenNthCalledWith(2, '/api/proposals/proposal-uuid/pdf/', { cache: 'reload' });
  expect(global.URL.createObjectURL).toHaveBeenCalledTimes(1);
  expect(HTMLAnchorElement.prototype.click).toHaveBeenCalledTimes(1);
  expect(wrapper.find('[role="status"]').exists()).toBe(false);
});

it('offers another manual attempt after two interrupted bodies without saving a file', async () => {
  global.fetch.mockResolvedValue(incompletePdfResponse());
  wrapper = mount(PdfDownloadButton);

  await wrapper.get('button').trigger('click');
  await flushPromises();

  expect(global.fetch).toHaveBeenCalledTimes(2);
  expect(global.URL.createObjectURL).not.toHaveBeenCalled();
  expect(wrapper.get('[role="status"]').text()).toContain('Inténtalo nuevamente');
  expect(wrapper.get('button').element.disabled).toBe(false);
});

it('reports a network failure visibly', async () => {
  global.fetch.mockRejectedValueOnce(new TypeError('offline'));
  wrapper = mount(PdfDownloadButton);

  await wrapper.get('button').trigger('click');
  await flushPromises();

  expect(wrapper.get('[role="status"]').text()).toContain('Inténtalo nuevamente');
  expect(wrapper.get('button').element.disabled).toBe(false);
});

it('requests the technical document using the saved proposal scope', async () => {
  proposal.selected_modules = ['module-a'];
  wrapper = mount(PdfDownloadButton, { props: { viewMode: 'technical' } });

  await wrapper.get('button').trigger('click');
  await flushPromises();

  expect(global.fetch).toHaveBeenCalledWith('/api/proposals/proposal-uuid/pdf/?doc=technical');
  expect(HTMLAnchorElement.prototype.click).toHaveBeenCalledTimes(1);
});

it('keeps the legal draft available on expired proposals', async () => {
  proposal.status = 'expired';
  wrapper = mount(PdfDownloadButton, { props: { viewMode: 'legal' } });

  await wrapper.get('button').trigger('click');
  await flushPromises();

  expect(global.fetch).toHaveBeenCalledWith('/api/proposals/proposal-uuid/contract/draft-pdf/');
  expect(HTMLAnchorElement.prototype.click).toHaveBeenCalledTimes(1);
});

it('removes the closing download link destination when expired', () => {
  proposal.status = 'accepted';
  proposal.expired_meta = { expired_at: '2000-01-01T00:00:00Z' };
  wrapper = mount(ProposalClosing, { props: { proposal } });

  const link = wrapper.get('a[download]');
  expect(link.attributes('href')).toBeUndefined();
  expect(link.attributes('aria-disabled')).toBe('true');
  expect(wrapper.get('[role="status"]').text()).toBe(expiredMessage);
});

it('shows late expiry from the closing download', async () => {
  proposal.status = 'accepted';
  global.fetch.mockResolvedValueOnce({ ok: false, status: 410 });
  wrapper = mount(ProposalClosing, { props: { proposal } });

  await wrapper.get('a[download]').trigger('click');
  await flushPromises();

  expect(wrapper.get('[role="status"]').text()).toBe(expiredMessage);
  expect(wrapper.get('a[download]').attributes('href')).toBeUndefined();
});

it('downloads the closing PDF from the persisted proposal', async () => {
  // Fails if the closing action sends a client-side scope override to the retired API.
  proposal.status = 'accepted';
  proposal.selected_modules = ['module-a'];
  wrapper = mount(ProposalClosing, { props: { proposal, viewMode: 'technical' } });

  await wrapper.get('a[download]').trigger('click');
  await flushPromises();

  expect(global.fetch).toHaveBeenCalledWith('/api/proposals/proposal-uuid/pdf/?doc=technical');
  expect(HTMLAnchorElement.prototype.click).toHaveBeenCalledTimes(1);
});
