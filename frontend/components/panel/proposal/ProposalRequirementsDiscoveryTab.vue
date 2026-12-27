<template>
  <section aria-labelledby="proposal-discovery-title" class="space-y-4" data-testid="proposal-requirements-discovery">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <h2 id="proposal-discovery-title" class="text-lg font-semibold text-text-default">
        Levantamiento de requerimientos
      </h2>
      <BaseSegmented v-model="section" :options="sections" />
    </div>
    <ProposalRequirementOutline v-if="section === 'outline'" :key="proposalId" :proposal-id="proposalId" :focus="focus" @classify="section = 'classify'" @document="section = 'document'" />
    <RequirementExplorer v-else-if="section === 'classify'" :key="'explorer-' + proposalId" :scope="'proposal-' + proposalId" discovery admin
      :request="categories" :reveal="outlineApi.reveal" />
    <template v-else>
      <p v-if="loading" role="status" class="text-sm text-text-muted">Cargando levantamiento…</p>
      <div v-else-if="failed" role="alert" class="flex flex-wrap items-center gap-3 text-sm text-danger-strong">
        <p>No se pudo cargar el levantamiento.</p>
        <BaseButton variant="secondary" size="sm" @click="retry += 1">Reintentar</BaseButton>
      </div>
      <BaseEmptyState v-else-if="!markdown" title="Esta propuesta aún no tiene un levantamiento de requerimientos." description="Carga el documento completo, o escribe el primer caso en «Por categorías».">
        <template #actions><BaseButton size="sm" data-testid="proposal-discovery-replace" @click="replacing = true">Cargar un documento</BaseButton></template>
      </BaseEmptyState>
      <template v-else>
        <div class="flex flex-wrap items-center gap-2">
          <BaseSegmented v-model="view" :options="options" />
          <BaseButton variant="secondary" size="sm" @click="copyMarkdown">Copiar Markdown</BaseButton>
          <BaseButton variant="secondary" size="sm" @click="downloadMarkdown">Descargar .md</BaseButton>
          <BaseButton variant="secondary" size="sm" data-testid="proposal-discovery-replace" @click="replacing = true">Reemplazar con un documento</BaseButton>
        </div>
        <p class="text-sm text-text-muted">Se arma con los casos, siempre con lo último. Los datos de prueba, sus contraseñas y las notas internas no salen aquí.</p>
        <section v-if="copies.length" class="space-y-2 rounded-xl border border-border-default bg-surface-raised p-4 text-sm text-text-default" aria-labelledby="proposal-discovery-signed" data-testid="proposal-discovery-signed">
          <h3 id="proposal-discovery-signed" class="font-semibold">Copia firmada</h3>
          <p class="text-text-muted">Es el texto exacto que regía al firmar. Nadie la puede cambiar y sólo la ve el equipo.</p>
          <ul class="space-y-1">
            <li v-for="copy in copies" :key="copy.id" class="flex flex-wrap items-center gap-2">
              <span>Firmado o anexo el {{ dayOf(copy.signed_at) }}</span>
              <BaseButton variant="secondary" size="sm" :loading="opening === copy.id" :aria-label="'Descargar la copia firmada del ' + dayOf(copy.signed_at)" @click="downloadCopy(copy)">Descargar .md</BaseButton>
            </li>
          </ul>
        </section>
        <article v-if="view === 'rendered'" class="discovery-document rounded-xl border border-border-default bg-surface p-5 text-sm text-text-default" data-testid="proposal-discovery-rendered">
          <BaseRichTextContent :source="readable" format="markdown_html_v1" />
        </article>
        <pre
          v-else
          class="whitespace-pre-wrap break-words rounded-xl border border-border-default bg-surface-raised p-5 text-sm text-text-default"
          data-testid="proposal-discovery-source"
        >{{ markdown }}</pre>
      </template>
      <RequirementDocumentReplace v-if="replacing" :api="outlineApi" :current="current" :categories-etag="etag" @close="replacing = false" @saved="replaced" />
    </template>
  </section>
</template>

<script setup>
import BaseEmptyState from '~/components/base/BaseEmptyState.vue';
import BaseRichTextContent from '~/components/base/BaseRichTextContent.vue';
import ProposalRequirementOutline from '~/components/panel/proposal/ProposalRequirementOutline.vue';
import RequirementDocumentReplace from '~/components/panel/proposal/RequirementDocumentReplace.vue';
import RequirementExplorer from '~/components/requirements/RequirementExplorer.vue';
import { computed, ref, watch } from 'vue';
import { useRoute } from 'vue-router';
import { usePanelNotify } from '~/composables/usePanelNotify';
import { createPanelOutlineApi } from '~/services/requirementOutlineApi';
import { create_request, get_request, patch_request } from '~/stores/services/request_http';
import { useProposalStore } from '~/stores/proposals';
import { downloadBlob } from '~/utils/downloadFile';
import { hasRequirementFilters } from '~/utils/requirementFilters';

const props = defineProps({ proposalId: { type: Number, required: true } });
const notify = usePanelNotify();
const store = useProposalStore();
const query = useRoute()?.query || {};
const markdown = ref('');
const copies = ref([]);
/** What the server needs to know which text somebody is replacing. */
const current = ref(null);
const etag = ref('');
const replacing = ref(false);
const opening = ref(null);
const loading = ref(true);
const failed = ref(false);
const retry = ref(0);
const view = ref('rendered');
/** Only to read it: each part starts its own paragraph. Without the gap, the expected result was the end of the last step. */
const readable = computed(() => markdown.value.replace(/\n(?=\*\*[^*\n]+:\*\*)/g, '\n\n'));
// Links shared from the explorer carry its filters: they keep opening it.
const section = ref(hasRequirementFilters(query) ? 'classify' : 'outline');
const focus = String(query.caso || '');
const sections = [
  { value: 'outline', label: 'Por categorías', testId: 'proposal-discovery-outline' },
  { value: 'classify', label: 'Clasificar', testId: 'proposal-discovery-classify' },
  { value: 'document', label: 'Documento', testId: 'proposal-discovery-document' },
];
const options = [
  { value: 'rendered', label: 'Vista', testId: 'proposal-discovery-view' },
  { value: 'source', label: 'Markdown', testId: 'proposal-discovery-show-source' },
];
const outlineApi = computed(() => createPanelOutlineApi({ get: get_request, post: create_request, patch: patch_request }, props.proposalId));

// The document carries the category lines, so it is read again every time it is opened.
watch([() => props.proposalId, retry, section], async ([proposalId, , shown], _old, onCleanup) => {
  if (shown !== 'document') return;
  let active = true;
  onCleanup(() => { active = false; });
  loading.value = true;
  failed.value = false;
  markdown.value = '';
  try {
    const response = await store.fetchRequirementsDiscovery(proposalId);
    if (active) {
      markdown.value = response.document?.markdown ?? '';
      current.value = response.document;
      etag.value = response.categories_etag ?? '';
      copies.value = response.signed_copies ?? [];
    }
  } catch {
    if (active) failed.value = true;
  } finally {
    if (active) loading.value = false;
  }
}, { immediate: true });

/** The answer says what nobody recognized and what came back with the document. */
function replaced({ notes_added: notes = [], notices = [] }) {
  replacing.value = false;
  retry.value += 1;
  const said = [notes.length ? `Lo que no se reconoció quedó en las notas internas de ${notes.join(', ')}.` : '', ...notices.map((notice) => notice.message)].filter(Boolean);
  notify.success({ title: 'Levantamiento actualizado con el documento.', detail: said.join(' ') });
}

const categories = (op, payload) => store.requirementCategories(props.proposalId, op, payload);

async function copyMarkdown() {
  try {
    await navigator.clipboard.writeText(markdown.value);
    notify.success({ title: 'Markdown copiado.' });
  } catch {
    notify.error({ title: 'No se pudo copiar el Markdown.' });
  }
}

const saveMarkdown = (text, name) => downloadBlob(new Blob([text], { type: 'text/markdown;charset=utf-8' }), name + '.md');
const downloadMarkdown = () => saveMarkdown(markdown.value, 'levantamiento-requerimientos-' + props.proposalId);

const dayOf = (moment) => new Intl.DateTimeFormat('es-CO', { day: 'numeric', month: 'long', year: 'numeric' }).format(new Date(moment));
async function downloadCopy(copy) {
  opening.value = copy.id;
  try {
    const { markdown: text } = await store.fetchSignedDiscovery(props.proposalId, copy.id);
    saveMarkdown(text, `levantamiento-firmado-${props.proposalId}-${copy.signed_at.slice(0, 10)}`);
  } catch {
    notify.error({ title: 'No se pudo descargar la copia firmada.' });
  } finally {
    opening.value = null;
  }
}
</script>

<style scoped>
/* It is long: every title needs air above it. */
.discovery-document :deep(:is(h1, h2, h3, h4)) { margin: 1.5rem 0 0.5rem; font-weight: 700; }
.discovery-document :deep(.editorial-content > :first-child) { margin-top: 0; }
</style>
