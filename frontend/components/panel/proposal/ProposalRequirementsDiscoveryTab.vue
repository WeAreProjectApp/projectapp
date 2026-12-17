<template>
  <section aria-labelledby="proposal-discovery-title" class="space-y-4" data-testid="proposal-requirements-discovery">
    <h2 id="proposal-discovery-title" class="text-lg font-semibold text-text-default">
      Levantamiento de requerimientos
    </h2>
    <RequirementExplorer v-if="!loading && !failed" :key="proposalId" :scope="'proposal-' + proposalId" discovery admin
      :request="categories" @changed="refreshText" />
    <p v-if="loading" role="status" class="text-sm text-text-muted">Cargando levantamiento…</p>
    <div v-else-if="failed" role="alert" class="flex flex-wrap items-center gap-3 text-sm text-danger-strong">
      <p>No se pudo cargar el levantamiento.</p>
      <BaseButton variant="secondary" size="sm" @click="retry += 1">Reintentar</BaseButton>
    </div>
    <p v-else-if="!markdown" class="text-sm text-text-muted">
      Esta propuesta aún no tiene un levantamiento de requerimientos.
    </p>
    <template v-else>
      <div class="flex flex-wrap items-center gap-2">
        <BaseSegmented v-model="view" :options="options" />
        <BaseButton variant="secondary" size="sm" @click="copyMarkdown">Copiar Markdown</BaseButton>
        <BaseButton variant="secondary" size="sm" @click="downloadMarkdown">Descargar .md</BaseButton>
      </div>
      <article
        v-if="view === 'rendered'"
        class="prose prose-sm max-w-none break-words rounded-xl border border-border-default bg-surface p-5 dark:prose-invert"
        data-testid="proposal-discovery-rendered"
        v-html="rendered"
      />
      <pre
        v-else
        class="whitespace-pre-wrap break-words rounded-xl border border-border-default bg-surface-raised p-5 text-sm text-text-default"
        data-testid="proposal-discovery-source"
      >{{ markdown }}</pre>
    </template>
  </section>
</template>

<script setup>
import RequirementExplorer from '~/components/requirements/RequirementExplorer.vue';
import { computed, ref, watch } from 'vue';
import { usePanelNotify } from '~/composables/usePanelNotify';
import { useProposalStore } from '~/stores/proposals';
import { downloadBlob } from '~/utils/downloadFile';
import { sourceToHtml } from '~/utils/editorialFormat';

const props = defineProps({ proposalId: { type: Number, required: true } });
const notify = usePanelNotify();
const store = useProposalStore();
const markdown = ref('');
const loading = ref(true);
const failed = ref(false);
const retry = ref(0);
const view = ref('rendered');
const rendered = computed(() => sourceToHtml(markdown.value, 'document', { strict: false }));
const options = [
  { value: 'rendered', label: 'Vista', testId: 'proposal-discovery-view' },
  { value: 'source', label: 'Markdown', testId: 'proposal-discovery-show-source' },
];

watch([() => props.proposalId, retry], async ([proposalId], _old, onCleanup) => {
  let current = true;
  onCleanup(() => { current = false; });
  loading.value = true;
  failed.value = false;
  markdown.value = '';
  try {
    const response = await store.fetchRequirementsDiscovery(proposalId);
    if (current) markdown.value = response.document?.markdown ?? '';
  } catch {
    if (current) failed.value = true;
  } finally {
    if (current) loading.value = false;
  }
}, { immediate: true });

const categories = (op, payload) => store.requirementCategories(props.proposalId, op, payload);
async function refreshText() {
  const id = props.proposalId;
  const result = await store.fetchRequirementsDiscovery(id);
  if (props.proposalId === id) markdown.value = result.document?.markdown ?? '';
}

async function copyMarkdown() {
  try {
    await navigator.clipboard.writeText(markdown.value);
    notify.success({ title: 'Markdown copiado.' });
  } catch {
    notify.error({ title: 'No se pudo copiar el Markdown.' });
  }
}

function downloadMarkdown() {
  downloadBlob(
    new Blob([markdown.value], { type: 'text/markdown;charset=utf-8' }),
    'levantamiento-requerimientos-' + props.proposalId + '.md',
  );
}
</script>
