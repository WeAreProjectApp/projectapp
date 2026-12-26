<template>
  <BaseModal :model-value="true" kind="form-wide" title-id="requirement-used-editor-title" @update:model-value="emit('close')">
    <form class="flex h-dvh min-h-0 flex-col panel-portrait:h-auto panel-portrait:max-h-[90dvh]" data-testid="requirement-used-editor" @submit.prevent="submit">
      <header class="shrink-0 space-y-1 border-b border-border-muted px-4 py-4 panel-portrait:px-6">
        <h2 id="requirement-used-editor-title" class="text-lg font-semibold text-text-default">Datos que usa {{ requirement.id }}</h2>
        <p class="text-sm text-text-muted">Elige con qué se prueba. El dato sigue estando una sola vez, y en el caso se ve entero.</p>
      </header>
      <div class="min-h-0 flex-1 space-y-5 overflow-y-auto px-4 py-4 text-sm text-text-default panel-portrait:px-6">
        <p v-if="error" role="alert" class="text-danger-strong">{{ error }}</p>
        <p v-if="!levels.length">Todavía no hay datos generales, de categoría ni de sub-categoría. Agrégalos en su nivel y vuelve aquí.</p>
        <fieldset v-for="level in levels" :key="level.id" class="space-y-2" data-testid="requirement-used-level">
          <legend class="font-semibold">{{ level.name }}</legend>
          <BaseCheckbox v-for="entry in level.entries" :key="entry.id" :model-value="chosen.has(entry.id)" :data-testid="'requirement-used-' + entry.id" @update:model-value="toggle(entry.id, $event)">
            <span class="[overflow-wrap:anywhere]"><strong v-if="entry.label">{{ entry.label }}</strong> {{ plain(entry.value) }}<template v-if="entry.has_password"> · con contraseña</template></span>
          </BaseCheckbox>
        </fieldset>
      </div>
      <BaseModalActions>
        <BaseButton variant="ghost" @click="emit('close')">Cancelar</BaseButton>
        <BaseButton type="submit" :loading="saving" :disabled="!levels.length" disabled-reason="No hay datos para elegir." data-testid="requirement-used-save">Guardar</BaseButton>
      </BaseModalActions>
    </form>
  </BaseModal>
</template>

<script setup>
import { computed, ref } from 'vue';
import BaseButton from '~/components/base/BaseButton.vue';
import BaseCheckbox from '~/components/base/BaseCheckbox.vue';
import BaseModal from '~/components/base/BaseModal.vue';
import BaseModalActions from '~/components/base/BaseModalActions.vue';
import { normalizeApiError } from '~/stores/services/normalize_api_error';

const props = defineProps({
  requirement: { type: Object, required: true },
  outline: { type: Object, required: true },
  save: { type: Function, required: true },
});
const emit = defineEmits(['close', 'saved']);
const chosen = ref(new Set(props.requirement.uses.map((entry) => entry.id)));
const saving = ref(false);
const error = ref('');

/** Only what a client may read: an internal category has nothing to test with. */
const levels = computed(() => [
  { id: 'general', name: 'Datos generales', entries: props.outline.general },
  ...props.outline.dimensions.filter((axis) => axis.key && axis.client_visible !== false).flatMap((axis) => [
    { id: axis.key, name: axis.name, entries: axis.test_data },
    ...axis.subcategories.map((sub) => ({ id: `${axis.key}/${sub.key}`, name: `${axis.name} › ${sub.name}`, entries: sub.test_data })),
  ]),
].filter((level) => level.entries.length));
const plain = (value) => value.replace(/[`*]/g, '').split('\n')[0];

function toggle(id, on) {
  const next = new Set(chosen.value);
  if (on) next.add(id); else next.delete(id);
  chosen.value = next;
}

async function submit() {
  if (saving.value) return;
  saving.value = true;
  error.value = '';
  try {
    await props.save({
      if_match: props.outline.test_data_etag, request_id: globalThis.crypto.randomUUID(),
      changes: [{ req_id: props.requirement.id, mode: 'point', ids: [...chosen.value] }],
    });
    emit('saved');
  } catch (failure) {
    error.value = normalizeApiError(failure, 'No se pudo guardar. Vuelve a intentarlo.').message;
  } finally {
    saving.value = false;
  }
}
</script>
