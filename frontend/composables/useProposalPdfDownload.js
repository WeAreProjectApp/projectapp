import { computed, ref, toValue, watch } from 'vue';
import { downloadBlob } from '~/utils/downloadFile';

/** Shared public download behavior for the floating control and closing link. */
export function useProposalPdfDownload({ proposal, url, filename, isLegal = false }) {
  const isGenerating = ref(false);
  const expiredResponse = ref(false);
  const errorMessage = ref('');
  const language = computed(() => toValue(proposal)?.language || 'es');
  const expiredMessage = computed(() => language.value === 'en'
    ? 'This proposal has expired. Request an updated version to download the PDF.'
    : 'Esta propuesta está vencida. Solicita una versión actualizada para descargar el PDF.');
  const isExpired = computed(() => {
    if (toValue(isLegal)) return false;
    const current = toValue(proposal);
    return expiredResponse.value || Boolean(current?.expired_meta)
      || current?.status === 'expired'
      || Boolean(current?.expires_at && Date.parse(current.expires_at) < Date.now());
  });
  const message = computed(() => isExpired.value ? expiredMessage.value : errorMessage.value);

  watch([() => toValue(proposal)?.uuid, () => toValue(url)], () => {
    expiredResponse.value = false;
    errorMessage.value = '';
  });

  async function downloadPdf() {
    if (isGenerating.value || isExpired.value || !toValue(proposal)?.uuid) return;
    isGenerating.value = true;
    errorMessage.value = '';
    try {
      const requestUrl = toValue(url);
      const downloadName = toValue(filename);
      const legal = toValue(isLegal);
      for (let attempt = 0; attempt < 2; attempt += 1) {
        const response = attempt
          ? await fetch(requestUrl, { cache: 'reload' })
          : await fetch(requestUrl);
        if (response.status === 410 && !legal) {
          expiredResponse.value = true;
          return;
        }
        if (!response.ok) throw new Error(`PDF request failed: ${response.status}`);

        let blob;
        try {
          blob = await response.blob();
        } catch (error) {
          // A public download can receive HTTP 200 headers before its body is interrupted.
          if (attempt || legal || !(error instanceof TypeError)) throw error;
          continue;
        }

        const type = blob.type.split(';')[0].trim();
        if (type !== 'application/pdf' || !blob.size) {
          throw new Error('Invalid proposal PDF response');
        }
        downloadBlob(blob, downloadName);
        return;
      }
    } catch {
      errorMessage.value = language.value === 'en'
        ? 'The PDF could not be downloaded. Please try again.'
        : 'No se pudo descargar el PDF. Inténtalo nuevamente.';
    } finally {
      isGenerating.value = false;
    }
  }

  return { isGenerating, isExpired, message, downloadPdf };
}
