<template>
  <div class="space-y-4">
    <p class="text-sm text-text-muted">
      Usa el Prompt con la propuesta comercial y el detalle técnico. Incorpora el objeto devuelto al JSON de la propuesta.
    </p>
    <p v-if="loading" role="status" class="text-sm text-text-muted">Cargando la guía vigente…</p>
    <div v-else-if="loadError" class="flex flex-wrap items-center gap-2">
      <p role="alert" class="text-sm text-text-muted">{{ loadError }}</p>
      <BaseButton variant="secondary" size="md" @click="loadPrompt">Reintentar</BaseButton>
    </div>
    <div class="flex flex-wrap gap-2">
      <BaseButton
        variant="secondary"
        size="md"
        :disabled="!prompt"
        :disabled-reason="loadError || 'Cargando la guía vigente.'"
        @click="copyPrompt"
      >Copiar Prompt</BaseButton>
      <BaseButton
        variant="secondary"
        size="md"
        :disabled="!prompt"
        :disabled-reason="loadError || 'Cargando la guía vigente.'"
        @click="downloadPrompt"
      >Descargar Prompt</BaseButton>
    </div>
    <BaseTextarea
      :model-value="prompt"
      readonly
      rows="14"
      label="Prompt de levantamiento de requerimientos"
      data-testid="requirements-discovery-prompt"
    />
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue';
import { usePanelNotify } from '~/composables/usePanelNotify';
import { get_request } from '~/stores/services/request_http';
import { downloadBlob } from '~/utils/downloadFile';

const notify = usePanelNotify();
const prompt = ref('');
const loading = ref(true);
const loadError = ref('');

async function loadPrompt() {
  loading.value = true;
  loadError.value = '';
  try {
    const { data } = await get_request('proposals/requirements-discovery/guide/');
    prompt.value = data.prompt;
  } catch {
    loadError.value = 'No se pudo cargar la guía de levantamiento.';
  } finally {
    loading.value = false;
  }
}

onMounted(loadPrompt);

async function copyPrompt() {
  try {
    await navigator.clipboard.writeText(prompt.value);
    notify.success({ title: 'Prompt copiado.' });
  } catch {
    notify.error({ title: 'No se pudo copiar el Prompt.' });
  }
}

function downloadPrompt() {
  downloadBlob(new Blob([prompt.value], { type: 'text/markdown;charset=utf-8' }), 'prompt-levantamiento-requerimientos.md');
}
</script>
