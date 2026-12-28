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
        <div class="min-w-0 space-y-1">
          <p class="font-semibold">Lo que ve el cliente</p>
          <p class="text-text-muted" data-testid="requirement-published">{{ publishedText }}</p>
          <NuxtLink v-if="outline.project" :to="localePath(`/platform/projects/${outline.project.id}/delivery`)" class="font-medium text-text-brand underline" data-testid="requirement-open-delivery">Ir a las entregas de «{{ outline.project.name }}»</NuxtLink>
        </div>
        <div class="flex min-w-0 items-start gap-3">
          <BaseToggle :model-value="asClient" aria-label="Vista del cliente" :disabled="!asClient && access.reason === 'other_client'"
            :disabled-reason="reason" data-testid="requirement-client-view" @update:model-value="showAsClient" />
          <div class="min-w-0">
            <p class="font-semibold">Vista del cliente</p>
            <p class="text-text-muted">{{ asClient ? 'Así lo verá cuando todo esté publicado. Para editar, apágala.' : 'Compruébalo como lo leerá el cliente, también antes de publicarlo.' }}</p>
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
        <strong>Este levantamiento está firmado o anexo a un contrato.</strong> Los casos que el cliente no ha aprobado se pueden corregir. Los textos que no son casos, no. De lo firmado queda una copia exacta.
        <BaseButton variant="link" size="sm" data-testid="requirement-open-document" @click="emit('document')">Ver el documento y lo firmado</BaseButton>
      </p>
      <div v-if="!asClient"><BaseButton ref="create" size="sm" data-testid="requirement-new-case" @click="writeCase()">Nuevo caso</BaseButton></div>

      <RequirementOutline :key="asClient ? 'client' : 'team'" ref="reading" :outline="asClient ? clientOutline : outline" :reveal="api.reveal" :focus="focus" :help="asClient" :team="!asClient">
        <template v-if="!asClient" #level-actions="{ target, entries, label }">
          <BaseActionButton v-if="!reason || isApart(target.category)" action="edit" :label="'Editar datos de prueba de ' + label" data-testid="requirement-edit-level" @click="edit(target, label, entries)" />
        </template>
        <template v-if="!asClient && !reason" #empty-level="{ target, label }">
          <div v-if="!isApart(target.category)"><BaseButton size="sm" variant="ghost" :aria-label="'Agregar datos de prueba a ' + label" data-testid="requirement-add-level" @click="edit(target, label, [])">
            <BaseActionIcon action="create" />Datos de prueba de {{ label }}
          </BaseButton></div>
        </template>
        <template v-if="!asClient" #case-tools="{ requirement, siblings }">
          <p v-if="requirement.missing.length" class="text-text-muted" data-testid="requirement-missing">{{ missingText(requirement.missing) }}</p>
          <p v-if="requirement.delivery" class="text-text-muted" data-testid="requirement-stage">{{ requirement.delivery.status === 'pending' ? 'Está en el borrador de la entrega' : 'Está en la entrega' }} «{{ requirement.delivery.stage }}».</p>
          <div v-if="locked(requirement)" class="space-y-2 rounded-xl border border-border-default bg-surface-raised p-3" data-testid="requirement-locked">
            <p><strong>{{ approvedText(requirement.delivery) }}</strong> No se puede cambiar. Para reemplazarlo, crea una versión nueva y anota por qué.</p>
            <BaseButton size="sm" :aria-label="'Nueva versión de ' + requirement.id" data-testid="requirement-new-version" @click="writeCase(requirement, null, null, 'version')">Nueva versión</BaseButton>
          </div>
          <div class="flex flex-wrap items-center gap-1" data-testid="requirement-case-tools">
            <BaseButton size="sm" variant="secondary" :aria-label="(locked(requirement) ? 'Notas del equipo en ' : 'Editar ') + requirement.id" data-testid="requirement-edit-text" @click="writeCase(requirement, null, null, locked(requirement) ? 'team' : 'case')">{{ locked(requirement) ? 'Notas del equipo' : 'Editar' }}</BaseButton>
            <BaseButton v-if="requirement.number > 1 || locked(requirement)" size="sm" variant="ghost" :aria-label="'Versiones de ' + requirement.id" data-testid="requirement-versions-open" @click="history = requirement">Versiones</BaseButton>
            <BaseActionButton action="move-up" :label="'Subir ' + requirement.id" :disabled="!neighbour(siblings, requirement, -1) || moving" disabled-reason="Ya es el primero de su grupo."
              @click="move(requirement, { before: neighbour(siblings, requirement, -1).id })" />
            <BaseActionButton action="move-down" :label="'Bajar ' + requirement.id" :disabled="!neighbour(siblings, requirement, 1) || moving" disabled-reason="Ya es el último de su grupo."
              @click="move(requirement, { after: neighbour(siblings, requirement, 1).id })" />
            <BaseActionButton v-if="!locked(requirement)" action="remove" :label="'Retirar ' + requirement.id" data-testid="requirement-withdraw" @click="withdraw(requirement, siblings)" />
          </div>
        </template>
        <template v-if="!asClient" #case-actions="{ requirement }">
          <BaseActionButton v-if="!locked(requirement)" action="edit" :label="'Editar datos de prueba de ' + requirement.id" data-testid="requirement-edit-case" @click="editCase(requirement)" />
        </template>
        <template v-if="!asClient" #empty-case="{ requirement }">
          <div v-if="!locked(requirement)"><BaseButton size="sm" variant="secondary" :aria-label="'Agregar datos de prueba a ' + requirement.id" data-testid="requirement-add-case" @click="editCase(requirement)">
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
        <template v-if="!asClient" #node-end="{ category, node }">
          <div v-if="takesCases(category, node)"><BaseButton size="sm" variant="ghost" :aria-label="'Nuevo caso en ' + node.name" data-testid="requirement-new-in-node" @click="writeCase(null, category, node)">
            <BaseActionIcon action="create" />Nuevo caso en {{ node.name }}
          </BaseButton></div>
        </template>
      </RequirementOutline>
    </template>

    <RequirementTestDataEditor v-if="editing" :key="editing.key" v-bind="editing" :etag="outline.test_data_etag" :live="liveText(editing.target)"
      :shared-catalog="outline.shared_catalog" :save="save" :reload="currentLevel" @close="editing = null" @saved="editing = null" />
    <RequirementCaseEditor v-if="writing" :key="writing.key" :requirement="writing.requirement" :place="writing.place" :place-name="writing.placeName" :module-place="writing.modulePlace"
      :live="published(writing.requirement)" :mode="writing.mode" :save="writing.mode === 'version' ? saveVersion : saveCases" :reload="currentCase" @close="writing = null" @saved="afterWriting" />
    <RequirementVersions v-if="history" :key="history.key" :requirement="history" :read="api.versions" @close="history = null" />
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
import RequirementVersions from '~/components/panel/proposal/RequirementVersions.vue';
import { useConfirmModal } from '~/composables/useConfirmModal';
import { usePanelNotify } from '~/composables/usePanelNotify';
import { createPanelOutlineApi } from '~/services/requirementOutlineApi';
import { normalizeApiError } from '~/stores/services/normalize_api_error';
import { create_request, get_request } from '~/stores/services/request_http';
import { formatDate } from '~/utils/formatDate';
import { isApart, takesCases, upperLevels } from '~/utils/requirementOutline';

const props = defineProps({
  proposalId: { type: Number, required: true },
  focus: { type: String, default: '' },
});
const emit = defineEmits(['classify', 'document']);
const notify = usePanelNotify();
const localePath = useLocalePath();
const { confirmState, requestConfirm, handleConfirmed, handleCancelled } = useConfirmModal();
const api = computed(() => createPanelOutlineApi({ get: get_request, post: create_request }, props.proposalId));
const outline = ref(null);
const clientOutline = ref(null);
const asClient = ref(false);
const loading = ref(true);
const failed = ref(false);
const editing = ref(null);
const writing = ref(null);
const choosing = ref(null);
const history = ref(null);
const moving = ref(false);
const reading = ref(null);
const create = ref(null);
let request = 0;

const access = computed(() => outline.value.client_visibility);
/** The team can tidy up from here what the previous client left, because no client reads it. */
const alsoApart = computed(() => (outline.value.dimensions.some((axis) => isApart(axis.key)) ? ' y los de «Cliente anterior»' : ''));
const reason = computed(() => access.value.reason === 'other_client'
  ? `Esta propuesta es de otro cliente, y el del proyecto no la ve. De los datos de prueba, aquí sólo puedes cambiar los de cada caso${alsoApart.value}. Los generales y los de una categoría visible los verá el cliente actual: cámbialos desde una propuesta suya.`
  : '');
const published = (row) => Boolean(row && access.value.published.includes(row.id));
const locked = (row) => Boolean(row.delivery?.locked);
const publishedRows = computed(() => outline.value.requirements.filter(published));
const publishedText = computed(() => {
  if (reason.value) return reason.value;
  if (!outline.value.project) return 'Nada todavía: la propuesta aún no tiene proyecto.';
  if (!publishedRows.value.length && access.value.client_reads_project) {
    return 'Este levantamiento sólo lo ve el equipo. Los datos generales y los de una categoría son del proyecto: el cliente ya puede verlos, porque se le muestra otra fase.';
  }
  if (!publishedRows.value.length) return 'Nada todavía. Lo verá cuando publiques una entrega.';
  return `${publishedRows.value.length} de ${outline.value.count} casos, publicados en Entregas. Cada cambio en ellos le llega al guardarlo.`;
});
const approvedText = ({ answer }) => (answer ? `Lo aprobó ${answer.by} (${formatDate(answer.at)}).` : 'El cliente ya lo aprobó.');
/** How many published cases read the data of a level, because they are in it or because they point to one of them. */
function readersOf({ general, category, subcategory, req_id: code }) {
  if (code) return access.value.published.includes(code) ? 1 : 0;
  if (general) return access.value.general;
  return access.value.levels.find((level) => level.category === category && level.subcategory === subcategory)?.count || 0;
}
function liveText(target) {
  const count = readersOf(target);
  if (!count) return '';
  return target.req_id ? 'El cliente ya ve este caso. Verá los datos nuevos en cuanto los guardes.'
    : `El cliente los verá al guardar: ${count === 1 ? '1 caso publicado los usa' : `${count} casos publicados los usan`}.`;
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
  editing.value = writing.value = choosing.value = history.value = null;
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
function writeCase(row = null, category = null, node = null, mode = 'case') {
  const last = node && outline.value.requirements.find((item) => item.key === node.requirements.at(-1)?.key);
  writing.value = {
    key: `${mode}-${row?.key || `new-${node?.key || ''}`}`, mode, requirement: row, placeName: node ? node.name : '',
    modulePlace: (row || last || { module_place: outline.value.phases[0]?.end_place }).module_place || '',
    place: node ? { categories: [{ category: category.key, subcategory: node.key }], ...(last ? { after: last.id } : {}) } : {},
  };
}

async function saveCases(payload) {
  const result = await api.value.writeCases(payload);
  await load();
  return result;
}
async function saveVersion(payload) {
  const result = await api.value.createVersion(payload);
  await load();
  notify.success({ title: `${result.req_id} volvió a revisión`, detail: `Es la versión ${result.version}. El cliente recibirá un aviso.` });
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
      message: [`«${row.title}» sale del levantamiento${data ? `, con ${data === 1 ? 'su dato' : `sus ${data} datos`} de prueba` : ''}.`,
        published(row) ? 'El cliente deja de verlo entre lo que tiene que probar.' : '',
        answer.preview.signed ? 'El contrato ya está firmado: el levantamiento dejará de decir lo mismo que lo firmado.' : '',
        'No se puede deshacer.'].filter(Boolean).join(' '),
    });
    if (!accepted) return;
    try {
      await send({ confirm: true, preview_hash: answer.preview_hash });
      await goOnFrom(beside);
    } catch (second) { failure(second, 'No se pudo retirar el caso.'); await load(); }
  }
}
</script>
