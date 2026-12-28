<template>
  <BaseModal :model-value="true" kind="form-wide" :close-on-backdrop="false" title-id="requirement-used-editor-title" @update:model-value="close">
    <form class="flex h-dvh min-h-0 flex-col panel-portrait:h-auto panel-portrait:max-h-[90dvh]" data-testid="requirement-used-editor" @keydown.enter="keepWriting" @submit.prevent="submit">
      <header class="shrink-0 space-y-1 border-b border-border-muted px-4 py-4 panel-portrait:px-6">
        <h2 id="requirement-used-editor-title" class="text-lg font-semibold text-text-default">Datos que usa {{ requirement.id }}</h2>
        <p class="text-sm text-text-muted">Elige con qué se prueba. El dato sigue estando una sola vez, y en el caso se ve entero.</p>
      </header>
      <div class="min-h-0 flex-1 space-y-5 overflow-y-auto px-4 py-4 text-sm text-text-default panel-portrait:px-6">
        <BaseAlert v-if="changed" ref="notice" tabindex="-1" variant="warning" title="Alguien cambió los datos mientras elegías" data-testid="requirement-used-changed">
          Esto es lo que hay ahora. Lo que habías marcado sigue marcado<template v-if="gone.length">, menos lo que ya no está: <strong>{{ gone.join(', ') }}</strong></template>. Revísalo y guarda.
        </BaseAlert>
        <p v-if="error" role="alert" class="text-danger-strong">{{ error }}</p>
        <p v-if="!levels.length">Todavía no hay datos generales, de categoría ni de sub-categoría. Agrégalos en su nivel y vuelve aquí.</p>
        <BaseFormField v-if="long" label="Buscar" :for="id">
          <BaseInput :id="id" v-model="search" type="search" placeholder="Nombre, correo o nivel" data-testid="requirement-used-search" />
        </BaseFormField>
        <p v-if="levels.length && !found.length" role="status" class="text-text-muted">Ningún dato coincide. Prueba con otra palabra.</p>
        <fieldset v-for="level in found" :key="level.id" class="space-y-2" data-testid="requirement-used-level">
          <legend class="font-semibold">{{ level.name }}</legend>
          <!-- It is already chosen, and here it can only be taken away. -->
          <p v-if="level.hidden" data-testid="requirement-used-hidden"><BaseBadge variant="warning" textPolicy="wrap">El cliente no lo ve</BaseBadge></p>
          <!-- One in each row: side by side, nobody could tell which box is of which datum. -->
          <div v-for="entry in level.entries" :key="entry.id">
            <BaseCheckbox :model-value="chosen.has(entry.id)" :data-testid="'requirement-used-' + entry.id" @update:model-value="toggle(entry.id, $event)">
              <span class="[overflow-wrap:anywhere]"><strong v-if="entry.label">{{ entry.label }}</strong> {{ plain(entry.value) }}<template v-if="entry.has_password"> · con contraseña</template></span>
            </BaseCheckbox>
          </div>
        </fieldset>
      </div>
      <RequirementUnsavedChanges v-if="leaving" @discard="emit('close')" @stay="stay" />
      <BaseModalActions>
        <BaseButton ref="cancel" variant="ghost" @click="close">Cancelar</BaseButton>
        <BaseButton type="submit" :loading="saving" :disabled="!levels.length" disabled-reason="No hay datos para elegir." data-testid="requirement-used-save">Guardar</BaseButton>
      </BaseModalActions>
    </form>
  </BaseModal>
</template>

<script setup>
import { computed, nextTick, ref, useId } from 'vue';
import BaseAlert from '~/components/base/BaseAlert.vue';
import BaseBadge from '~/components/base/BaseBadge.vue';
import BaseButton from '~/components/base/BaseButton.vue';
import BaseCheckbox from '~/components/base/BaseCheckbox.vue';
import BaseFormField from '~/components/base/BaseFormField.vue';
import BaseInput from '~/components/base/BaseInput.vue';
import BaseModal from '~/components/base/BaseModal.vue';
import BaseModalActions from '~/components/base/BaseModalActions.vue';
import RequirementUnsavedChanges from '~/components/panel/proposal/RequirementUnsavedChanges.vue';
import { normalizeApiError } from '~/stores/services/normalize_api_error';
import { keepWriting } from '~/utils/keepWriting';
import { matcher, upperLevels } from '~/utils/requirementOutline';

/** With more data than these, reading them all to find one is too much. */
const SEARCH_AFTER = 8;
const props = defineProps({
  requirement: { type: Object, required: true },
  outline: { type: Object, required: true },
  save: { type: Function, required: true },
  /** Brings into the outline whatever somebody else changed. */
  reload: { type: Function, required: true },
});
const emit = defineEmits(['close', 'saved']);
const start = props.requirement.uses.map((entry) => entry.id);
const chosen = ref(new Set(start));
const leaving = ref(false);
const cancel = ref(null);
/** Somebody changed the data meanwhile, and the names of what was chosen and is not there any more. */
const changed = ref(false);
const gone = ref([]);
const notice = ref(null);
const saving = ref(false);
const error = ref('');
const search = ref('');
const id = useId();

const levels = computed(() => upperLevels(props.outline, start));
const long = computed(() => levels.value.reduce((total, level) => total + level.entries.length, 0) > SEARCH_AFTER);
/** What is chosen stays in sight, so nobody loses a mark while searching. */
const found = computed(() => {
  const matches = matcher(search.value);
  return levels.value.map((level) => ({ ...level, entries: level.entries.filter(
    (entry) => chosen.value.has(entry.id) || matches(`${level.name} ${entry.label} ${entry.value}`),
  ) })).filter((level) => level.entries.length);
});
const plain = (value) => value.replace(/[`*]/g, '').split('\n')[0];

function toggle(id, on) {
  const next = new Set(chosen.value);
  if (on) next.add(id); else next.delete(id);
  chosen.value = next;
}

function close() {
  if (chosen.value.size === start.length && start.every((entry) => chosen.value.has(entry))) emit('close');
  else leaving.value = true;
}

async function stay() {
  leaving.value = false;
  await nextTick();
  cancel.value?.$el.focus();
}

/** Show what there is now and keep every mark that still means something. */
async function takeWhatIsNow() {
  const names = new Map(levels.value.flatMap((level) => level.entries.map((entry) => [entry.id, entry.label || plain(entry.value)])));
  await props.reload();
  await nextTick();
  const there = new Set(levels.value.flatMap((level) => level.entries.map((entry) => entry.id)));
  gone.value = [...chosen.value].filter((entry) => !there.has(entry)).map((entry) => names.get(entry) || 'un dato');
  chosen.value = new Set([...chosen.value].filter((entry) => there.has(entry)));
  changed.value = true;
  await nextTick();
  notice.value?.$el.focus();
}

async function submit() {
  if (saving.value) return;
  saving.value = true;
  error.value = '';
  leaving.value = changed.value = false;
  try {
    await props.save({
      if_match: props.outline.test_data_etag, request_id: globalThis.crypto.randomUUID(),
      changes: [{ req_id: props.requirement.id, mode: 'point', ids: [...chosen.value] }],
    });
    emit('saved');
  } catch (failure) {
    const { message, code } = normalizeApiError(failure, 'No se pudo guardar. Vuelve a intentarlo.');
    try {
      if (code !== 'stale_test_data') throw failure;
      await takeWhatIsNow();
    } catch { error.value = message; }
  } finally {
    saving.value = false;
  }
}
</script>
