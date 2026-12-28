<template>
  <BaseModal :model-value="true" kind="form-wide" :close-on-backdrop="false" title-id="requirement-data-editor-title" @update:model-value="close">
    <form class="flex h-dvh min-h-0 flex-col panel-portrait:h-auto panel-portrait:max-h-[90dvh]" data-testid="requirement-data-editor" @keydown.enter="keepWriting" @submit.prevent="submit(base)">
      <header class="shrink-0 space-y-1 border-b border-border-muted px-4 py-4 panel-portrait:px-6">
        <h2 id="requirement-data-editor-title" class="text-lg font-semibold text-text-default">Datos de prueba de {{ name }}</h2>
        <p class="text-sm text-text-muted">{{ hint }}</p>
      </header>

      <div class="min-h-0 flex-1 space-y-4 overflow-y-auto px-4 py-4 text-sm text-text-default panel-portrait:px-6">
        <BaseAlert v-if="live" variant="warning" data-testid="requirement-data-live">{{ live }}</BaseAlert>
        <div v-if="conflict || error" ref="notices" tabindex="-1" class="space-y-4 outline-none">
          <BaseAlert v-if="conflict" variant="warning" title="Alguien cambió los datos de prueba mientras editabas" data-testid="requirement-data-conflict">
            <p>Tu borrador sigue aquí. {{ conflict.entries.length ? 'Este nivel está así ahora:' : 'Quitó todos los de este nivel.' }}</p>
            <ul v-if="conflict.entries.length" class="my-2 list-disc space-y-1 pl-5">
              <li v-for="entry in conflict.entries" :key="entry.id" class="[overflow-wrap:anywhere]">
                <strong v-if="entry.label">{{ entry.label }}</strong> <span v-if="entry.has_password">· con contraseña</span>
                <RequirementText v-if="entry.value" :source="entry.value" />
              </li>
            </ul>
            <div class="mt-2 flex flex-wrap gap-2">
              <BaseButton size="sm" :loading="saving" data-testid="requirement-data-overwrite" @click="submit(conflict.etag)">Guardar mi borrador</BaseButton>
              <BaseButton size="sm" variant="secondary" data-testid="requirement-data-take-current" @click="takeCurrent">Usar lo que hay ahora</BaseButton>
            </div>
          </BaseAlert>
          <p v-if="error" role="alert" class="text-danger-strong">{{ error }}</p>
        </div>
        <p v-if="!draft.length && entries.length" class="text-text-muted">Este nivel queda sin datos de prueba.</p>

        <RequirementDataRows :draft="draft" :row="row" />
      </div>

      <RequirementUnsavedChanges v-if="leaving" @discard="emit('close')" @stay="stay" />
      <RequirementReach v-else-if="asked" :answer="asked" :saving="saving" :confirm-text="asked.preview.removed || asked.preview.apart_removed ? 'Quitar de todas formas' : undefined" @confirm="submit(asked.etag, $event)" @stay="stay" />
      <BaseModalActions>
        <BaseButton ref="cancel" variant="ghost" @click="close">Cancelar</BaseButton>
        <BaseButton type="submit" :loading="saving" data-testid="requirement-data-save">Guardar</BaseButton>
      </BaseModalActions>
    </form>
  </BaseModal>
</template>

<script setup>
import { computed, nextTick, ref } from 'vue';
import BaseAlert from '~/components/base/BaseAlert.vue';
import BaseButton from '~/components/base/BaseButton.vue';
import BaseModal from '~/components/base/BaseModal.vue';
import BaseModalActions from '~/components/base/BaseModalActions.vue';
import RequirementDataRows from '~/components/panel/proposal/RequirementDataRows.vue';
import RequirementReach from '~/components/panel/proposal/RequirementReach.vue';
import RequirementUnsavedChanges from '~/components/panel/proposal/RequirementUnsavedChanges.vue';
import RequirementText from '~/components/requirements/outline/RequirementText.vue';
import { useRequirementDataDraft } from '~/composables/useRequirementDataDraft';
import { normalizeApiError } from '~/stores/services/normalize_api_error';
import { keepWriting } from '~/utils/keepWriting';

const props = defineProps({
  /** Level that is edited: { general }, { category, subcategory? } or { req_id }. */
  target: { type: Object, required: true },
  name: { type: String, required: true },
  entries: { type: Array, required: true },
  etag: { type: String, required: true },
  /** Who already reads these data, in words. Empty when nobody does. */
  live: { type: String, default: '' },
  /** The level belongs to every phase of the project. */
  sharedCatalog: Boolean,
  save: { type: Function, required: true },
  /** Brings the current state of this level after somebody else changed it. */
  reload: { type: Function, required: true },
});
const emit = defineEmits(['close', 'saved']);

const { draft, payload, row, toDraft } = useRequirementDataDraft(props.entries);
const saving = ref(false);
const leaving = ref(false);
const cancel = ref(null);
const notices = ref(null);
const error = ref('');
/** Fingerprint of the state that the draft started from. */
const base = ref(props.etag);
const conflict = ref(null);
/** What the server asks before saving: the client already reads this case, or others use a datum that leaves. */
const asked = ref(null);
let attempt = { body: '', id: '' };

let original = JSON.stringify(payload.value);
const hint = computed(() => [
  props.target.req_id ? 'Sólo los usa este caso.' : 'Escríbelos una sola vez: los casos de este nivel los heredan.',
  props.sharedCatalog && !props.target.req_id ? 'Este nivel lo comparten todas las fases del proyecto.' : '',
].filter(Boolean).join(' '));

function close() {
  if (JSON.stringify(payload.value) === original) emit('close');
  else leaving.value = true;
}

/** The notice leaves with its focus, so it goes back to the button that asked. */
async function stay() {
  leaving.value = false;
  asked.value = null;
  await nextTick();
  cancel.value?.$el.focus();
}

function takeCurrent() {
  draft.value = toDraft(conflict.value.entries);
  base.value = conflict.value.etag;
  conflict.value = null;
  leaving.value = false;
  original = JSON.stringify(payload.value);
}

async function showCurrent() {
  try {
    conflict.value = await props.reload();
    error.value = '';
  } catch { /* The message of the conflict stays, and the draft too. */ }
}

async function submit(etag, confirmation = {}) {
  if (saving.value) return;
  saving.value = true;
  error.value = '';
  leaving.value = false;
  // A datum that somebody else removed comes back as a new one.
  const known = conflict.value && new Set(conflict.value.entries.map((entry) => entry.id));
  const entries = payload.value.map(({ id, ...rest }) => (id && (!known || known.has(id)) ? { id, ...rest } : rest));
  const change = { if_match: etag, changes: [{ ...props.target, mode: 'replace', entries }], ...confirmation };
  // Retrying the same write after a lost answer must not count as another one.
  const body = JSON.stringify(change);
  if (attempt.body !== body) attempt = { body, id: globalThis.crypto.randomUUID() };
  try {
    await props.save({ ...change, request_id: attempt.id });
    emit('saved');
  } catch (failure) {
    asked.value = failure.response?.data?.code === 'cases_confirmation_required' ? { ...failure.response.data, etag } : null;
    if (asked.value) return;
    error.value = normalizeApiError(failure, 'No se pudieron guardar los datos. Vuelve a intentarlo.').message;
    if (failure.response?.data?.code === 'stale_test_data') await showCurrent();
  } finally {
    saving.value = false;
    // Whoever saves is at the bottom of the list. What the server answered is above it.
    await nextTick();
    if (!asked.value) notices.value?.focus();
  }
}
</script>
