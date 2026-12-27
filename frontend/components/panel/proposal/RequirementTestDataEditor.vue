<template>
  <BaseModal :model-value="true" kind="form-wide" :close-on-backdrop="false" title-id="requirement-data-editor-title" @update:model-value="close">
    <form class="flex h-dvh min-h-0 flex-col panel-portrait:h-auto panel-portrait:max-h-[90dvh]" data-testid="requirement-data-editor" @keydown.enter="keepWriting" @submit.prevent="submit(base)">
      <header class="shrink-0 space-y-1 border-b border-border-muted px-4 py-4 panel-portrait:px-6">
        <h2 id="requirement-data-editor-title" class="text-lg font-semibold text-text-default">Datos de prueba de {{ name }}</h2>
        <p class="text-sm text-text-muted">{{ hint }}</p>
      </header>

      <div class="min-h-0 flex-1 space-y-4 overflow-y-auto px-4 py-4 text-sm text-text-default panel-portrait:px-6">
        <BaseAlert v-if="live" variant="warning">El cliente ya ve este levantamiento. Verá estos cambios en cuanto los guardes.</BaseAlert>
        <div v-if="conflict || inUse || error" ref="notices" tabindex="-1" class="space-y-4 outline-none">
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
          <BaseAlert v-if="inUse" variant="warning" title="Hay casos que usan un dato que vas a quitar" data-testid="requirement-data-in-use">
            <ul class="my-2 list-disc space-y-1 pl-5">
              <li v-for="entry in inUse.preview.removed" :key="entry.id" class="[overflow-wrap:anywhere]"><strong>{{ entry.label || 'Sin nombre' }}</strong> · {{ entry.used_by.join(', ') }}</li>
            </ul>
            <BaseButton size="sm" variant="danger" :loading="saving" data-testid="requirement-data-remove-used" @click="submit(base, { confirm: true, preview_hash: inUse.preview_hash })">Quitar de todas formas</BaseButton>
          </BaseAlert>
          <p v-if="error" role="alert" class="text-danger-strong">{{ error }}</p>
        </div>
        <p v-if="!draft.length && entries.length" class="text-text-muted">Este nivel queda sin datos de prueba.</p>

        <fieldset v-for="(entry, index) in draft" :key="entry.key" class="min-w-0 space-y-3 rounded-xl border border-border-default p-3 sm:p-4"
          :class="{ 'mt-10': index && entry.apart }" data-testid="requirement-data-row">
          <legend class="px-1 text-xs text-text-muted">Dato {{ index + 1 }}</legend>
          <div class="grid gap-3 panel-landscape:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
            <BaseFormField label="Nombre" :for="entry.key + '-label'">
              <BaseInput :id="entry.key + '-label'" v-model="entry.label" maxlength="120" placeholder="Cuenta" />
            </BaseFormField>
            <BaseFormField label="Valor" :for="entry.key + '-value'" :hint="losesAsterisks(entry.value) ? LOST_ASTERISKS : ''">
              <BaseTextarea :id="entry.key + '-value'" v-model="entry.value" rows="2" maxlength="2000" placeholder="Ana Ruiz · `ana@example.test`" />
            </BaseFormField>
          </div>
          <BaseFormField v-if="entry.password !== null" label="Contraseña" :for="entry.key + '-password'" hint="Se guarda cifrada y no queda en el historial.">
            <BaseInput :id="entry.key + '-password'" v-model="entry.password" type="password" maxlength="300" autocomplete="new-password" />
          </BaseFormField>
          <p v-if="entry.withoutPassword" class="text-text-muted">La contraseña se quitará al guardar.</p>
          <div class="flex flex-wrap items-center gap-2">
            <BaseButton v-if="entry.password !== null || entry.withoutPassword" size="sm" variant="ghost" @click="entry.password = null; entry.withoutPassword = false">
              {{ entry.has_password ? 'Dejar la contraseña como estaba' : 'Sin contraseña' }}
            </BaseButton>
            <template v-else>
              <BaseButton size="sm" variant="secondary" @click="entry.password = ''">{{ entry.has_password ? 'Cambiar contraseña' : 'Agregar contraseña' }}</BaseButton>
              <BaseButton v-if="entry.has_password" size="sm" variant="ghost" @click="entry.withoutPassword = true">Quitar contraseña</BaseButton>
            </template>
            <BaseCheckbox v-if="index" v-model="entry.apart">Separar de los de arriba</BaseCheckbox>
            <span class="ml-auto flex items-center gap-1">
              <BaseActionButton action="move-up" :label="'Subir el dato ' + (index + 1)" :disabled="!index" disabled-reason="Ya es el primero." @click="move(index, -1)" />
              <BaseActionButton action="move-down" :label="'Bajar el dato ' + (index + 1)" :disabled="index === draft.length - 1" disabled-reason="Ya es el último." @click="move(index, 1)" />
              <BaseActionButton action="remove" :label="'Quitar el dato ' + (index + 1)" @click="draft.splice(index, 1)" />
            </span>
          </div>
        </fieldset>
        <BaseButton size="sm" variant="secondary" :disabled="draft.length >= LIMIT" :disabled-reason="`Cada nivel admite hasta ${LIMIT} datos.`"
          data-testid="requirement-data-add" @click="draft.push(row({}))">Agregar dato</BaseButton>
      </div>

      <RequirementUnsavedChanges v-if="leaving" @discard="emit('close')" @stay="stay" />
      <BaseModalActions>
        <BaseButton ref="cancel" variant="ghost" @click="close">Cancelar</BaseButton>
        <BaseButton type="submit" :loading="saving" data-testid="requirement-data-save">Guardar</BaseButton>
      </BaseModalActions>
    </form>
  </BaseModal>
</template>

<script setup>
import { computed, nextTick, ref } from 'vue';
import BaseActionButton from '~/components/base/BaseActionButton.vue';
import BaseAlert from '~/components/base/BaseAlert.vue';
import BaseButton from '~/components/base/BaseButton.vue';
import BaseCheckbox from '~/components/base/BaseCheckbox.vue';
import BaseFormField from '~/components/base/BaseFormField.vue';
import BaseInput from '~/components/base/BaseInput.vue';
import BaseModal from '~/components/base/BaseModal.vue';
import BaseModalActions from '~/components/base/BaseModalActions.vue';
import BaseTextarea from '~/components/base/BaseTextarea.vue';
import RequirementUnsavedChanges from '~/components/panel/proposal/RequirementUnsavedChanges.vue';
import RequirementText from '~/components/requirements/outline/RequirementText.vue';
import { normalizeApiError } from '~/stores/services/normalize_api_error';
import { keepWriting } from '~/utils/keepWriting';
import { losesAsterisks } from '~/utils/requirementOutline';

const LIMIT = 40;
const LOST_ASTERISKS = 'Los asteriscos sueltos no se ven ni se copian. Escribe ese valor entre comillas invertidas: `Clave*2026*`.';

const props = defineProps({
  /** Level that is edited: { general }, { category, subcategory? } or { req_id }. */
  target: { type: Object, required: true },
  name: { type: String, required: true },
  entries: { type: Array, required: true },
  etag: { type: String, required: true },
  /** The client already reads this discovery. */
  live: Boolean,
  /** The level belongs to every phase of the project. */
  sharedCatalog: Boolean,
  save: { type: Function, required: true },
  /** Brings the current state of this level after somebody else changed it. */
  reload: { type: Function, required: true },
});
const emit = defineEmits(['close', 'saved']);

let rows = 0;
/** A draft of one datum. The password is never here: only whether there is one. */
function row({ id = null, label = '', value = '', has_password = false }, apart = false) {
  rows += 1;
  return { key: `datum-${rows}`, id, label, value, has_password, apart, password: null, withoutPassword: false };
}
const toDraft = (entries) => entries.map((entry, index) => row(entry, index > 0 && entry.group !== entries[index - 1].group));

const draft = ref(toDraft(props.entries));
const saving = ref(false);
const leaving = ref(false);
const cancel = ref(null);
const notices = ref(null);
const error = ref('');
/** Fingerprint of the state that the draft started from. */
const base = ref(props.etag);
const conflict = ref(null);
/** Data that other cases use and this draft removes. The server asks before letting them go. */
const inUse = ref(null);
let attempt = { body: '', id: '' };

const payload = computed(() => {
  let group = 1;
  return draft.value.map((entry, index) => {
    if (index && entry.apart) group += 1;
    return {
      ...(entry.id ? { id: entry.id } : {}), group, label: entry.label, value: entry.value,
      ...(entry.withoutPassword ? { password: '' } : entry.password ? { password: entry.password } : {}),
    };
  });
});
let original = JSON.stringify(payload.value);
const hint = computed(() => [
  props.target.req_id ? 'Sólo los usa este caso.' : 'Escríbelos una sola vez: los casos de este nivel los heredan.',
  props.sharedCatalog && !props.target.req_id ? 'Este nivel lo comparten todas las fases del proyecto.' : '',
].filter(Boolean).join(' '));

function move(index, step) {
  draft.value.splice(index + step, 0, draft.value.splice(index, 1)[0]);
}

function close() {
  if (JSON.stringify(payload.value) === original) emit('close');
  else leaving.value = true;
}

/** The notice leaves with its focus, so it goes back to the button that asked. */
async function stay() {
  leaving.value = false;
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
  inUse.value = null;
  // Retrying the same write after a lost answer must not count as another one.
  const body = JSON.stringify(change);
  if (attempt.body !== body) attempt = { body, id: globalThis.crypto.randomUUID() };
  try {
    await props.save({ ...change, request_id: attempt.id });
    emit('saved');
  } catch (failure) {
    if (failure.response?.data?.code === 'cases_confirmation_required') {
      inUse.value = failure.response.data;
      return;
    }
    error.value = normalizeApiError(failure, 'No se pudieron guardar los datos. Vuelve a intentarlo.').message;
    if (failure.response?.data?.code === 'stale_test_data') await showCurrent();
  } finally {
    saving.value = false;
    // Whoever saves is at the bottom of the list. What the server answered is above it.
    await nextTick();
    notices.value?.focus();
  }
}
</script>
