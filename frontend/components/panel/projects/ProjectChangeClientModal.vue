<template>
  <BaseModal
    :model-value="open"
    kind="detail"
    title-id="project-change-client-title"
    @close="emit('close')"
  >
    <div class="px-6 pt-6 pb-2">
      <h3 id="project-change-client-title" class="text-lg font-bold text-text-default">
        Cambiar el cliente de "{{ project?.name }}"
      </h3>
      <p class="text-sm text-text-subtle mt-1">
        Elige el cliente destino y revisa el impacto completo antes de
        confirmar. Los documentos emitidos nunca se tocan.
      </p>
    </div>

    <div class="px-6 py-4 space-y-4" data-testid="project-change-client-modal">
      <ClientAutocomplete
        v-model="clientId"
        class="panel-portrait:max-w-xl"
        test-id="project-change-client-picker"
        placeholder="Buscar el cliente destino..."
        :show-linked-hint="false"
        @select="onClientSelect"
      />

      <BaseAlert
        v-if="errorMessage"
        variant="warning"
        data-testid="project-change-client-error"
      >
        {{ errorMessage }}
      </BaseAlert>

      <p v-if="isLoadingPreview" class="text-sm text-text-subtle">
        Calculando el impacto...
      </p>

      <BaseAlert
        v-if="isBlocked && !isLoadingPreview"
        variant="warning"
        data-testid="project-change-client-blockers"
      >
        <h4 class="font-semibold mb-2">
          No se puede cambiar el cliente de este proyecto
        </h4>
        <ul class="list-disc pl-4 space-y-1">
          <li v-for="message in blockerMessages" :key="message">
            {{ message }}
          </li>
        </ul>
        <p v-if="needsNewProject" class="mt-2" data-testid="project-change-client-resolution">
          La historia financiera o de entregas queda con el cliente actual. Crea un proyecto nuevo para el cliente destino.
        </p>
      </BaseAlert>

      <div
        v-if="preview && !isLoadingPreview"
        class="grid gap-4"
        :class="{ 'panel-landscape:grid-cols-[minmax(0,1.15fr)_minmax(16rem,0.85fr)]': !isBlocked }"
      >
        <div
          class="rounded-lg border border-border-muted bg-surface-muted divide-y divide-border-muted"
          data-testid="project-change-client-preview"
        >
          <section
            v-if="proposals.length && !isBlocked"
            class="px-3 py-2"
            data-testid="project-change-client-proposals"
          >
            <p class="text-xs font-semibold text-text-default mb-1">
              Propuestas ({{ proposals.length }}): pasan al nuevo cliente o se
              quedan con el actual, según lo que elijas.
            </p>
            <ul class="text-xs text-text-muted space-y-0.5 max-h-24 overflow-y-auto">
              <li v-for="row in proposals" :key="`p-${row.id}`" class="break-words">
                {{ row.title }}
              </li>
            </ul>
          </section>
          <section
            v-if="resources.count && !isBlocked"
            class="px-3 py-2"
            data-testid="project-change-client-resources"
          >
            <p class="text-xs font-semibold text-text-default mb-1">
              Recursos del proyecto ({{ resources.count }}): siguen en él o
              quedan archivados, según lo que elijas.
            </p>
            <ul class="text-xs text-text-muted space-y-0.5">
              <li v-for="row in resources.files" :key="`r-${row.label}`" class="break-words">
                {{ row.label }}: {{ row.count }} {{ row.count === 1 ? 'archivo' : 'archivos' }}
              </li>
              <li v-if="!resources.files.length">
                Sin archivos.
              </li>
            </ul>
          </section>
          <section
            v-if="testData.count && !isBlocked"
            class="px-3 py-2"
            data-testid="project-change-client-test-data"
          >
            <p class="text-xs font-semibold text-text-default mb-1">
              Datos de prueba generales y de categoría ({{ testData.count }}):
              siguen en su sitio o quedan aparte, sólo para el equipo, según lo
              que elijas.
            </p>
            <ul class="text-xs text-text-muted space-y-0.5">
              <li>{{ testData.passwords ? `Con contraseña: ${testData.passwords}` : 'Ninguno tiene contraseña' }}</li>
              <li>Los de cada caso van con su propuesta</li>
            </ul>
          </section>
          <section v-if="movable.length" class="px-3 py-2">
            <p class="text-xs font-semibold uppercase tracking-wide text-text-subtle mb-1">
              Registros del proyecto ({{ movable.length }})
            </p>
            <ul class="text-xs text-text-default space-y-0.5 max-h-40 overflow-y-auto">
              <li v-for="row in movable" :key="`m-${row.entity}-${row.id}`" class="break-words">
                {{ row.label }}
              </li>
            </ul>
          </section>
          <section
            v-if="preview.incomes_blocked.length"
            class="px-3 py-2"
            data-testid="project-change-client-blocked"
          >
            <p class="text-xs font-semibold text-text-default mb-1">
              Con cuenta de cobro activa ({{ preview.incomes_blocked.length }}):
              se desvinculan del proyecto y conservan su cliente.
            </p>
            <ul class="text-xs text-text-muted space-y-0.5 max-h-24 overflow-y-auto">
              <li v-for="row in preview.incomes_blocked" :key="`b-${row.id}`" class="break-words">
                {{ row.label }} · {{ row.period_label }}
              </li>
            </ul>
          </section>
          <section v-if="preview.draft_accounts.length" class="px-3 py-2">
            <p class="text-xs font-semibold uppercase tracking-wide text-text-subtle mb-1">
              Borradores de cuenta ({{ preview.draft_accounts.length }})
            </p>
            <ul class="text-xs text-text-muted space-y-0.5">
              <li v-for="row in preview.draft_accounts" :key="`d-${row.id}`" class="break-words">
                {{ row.public_number || row.title }}
              </li>
            </ul>
          </section>
          <section
            v-if="preview.issued_accounts.length"
            class="px-3 py-2"
            data-testid="project-change-client-issued"
          >
            <p class="text-xs font-semibold text-text-default mb-1">
              Emitidas ({{ preview.issued_accounts.length }}): no se reasignan.
              Si hubo un error, anula y emite una nueva.
            </p>
            <ul class="text-xs text-text-muted space-y-0.5">
              <li v-for="row in preview.issued_accounts" :key="`i-${row.id}`" class="break-words">
                {{ row.public_number || row.title }} · {{ row.status_label }}
              </li>
            </ul>
          </section>
          <section v-if="preview.clientless.length" class="px-3 py-2">
            <p class="text-xs text-text-muted">
              {{ preview.clientless.length }} sin cliente: quedan como están
              (complétalos luego con la asignación masiva).
            </p>
          </section>
          <section v-if="preview.other_documents_count" class="px-3 py-2">
            <p class="text-xs text-text-muted">
              {{ preview.other_documents_count }} documento(s) siguen en el
              proyecto y conservan su cliente.
            </p>
          </section>
          <section
            v-if="preview.communication_threads_detaching.length"
            class="px-3 py-2"
            data-testid="project-change-client-communications"
          >
            <p class="text-xs font-semibold text-text-default mb-1">
              Comunicaciones históricas ({{ preview.communication_threads_detaching.length }}):
              conservan su cliente original y se desvinculan del proyecto.
            </p>
            <ul class="text-xs text-text-muted space-y-0.5 max-h-24 overflow-y-auto">
              <li
                v-for="row in preview.communication_threads_detaching"
                :key="`c-${row.id}`"
                class="break-words"
              >
                {{ row.title }}
              </li>
            </ul>
          </section>
        </div>

        <!-- Each permitted cascade requires an explicit choice of its reason. -->
        <div
          v-if="!isBlocked"
          class="self-start space-y-3 rounded-xl border border-border-muted bg-surface-muted p-4 panel-landscape:sticky panel-landscape:top-4"
          role="radiogroup"
          aria-labelledby="project-change-client-mode-label"
          data-testid="project-change-client-mode"
        >
          <p id="project-change-client-mode-label" class="text-sm font-medium text-text-default">
            ¿Por qué cambia de cliente?
          </p>
          <label
            v-for="option in MODE_OPTIONS"
            :key="option.value"
            class="flex cursor-pointer items-start gap-3 rounded-lg border p-3"
            :class="mode === option.value ? 'border-primary-strong bg-primary-soft' : 'border-border-default bg-surface'"
          >
            <input
              v-model="mode"
              type="radio"
              name="project-change-client-mode"
              :value="option.value"
              class="mt-0.5 h-4 w-4 shrink-0 text-text-brand focus:ring-focus-ring/30"
            />
            <span class="min-w-0 space-y-0.5">
              <span class="block text-sm font-medium text-text-default">{{ option.label }}</span>
              <span class="block text-xs text-text-muted">{{ option.detail }}</span>
            </span>
          </label>
        </div>
      </div>
    </div>

    <template #footer>
      <BaseModalActions>
        <BaseButton
          variant="secondary"
          size="sm"
          data-testid="project-change-client-cancel"
          @click="emit('close')"
        >
          Cancelar
        </BaseButton>
        <BaseControlGate
          :reasons="confirmBlockReasons"
          label="Cambiar cliente no disponible"
          align="end"
        >
          <template #default="{ describedBy }">
            <BaseButton
              variant="primary"
              size="sm"
              :loading="store.isUpdating || isLoadingPreview"
              :disabled="!canConfirm"
              :disabled-reason="confirmBlockReasons.join(' ')"
              :aria-describedby="describedBy"
              data-testid="project-change-client-confirm"
              @click="confirmChange"
            >
              {{ store.isUpdating ? 'Aplicando...' : 'Cambiar cliente del proyecto' }}
            </BaseButton>
          </template>
        </BaseControlGate>
      </BaseModalActions>
    </template>
  </BaseModal>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import BaseAlert from '~/components/base/BaseAlert.vue';
import BaseButton from '~/components/base/BaseButton.vue';
import BaseModal from '~/components/base/BaseModal.vue';
import ClientAutocomplete from '~/components/ui/ClientAutocomplete.vue';
import { usePanelNotify } from '~/composables/usePanelNotify';
import { usePanelProjectsStore } from '~/stores/panel_projects';

/**
 * The guided cascade for changing a project's owner — the only path (the
 * form keeps the field immutable). Pick the destination, read the full
 * impact, choose a mode EVERY time (no preselection: "preguntar cada vez"
 * is the agreed rule), confirm. A 409 means the linked set moved under the
 * open dialog: the preview reloads instead of guessing.
 */
const props = defineProps({
  open: { type: Boolean, default: false },
  project: { type: Object, default: null },
});

const emit = defineEmits(['close', 'changed']);

// The reason decides what follows the project; the API calls them modes.
const MODE_OPTIONS = [
  {
    value: 'move',
    label: 'El cliente estaba mal puesto',
    detail: 'Los registros, la propuesta y los recursos se van con el proyecto al nuevo cliente. Los datos de prueba generales y de categoría, también.',
  },
  {
    value: 'detach',
    label: 'El proyecto pasa a otro cliente',
    detail: 'Los registros y la propuesta se quedan con el cliente actual, y los registros dejan de estar en el proyecto. Los datos de prueba generales y de categoría quedan aparte, sólo para el equipo: si el proyecto vuelve a este cliente, no regresan solos. Los recursos quedan archivados. El nuevo no ve la propuesta ni los recursos.',
  },
];

const store = usePanelProjectsStore();
const notify = usePanelNotify();

const clientId = ref(null);
const clientName = ref('');
const preview = ref(null);
const mode = ref('');
const isLoadingPreview = ref(false);
const errorMessage = ref('');

const isBlocked = computed(() => preview.value?.can_apply === false);
const blockers = computed(() => preview.value?.blockers || []);
// One package has several files, and each one blocks: say its reason once.
const blockerMessages = computed(() => [...new Set(blockers.value.map((blocker) => blocker.message))]);
const needsNewProject = computed(() => blockers.value.some(
  (blocker) => blocker.resolution === 'create_new_project',
));

const proposals = computed(() => preview.value?.proposals || []);
const resources = computed(() => preview.value?.resources || { count: 0, files: [] });
const testData = computed(() => preview.value?.test_data || { count: 0, passwords: 0 });

const movable = computed(() => {
  if (!preview.value) return [];
  return [
    ...preview.value.hostings_move.map((row) => ({ ...row, entity: 'hosting' })),
    ...preview.value.incomes_move.map((row) => ({
      ...row,
      entity: 'income',
      label: `${row.label} · ${row.kind_label} · ${row.period_label}`,
    })),
  ];
});

const canConfirm = computed(() => Boolean(
  preview.value && !isBlocked.value && mode.value && !store.isUpdating && !isLoadingPreview.value,
));

const confirmBlockReasons = computed(() => [
  clientId.value == null ? 'Elige el cliente de destino.' : '',
  clientId.value != null && !preview.value && !isLoadingPreview.value
    ? (errorMessage.value || 'Vuelve a cargar el impacto del cambio.')
    : '',
  isBlocked.value ? 'No se puede cambiar el cliente de este proyecto.' : '',
  preview.value && !isBlocked.value && !mode.value
    ? 'Elige por qué cambia de cliente.'
    : '',
].filter(Boolean));

watch(() => props.open, (open) => {
  if (!open) return;
  clientId.value = null;
  clientName.value = '';
  preview.value = null;
  mode.value = '';
  errorMessage.value = '';
});

function onClientSelect(client) {
  clientName.value = client?.name || '';
}

watch(clientId, (id) => {
  preview.value = null;
  mode.value = '';
  errorMessage.value = '';
  if (id != null) loadPreview();
});

async function loadPreview() {
  isLoadingPreview.value = true;
  const result = await store.previewChangeClient(props.project.id, clientId.value);
  isLoadingPreview.value = false;
  if (!result.success) {
    errorMessage.value = result.message;
    return;
  }
  preview.value = result.data;
}

async function confirmChange() {
  if (!canConfirm.value) return;
  errorMessage.value = '';
  const result = await store.changeClient(props.project.id, {
    client_profile_id: clientId.value,
    mode: mode.value,
    hosting_ids: preview.value.hosting_ids,
    income_ids: preview.value.income_ids,
    communication_thread_ids: preview.value.communication_thread_ids,
  }, preview.value);
  if (result.success) {
    const { moved, detached } = result.data;
    const parts = [];
    const movedTotal = moved.hostings + moved.incomes + moved.draft_accounts + (moved.proposals ?? 0);
    const detachedTotal = detached.hostings + detached.incomes + detached.draft_accounts;
    if (movedTotal) parts.push(`${movedTotal} movidos al nuevo cliente`);
    if (detachedTotal) parts.push(`${detachedTotal} desvinculados`);
    if (result.data.archived_resources) parts.push(`${result.data.archived_resources} recursos archivados`);
    if (result.data.test_data_apart) parts.push(`${result.data.test_data_apart} datos de prueba aparte, sólo para el equipo`);
    if (result.data.detached_communications) {
      parts.push(`${result.data.detached_communications} comunicaciones preservadas`);
    }
    notify.success({
      title: `"${props.project.name}" ahora es de ${clientName.value}`,
      detail: parts.join(' · '),
    });
    const greetings = result.data.greetings_to_review || [];
    if (greetings.length) {
      notify.warning({
        title: 'Revisa a quién saludan las propuestas que se movieron.',
        detail: greetings.map(({ proposal, greeting }) => `«${proposal}» saluda a «${greeting}»`).join(' · '),
      });
    }
    emit('changed', result.data);
    return;
  }
  if (result.code === 'records_not_found' || result.code === 'records_changed') {
    // The linked set moved while the dialog was open; show the fresh plan.
    errorMessage.value = 'Los registros del proyecto cambiaron mientras confirmabas. Revisa el nuevo impacto.';
    mode.value = '';
    await loadPreview();
    return;
  }
  errorMessage.value = result.message;
}
</script>
