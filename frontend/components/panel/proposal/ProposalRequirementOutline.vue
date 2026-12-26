<template>
  <div class="min-w-0 space-y-5" data-testid="proposal-requirement-outline">
    <p v-if="loading" role="status" class="text-sm text-text-muted">Cargando levantamiento…</p>
    <div v-else-if="failed" role="alert" class="flex flex-wrap items-center gap-3 text-sm text-danger-strong">
      <p>No se pudo cargar el levantamiento.</p>
      <BaseButton variant="secondary" size="sm" @click="load()">Reintentar</BaseButton>
    </div>
    <BaseEmptyState v-else-if="!outline.count" title="Esta propuesta aún no tiene casos en su levantamiento."
      description="Mientras tanto puedes preparar sus categorías.">
      <template #actions><BaseButton size="sm" data-testid="requirement-prepare" @click="emit('classify')">Preparar las categorías</BaseButton></template>
    </BaseEmptyState>
    <template v-else>
      <section class="grid min-w-0 gap-4 rounded-xl border border-border-default bg-surface p-4 text-sm text-text-default lg:grid-cols-2" aria-label="Quién ve el levantamiento">
        <div class="flex min-w-0 items-start gap-3">
          <BaseToggle :model-value="access.shared" aria-label="Mostrar al cliente en Plataforma" :disabled="!access.can_share || sharing"
            :disabled-reason="reason" data-testid="requirement-share" @update:model-value="changeVisibility" />
          <div class="min-w-0">
            <p class="font-semibold">Mostrar al cliente en Plataforma</p>
            <p class="text-text-muted" data-testid="requirement-share-state">{{ accessText }}</p>
          </div>
        </div>
        <div class="flex min-w-0 items-start gap-3">
          <BaseToggle :model-value="asClient" aria-label="Vista del cliente" :disabled="!asClient && access.reason === 'other_client'"
            :disabled-reason="reason" data-testid="requirement-client-view" @update:model-value="showAsClient" />
          <div class="min-w-0">
            <p class="font-semibold">Vista del cliente</p>
            <p class="text-text-muted">{{ asClient ? 'Así lo ve el cliente. Para editar, apágala.' : 'Compruébalo como lo verá el cliente, también antes de mostrarlo.' }}</p>
          </div>
        </div>
      </section>

      <details v-if="!asClient && outline.notices.length" class="rounded-xl border border-border-default bg-surface-raised p-4 text-sm text-text-default" data-testid="requirement-notices">
        <summary class="cursor-pointer font-semibold">Para revisar en los datos de prueba · {{ outline.notices.length }}</summary>
        <ul class="space-y-3 pt-3">
          <li v-for="(notice, index) in outline.notices" :key="index" class="[overflow-wrap:anywhere]">
            <p>{{ notice.message }}</p>
            <p v-if="notice.requirement_ids.length" class="text-text-muted">{{ notice.requirement_ids.join(' · ') }}</p>
          </li>
        </ul>
      </details>

      <RequirementOutline :key="asClient ? 'client' : 'team'" :outline="asClient ? clientOutline : outline" :reveal="api.reveal" :focus="focus" :help="asClient">
        <template v-if="!asClient" #level-actions="{ target, entries, label }">
          <BaseActionButton action="edit" :label="'Editar datos de prueba de ' + label" data-testid="requirement-edit-level" @click="edit(target, label, entries)" />
        </template>
        <template v-if="!asClient" #empty-level="{ target, label }">
          <div><BaseButton size="sm" variant="ghost" :aria-label="'Agregar datos de prueba a ' + label" data-testid="requirement-add-level" @click="edit(target, label, [])">
            <BaseActionIcon action="create" />Datos de prueba de {{ label }}
          </BaseButton></div>
        </template>
        <template v-if="!asClient" #case-actions="{ requirement }">
          <BaseActionButton action="edit" :label="'Editar datos de prueba de ' + requirement.id" data-testid="requirement-edit-case" @click="editCase(requirement)" />
        </template>
        <template v-if="!asClient" #empty-case="{ requirement }">
          <div><BaseButton size="sm" variant="secondary" :aria-label="'Agregar datos de prueba a ' + requirement.id" data-testid="requirement-add-case" @click="editCase(requirement)">
            <BaseActionIcon action="create" />Datos de prueba de este caso
          </BaseButton></div>
        </template>
        <template v-if="!asClient" #case-note="{ requirement }">
          <p v-if="requirement.test_data_source === 'text'" class="text-text-muted">Estos datos vienen del texto del levantamiento.</p>
          <div v-else-if="requirement.test_data_in_text" class="space-y-3 rounded-xl border border-dashed border-border-default p-3" data-testid="requirement-two-sources">
            <p>Este caso tiene datos en el texto y guardados aparte. <strong>Mandan los guardados.</strong></p>
            <div class="flex flex-wrap gap-2">
              <BaseButton size="sm" variant="secondary" :aria-expanded="Boolean(inText[requirement.key])" @click="inText[requirement.key] = !inText[requirement.key]">
                {{ inText[requirement.key] ? 'Ocultar los del texto' : 'Ver los del texto' }}
              </BaseButton>
              <BaseButton size="sm" variant="ghost" :loading="resetting === requirement.key" data-testid="requirement-reset" @click="reset(requirement)">Volver a los del texto</BaseButton>
            </div>
            <RequirementTestData v-if="inText[requirement.key]" title="Datos escritos en el texto del caso" :entries="requirement.test_data_in_text" :level="6" force-open />
          </div>
        </template>
      </RequirementOutline>
    </template>

    <RequirementTestDataEditor v-if="editing" :key="editing.key" v-bind="editing" :etag="outline.test_data_etag"
      :live="clientReads(editing.target)" :shared-catalog="outline.shared_catalog"
      :save="save" :reload="currentLevel" @close="editing = null" @saved="editing = null" />
    <ConfirmModal v-model="confirmState.open" :title="confirmState.title" :message="confirmState.message" :confirm-text="confirmState.confirmText"
      :cancel-text="confirmState.cancelText" :variant="confirmState.variant" @confirm="handleConfirmed" @cancel="handleCancelled" />
  </div>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue';
import ConfirmModal from '~/components/ConfirmModal.vue';
import BaseActionButton from '~/components/base/BaseActionButton.vue';
import BaseActionIcon from '~/components/base/BaseActionIcon.vue';
import BaseButton from '~/components/base/BaseButton.vue';
import BaseEmptyState from '~/components/base/BaseEmptyState.vue';
import BaseToggle from '~/components/base/BaseToggle.vue';
import RequirementOutline from '~/components/requirements/outline/RequirementOutline.vue';
import RequirementTestData from '~/components/requirements/outline/RequirementTestData.vue';
import RequirementTestDataEditor from '~/components/panel/proposal/RequirementTestDataEditor.vue';
import { useConfirmModal } from '~/composables/useConfirmModal';
import { usePanelNotify } from '~/composables/usePanelNotify';
import { createPanelOutlineApi } from '~/services/requirementOutlineApi';
import { normalizeApiError } from '~/stores/services/normalize_api_error';
import { create_request, get_request } from '~/stores/services/request_http';

const REASONS = {
  no_document: 'Carga primero el levantamiento.',
  no_project: 'Podrás mostrarlo cuando la propuesta tenga un proyecto.',
  other_client: 'Esta propuesta es de otro cliente: el del proyecto no la ve. Los datos generales y los de una categoría son del proyecto: ésos sí puede verlos cuando se le muestre una fase suya.',
};

const props = defineProps({
  proposalId: { type: Number, required: true },
  focus: { type: String, default: '' },
});
const emit = defineEmits(['classify']);
const notify = usePanelNotify();
const { confirmState, requestConfirm, handleConfirmed, handleCancelled } = useConfirmModal();
const api = computed(() => createPanelOutlineApi({ get: get_request, post: create_request }, props.proposalId));
const outline = ref(null);
const clientOutline = ref(null);
const asClient = ref(false);
const loading = ref(true);
const failed = ref(false);
const sharing = ref(false);
const resetting = ref('');
const editing = ref(null);
const inText = reactive({});
let request = 0;

const access = computed(() => outline.value.client_visibility);
const reason = computed(() => REASONS[access.value.reason] || '');
const accessText = computed(() => {
  if (access.value.shared) return `${access.value.client} lo ve en «${access.value.project.name}», con cada cambio en cuanto se guarda.`;
  if (reason.value || !access.value.client_reads_project) return reason.value || 'Sólo lo ve el equipo.';
  return 'Este levantamiento sólo lo ve el equipo. Los datos generales y los de una categoría son del proyecto: '
    + 'el cliente ya puede verlos, porque se le muestra otra fase.';
});

/** An internal category stays with the team. The data of a requirement follow this proposal, and the rest follow the project. */
function clientReads({ req_id: requirement, category }) {
  if (outline.value.dimensions.some((axis) => axis.key === category && !axis.client_visible)) return false;
  return access.value.shared || (!requirement && access.value.client_reads_project);
}

async function load() {
  const current = ++request;
  failed.value = false;
  loading.value = !outline.value;
  try {
    const result = await api.value.read();
    if (current === request) outline.value = result;
  } catch {
    if (current === request) failed.value = true;
  } finally {
    if (current === request) loading.value = false;
  }
}

watch(() => props.proposalId, () => {
  asClient.value = false;
  editing.value = null;
  outline.value = null;
  load();
}, { immediate: true });

const failure = (error, title) => notify.error({ title, detail: normalizeApiError(error, 'Vuelve a intentarlo.').message });

async function showAsClient(value) {
  try {
    if (value) clientOutline.value = await api.value.readAsClient();
    asClient.value = value;
  } catch (error) { failure(error, 'No se pudo abrir la vista del cliente.'); }
}

/** «3 casos y 1 dato de prueba» */
const amounts = (cases, data) => `${cases} ${cases === 1 ? 'caso' : 'casos'} y ${data} ${data === 1 ? 'dato' : 'datos'} de prueba`;

function countOf(reading) {
  const boxes = [reading.general, ...reading.requirements.map((row) => row.test_data)];
  for (const axis of reading.dimensions) boxes.push(axis.test_data, ...axis.subcategories.map((sub) => sub.test_data));
  return boxes.reduce((total, entries) => total + entries.length, 0);
}

async function changeVisibility(shared) {
  sharing.value = true;
  try {
    if (shared) {
      const reading = await api.value.readAsClient();
      const accepted = await requestConfirm({
        title: 'Mostrar el levantamiento al cliente',
        message: `${access.value.client} verá en Plataforma ${amounts(reading.count, countOf(reading))}. `
          + 'También verá cada cambio en cuanto lo guardes.',
        confirmText: 'Mostrar',
      });
      if (!accepted) return;
    }
    outline.value = { ...outline.value, client_visibility: await api.value.share(shared) };
  } catch (error) {
    failure(error, 'No se pudo cambiar quién ve el levantamiento.');
  } finally {
    sharing.value = false;
  }
}

function edit(target, name, entries, fromText = false) {
  editing.value = { key: JSON.stringify(target), target, name, entries, fromText };
}
const editCase = (row) => edit({ req_id: row.id }, row.id, row.test_data, row.test_data_source === 'text');

async function save(payload) {
  await api.value.write(payload);
  await load();
}

/** The level being edited, as the server has it now. */
async function currentLevel() {
  const result = await api.value.read();
  const { target } = editing.value;
  const axis = result.dimensions.find((node) => node.key === target.category);
  const level = target.req_id ? result.requirements.find((row) => row.id === target.req_id)
    : target.subcategory ? axis?.subcategories.find((node) => node.key === target.subcategory) : axis;
  return { entries: (target.general ? result.general : level?.test_data) || [], etag: result.test_data_etag };
}

async function reset(row) {
  resetting.value = row.key;
  try {
    await save({
      if_match: outline.value.test_data_etag, request_id: globalThis.crypto.randomUUID(),
      changes: [{ req_id: row.id, mode: 'reset' }],
    });
    inText[row.key] = false;
  } catch (error) {
    failure(error, 'No se pudieron recuperar los datos del texto.');
    await load();
  } finally {
    resetting.value = '';
  }
}
</script>
