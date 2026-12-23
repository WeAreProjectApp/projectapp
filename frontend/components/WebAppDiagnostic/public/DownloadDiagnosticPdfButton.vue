<template>
  <BaseButton
    unstyled
    icon-only
    type="button"
    data-testid="download-diagnostic-pdf-btn"
    class="pdf-download fixed bottom-[4.75rem] right-4 z-40
           w-12 h-12 rounded-full
           bg-surface/90 dark:bg-primary/90 backdrop-blur-sm shadow-lg
           border border-input-border
           flex items-center justify-center
           text-text-brand/70 dark:text-text-brand/80
           hover:bg-primary/5 dark:hover:bg-primary-soft
           hover:text-text-brand dark:hover:text-text-brand
           hover:border-input-border dark:hover:border-input-border
           transition-colors"
    :disabled="isGenerating"
    :aria-label="isGenerating ? 'Generando PDF' : 'Descargar PDF'"
    :title="isGenerating ? 'Generando...' : 'Descargar PDF'"
    :aria-describedby="failure ? failureId : undefined"
    @click="downloadPdf"
  >
    <svg v-if="isGenerating" class="w-5 h-5 animate-spin" fill="none" viewBox="0 0 24 24">
      <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4" />
      <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z" />
    </svg>
    <svg v-else class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2"
            d="M12 10v6m0 0l-3-3m3 3l3-3m2 8H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
    </svg>
  </BaseButton>
  <!-- Above the share button, which sits right on top of this one. -->
  <p v-if="failure" :id="failureId" role="status" data-testid="download-diagnostic-pdf-error"
    class="fixed bottom-48 right-4 z-40 max-w-[calc(100vw-2rem)] w-72 rounded-xl border border-border-default bg-surface p-3 text-sm text-text-default shadow-lg">
    {{ failure }}
  </p>
</template>

<script setup>
import { ref, useId } from 'vue';
const props = defineProps({
  diagnostic: { type: Object, required: true },
});

const isGenerating = ref(false);
const failure = ref('');
const failureId = useId();

async function downloadPdf() {
  if (isGenerating.value) return;
  isGenerating.value = true;
  failure.value = '';

  try {
    const uuid = props.diagnostic.uuid;
    if (!uuid) return;

    const pdfUrl = `/api/diagnostics/public/${uuid}/pdf/`;
    const response = await fetch(pdfUrl);
    if (!response.ok) {
      throw new Error(`PDF request failed: ${response.status}`);
    }

    const blob = await response.blob();
    // The page of a proxy can come with a 200: it is not the file that was asked for.
    if (blob.type.split(';')[0].trim() !== 'application/pdf' || !blob.size) {
      throw new Error('Invalid diagnostic PDF response');
    }
    const url = URL.createObjectURL(blob);

    const title = props.diagnostic.title || props.diagnostic.client_name || 'Diagnostico';
    const safeName = title.replace(/[^\w\sáéíóúñÁÉÍÓÚÑ-]/g, '').trim().replace(/\s+/g, '_').slice(0, 100);
    const d = new Date();
    const dd = String(d.getDate()).padStart(2, '0');
    const mm = String(d.getMonth() + 1).padStart(2, '0');
    const yy = String(d.getFullYear()).slice(-2);
    const dateSuffix = `${dd}-${mm}-${yy}`;

    const link = document.createElement('a');
    link.href = url;
    link.download = `Diagnostico_${safeName}_${dateSuffix}.pdf`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  } catch (err) {
    console.error('Diagnostic PDF download failed:', err);
    // The words a client already reads when the PDF of a proposal fails.
    failure.value = props.diagnostic.language === 'en'
      ? 'The PDF could not be downloaded. Please try again.'
      : 'No se pudo descargar el PDF. Inténtalo nuevamente.';
  } finally {
    isGenerating.value = false;
  }
}
</script>
