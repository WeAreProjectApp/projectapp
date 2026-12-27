<template>
  <div class="min-w-0 space-y-5" data-testid="proposal-requirement-outline">
    <p v-if="loading" role="status" class="text-sm text-text-muted">Cargando levantamiento…</p>
    <div v-else-if="failed" role="alert" class="flex flex-wrap items-center gap-3 text-sm text-danger-strong">
      <p>No se pudo cargar el levantamiento.</p>
      <BaseButton variant="secondary" size="sm" @click="load()">Reintentar</BaseButton>
    </div>
    <BaseEmptyState v-else-if="!outline.count" title="Esta propuesta aún no tiene casos en su levantamiento."
      description="Escribe el primero aquí, o carga el documento completo. También puedes preparar antes sus categorías.">
      <template #actions>
        <BaseButton ref="create" size="sm" data-testid="requirement-new-case" @click="writeCase()">Escribir el primer caso</BaseButton>
        <BaseButton size="sm" variant="secondary" data-testid="requirement-prepare" @click="emit('classify')">Preparar las categorías</BaseButton>
      </template>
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
          <BaseToggle :model-value="asClient" aria-label="Vista del cliente" data-testid="requirement-client-view" @update:model-value="showAsClient" />
          <div class="min-w-0">
            <p class="font-semibold">Vista del cliente</p>
            <p class="text-text-muted">{{ asClient ? 'Así lo ve el cliente. Para editar, apágala.' : 'Compruébalo como lo verá el cliente, también antes de mostrarlo.' }}</p>
          </div>
        </div>
      </section>

      <BaseAlert v-if="!asClient && outline.previous_version.length" variant="warning" title="Hay cambios que no se ven aquí" data-testid="requirement-previous-version">
        <p>Alguien escribió con la versión anterior del sistema, y aquí todavía no está: <strong>{{ outline.previous_version.join(', ') }}</strong>.</p>
        <p class="mt-1">No se perdió nada. Antes de seguir editando, avisa a quien administra el servidor: si aquí también cambió, tendrá que elegir cuál se queda.</p>
      </BaseAlert>

      <details v-if="!asClient && outline.notices.length" class="rounded-xl border border-border-default bg-surface-raised p-4 text-sm text-text-default" data-testid="requirement-notices">
        <summary class="cursor-pointer font-semibold">Para revisar en los datos de prueba · {{ outline.notices.length }}</summary>
        <ul class="space-y-3 pt-3">
          <li v-for="(notice, index) in outline.notices" :key="index" class="[overflow-wrap:anywhere]">
            <p>{{ notice.message }}</p>
            <p v-if="notice.requirement_ids.length" class="text-text-muted">{{ notice.requirement_ids.join(' · ') }}</p>
          </li>
        </ul>
      </details>

      <p v-if="!asClient && outline.text_locked" class="rounded-xl border border-border-default bg-surface-raised p-4 text-sm text-text-default" data-testid="requirement-signed">
        <strong>Este levantamiento está firmado o anexo a un contrato.</strong> El texto de sus casos no se cambia. Los datos de prueba y las categorías sí.
        <BaseButton variant="link" size="sm" data-testid="requirement-open-document" @click="emit('document')">Ver el documento y lo firmado</BaseButton>
      </p>
      <div v-else-if="!asClient"><BaseButton ref="create" size="sm" data-testid="requirement-new-case" @click="writeCase()">Nuevo caso</BaseButton></div>

      <RequirementOutline :key="asClient ? 'client' : 'team'" ref="reading" :outline="asClient ? clientOutline : outline" :reveal="api.reveal" :focus="focus" :help="asClient">
        <template v-if="!asClient" #level-actions="{ target, entries, label }">
          <BaseActionButton action="edit" :label="'Editar datos de prueba de ' + label" data-testid="requirement-edit-level" @click="edit(target, label, entries)" />
        </template>
        <template v-if="!asClient" #empty-level="{ target, label }">
          <div><BaseButton size="sm" variant="ghost" :aria-label="'Agregar datos de prueba a ' + label" data-testid="requirement-add-level" @click="edit(target, label, [])">
            <BaseActionIcon action="create" />Datos de prueba de {{ label }}
          </BaseButton></div>
        </template>
        <template v-if="!asClient" #case-tools="{ requirement, siblings }">
          <p v-if="requirement.missing.length" class="text-text-muted" data-testid="requirement-missing">{{ missingText(requirement.missing) }}</p>
          <div v-if="editable" class="flex flex-wrap items-center gap-1" data-testid="requirement-case-tools">
            <BaseButton size="sm" variant="secondary" :aria-label="'Editar ' + requirement.id" data-testid="requirement-edit-text" @click="writeCase(requirement)">Editar</BaseButton>
            <BaseActionButton action="move-up" :label="'Subir ' + requirement.id" :disabled="!neighbour(siblings, requirement, -1) || moving" disabled-reason="Ya es el primero de su grupo."
              @click="move(requirement, { before: neighbour(siblings, requirement, -1).id })" />
            <BaseActionButton action="move-down" :label="'Bajar ' + requirement.id" :disabled="!neighbour(siblings, requirement, 1) || moving" disabled-reason="Ya es el último de su grupo."
              @click="move(requirement, { after: neighbour(siblings, requirement, 1).id })" />
            <BaseActionButton action="remove" :label="'Retirar ' + requirement.id" data-testid="requirement-withdraw" @click="withdraw(requirement, siblings)" />
          </div>
        </template>
        <template v-if="!asClient" #case-actions="{ requirement }">
          <BaseActionButton action="edit" :label="'Editar datos de prueba de ' + requirement.id" data-testid="requirement-edit-case" @click="editCase(requirement)" />
        </template>
        <template v-if="!asClient" #empty-case="{ requirement }">
          <div><BaseButton size="sm" variant="secondary" :aria-label="'Agregar datos de prueba a ' + requirement.id" data-testid="requirement-add-case" @click="editCase(requirement)">
            <BaseActionIcon action="create" />Datos de prueba de este caso
          </BaseButton></div>
        </template>
        <template v-if="!asClient" #used-actions="{ requirement }">
          <BaseActionButton action="edit" :label="'Elegir los datos que usa ' + requirement.id" data-testid="requirement-edit-used" @click="choosing = requirement" />
        </template>
        <template v-if="!asClient && upperLevels(outline).length" #empty-used="{ requirement }">
          <div><BaseButton size="sm" variant="ghost" :aria-label="'Elegir los datos que usa ' + requirement.id" data-testid="requirement-add-used" @click="choosing = requirement">
            <BaseActionIcon action="create" />Datos de otro nivel que usa este caso
          </BaseButton></div>
        </template>
        <template v-if="!asClient" #case-team="{ requirement }">
          <section v-if="internal(requirement).length" class="space-y-3 rounded-xl border border-dashed border-border-default p-3" data-testid="requirement-internal">
            <h6 class="font-semibold">Sólo para el equipo</h6>
            <dl class="space-y-3">
              <div v-for="[name, value] in internal(requirement)" :key="name">
                <dt class="text-text-muted">{{ name }}</dt>
                <dd><RequirementText :source="value" /></dd>
              </div>
            </dl>
          </section>
        </template>
        <template v-if="editable" #node-end="{ category, node }">
          <div v-if="node.key"><BaseButton size="sm" variant="ghost" :aria-label="'Nuevo caso en ' + node.name" data-testid="requirement-new-in-node" @click="writeCase(null, category, node)">
            <BaseActionIcon action="create" />Nuevo caso en {{ node.name }}
          </BaseButton></div>
        </template>
      </RequirementOutline>
    </template>

    <RequirementTestDataEditor v-if="editing" :key="editing.key" v-bind="editing" :etag="outline.test_data_etag" :live="access.shared"
      :shared-catalog="outline.shared_catalog" :save="save" :reload="currentLevel" @close="editing = null" @saved="editing = null" />
    <RequirementCaseEditor v-if="writing" :key="writing.key" :requirement="writing.requirement" :place="writing.place" :place-name="writing.placeName" :module-place="writing.modulePlace"
      :live="access.shared" :save="saveCases" :reload="currentCase" @close="writing = null" @saved="afterWriting" />
    <RequirementUsedDataEditor v-if="choosing" :key="choosing.key" :requirement="choosing" :outline="outline" :save="save" :reload="refresh" @close="choosing = null" @saved="choosing = null" />
    <ConfirmModal v-model="confirmState.open" :title="confirmState.title" :message="confirmState.message" :confirm-text="confirmState.confirmText"
      :cancel-text="confirmState.cancelText" :variant="confirmState.variant" @confirm="handleConfirmed" @cancel="handleCancelled" />
  </div>
</template>

<script setup>
import { computed, nextTick, ref, watch } from 'vue';
import ConfirmModal from '~/components/ConfirmModal.vue';
import BaseActionButton from '~/components/base/BaseActionButton.vue';
import BaseAlert from '~/components/base/BaseAlert.vue';
import BaseActionIcon from '~/components/base/BaseActionIcon.vue';
import BaseButton from '~/components/base/BaseButton.vue';
import BaseEmptyState from '~/components/base/BaseEmptyState.vue';
import BaseToggle from '~/components/base/BaseToggle.vue';
import RequirementOutline from '~/components/requirements/outline/RequirementOutline.vue';
import RequirementText from '~/components/requirements/outline/RequirementText.vue';
import RequirementCaseEditor from '~/components/panel/proposal/RequirementCaseEditor.vue';
import RequirementTestDataEditor from '~/components/panel/proposal/RequirementTestDataEditor.vue';
import RequirementUsedDataEditor from '~/components/panel/proposal/RequirementUsedDataEditor.vue';
import { useConfirmModal } from '~/composables/useConfirmModal';
import { usePanelNotify } from '~/composables/usePanelNotify';
import { createPanelOutlineApi } from '~/services/requirementOutlineApi';
import { normalizeApiError } from '~/stores/services/normalize_api_error';
import { create_request, get_request } from '~/stores/services/request_http';
import { upperLevels } from '~/utils/requirementOutline';

const REASONS = {
  no_document: 'Carga primero el levantamiento.',
  no_project: 'Podrás mostrarlo cuando la propuesta tenga un proyecto.',
};

const props = defineProps({
  proposalId: { type: Number, required: true },
  focus: { type: String, default: '' },
});
const emit = defineEmits(['classify', 'document']);
const notify = usePanelNotify();
const { confirmState, requestConfirm, handleConfirmed, handleCancelled } = useConfirmModal();
const api = computed(() => createPanelOutlineApi({ get: get_request, post: create_request }, props.proposalId));
const outline = ref(null);
const clientOutline = ref(null);
const asClient = ref(false);
const loading = ref(true);
const failed = ref(false);
const sharing = ref(false);
const editing = ref(null);
const writing = ref(null);
const choosing = ref(null);
const moving = ref(false);
const reading = ref(null);
const create = ref(null);
let request = 0;

const access = computed(() => outline.value.client_visibility);
const editable = computed(() => !asClient.value && !outline.value.text_locked);
const reason = computed(() => REASONS[access.value.reason] || '');
const accessText = computed(() => {
  if (access.value.shared) return `${access.value.client} lo ve en «${access.value.project.name}», con cada cambio en cuanto se guarda.`;
  return reason.value || 'Sólo lo ve el equipo.';
});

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
  editing.value = writing.value = choosing.value = null;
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

function edit(target, name, entries) {
  editing.value = { key: JSON.stringify(target), target, name, entries };
}
const editCase = (row) => edit({ req_id: row.id }, row.id, row.test_data);

async function save(payload) {
  await api.value.write(payload);
  await load();
}

/** After somebody else wrote, the page keeps what the server has now: whoever opens an editor again starts from there. */
async function refresh() {
  outline.value = await api.value.read();
  return outline.value;
}

/** The level being edited, as the server has it now. */
async function currentLevel() {
  const result = await refresh();
  const { target } = editing.value;
  const axis = result.dimensions.find((node) => node.key === target.category);
  const level = target.req_id ? result.requirements.find((row) => row.id === target.req_id)
    : target.subcategory ? axis?.subcategories.find((node) => node.key === target.subcategory) : axis;
  return { entries: (target.general ? result.general : level?.test_data) || [], etag: result.test_data_etag };
}

const LABELS = { internal_notes: 'Notas internas', module: 'Módulo', priority: 'Prioridad', scope: 'Alcance', verification: 'Verificación' };
/** A case without a module of its own has the one of the title above it. */
const teamValue = (row, name) => row[name] || (name === 'module' && row.module_place ? `${row.module_place}, por el lugar donde está` : '');
const internal = (row) => Object.entries(LABELS).map(([name, label]) => [label, teamValue(row, name)]).filter(([, value]) => value);

const PARTS = { description: 'la descripción', workflows: 'los pasos', expected_result: 'el resultado esperado' };
function missingText(names) {
  const verb = names.length > 1 || names[0] === 'workflows' ? 'Le faltan' : 'Le falta';
  return `${verb} ${names.map((name) => PARTS[name]).join(', ').replace(/, ([^,]*)$/, ' y $1')}.`;
}

/** A new case is born where it was asked for: already classified and below the others of its group. */
function writeCase(row = null, category = null, node = null) {
  const last = node && outline.value.requirements.find((item) => item.key === node.requirements.at(-1)?.key);
  writing.value = {
    key: row?.key || `new-${node?.key || ''}`, requirement: row, placeName: node ? node.name : '',
    modulePlace: (row || last || { module_place: outline.value.phases[0]?.end_place }).module_place || '',
    place: node ? { categories: [{ category: category.key, subcategory: node.key }], ...(last ? { after: last.id } : {}) } : {},
  };
}

async function saveCases(payload) {
  const result = await api.value.writeCases(payload);
  await load();
  return result;
}

async function afterWriting(result) {
  writing.value = null;
  const code = result?.added?.[0];
  if (!code) return;
  await nextTick();
  reading.value?.goTo(outline.value.requirements.find((row) => row.id === code)?.key);
}

/** The case being edited, as the server has it now. */
async function currentCase() {
  const result = await refresh();
  return result.requirements.find((row) => row.id === writing.value.requirement.id);
}

const neighbour = (siblings, row, by) => siblings[siblings.findIndex((item) => item.key === row.key) + by];

async function move(row, place) {
  moving.value = true;
  try {
    await saveCases({ request_id: globalThis.crypto.randomUUID(), changes: [{ mode: 'move', code: row.id, ...place }] });
  } catch (error) {
    failure(error, 'No se pudo mover el caso.');
  } finally {
    moving.value = false;
  }
}

/** The button that was pressed leaves with its case, so the keyboard goes on from the one beside it. */
async function goOnFrom(row) {
  await nextTick();
  if (row) reading.value?.focusOn(row.key);
  else create.value?.$el.focus();
}

/** The server says what goes with the case before anything is deleted. */
async function withdraw(row, siblings) {
  const beside = neighbour(siblings, row, 1) || neighbour(siblings, row, -1);
  const changes = [{ mode: 'withdraw', code: row.id, if_match: row.etag }];
  const send = (extra = {}) => saveCases({ request_id: globalThis.crypto.randomUUID(), changes, ...extra });
  try {
    await send();
  } catch (error) {
    const answer = error.response?.data;
    if (answer?.code !== 'cases_confirmation_required') return failure(error, 'No se pudo retirar el caso.');
    const data = answer.preview.withdrawn[0].test_data;
    const accepted = await requestConfirm({
      title: `Retirar ${row.id}`, variant: 'danger', confirmText: 'Retirar',
      message: `«${row.title}» sale del levantamiento${data ? `, con ${data === 1 ? 'su dato' : `sus ${data} datos`} de prueba` : ''}. No se puede deshacer.`,
    });
    if (!accepted) return;
    try {
      await send({ confirm: true, preview_hash: answer.preview_hash });
      await goOnFrom(beside);
    } catch (second) { failure(second, 'No se pudo retirar el caso.'); await load(); }
  }
}
</script>
