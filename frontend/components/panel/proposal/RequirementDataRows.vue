<template>
  <div class="min-w-0 space-y-4">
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
      data-testid="requirement-data-add" @click="draft.push(row())">Agregar dato</BaseButton>
  </div>
</template>

<script setup>
/** The data of one level, one below the other. Whoever uses it keeps the draft. */
import BaseActionButton from '~/components/base/BaseActionButton.vue';
import BaseButton from '~/components/base/BaseButton.vue';
import BaseCheckbox from '~/components/base/BaseCheckbox.vue';
import BaseFormField from '~/components/base/BaseFormField.vue';
import BaseInput from '~/components/base/BaseInput.vue';
import BaseTextarea from '~/components/base/BaseTextarea.vue';
import { losesAsterisks } from '~/utils/requirementOutline';

const LIMIT = 40;
const LOST_ASTERISKS = 'Los asteriscos sueltos no se ven ni se copian. Escribe ese valor entre comillas invertidas: `Clave*2026*`.';

const props = defineProps({
  draft: { type: Array, required: true },
  /** Makes an empty row of the same draft. */
  row: { type: Function, required: true },
});

function move(index, step) {
  props.draft.splice(index + step, 0, props.draft.splice(index, 1)[0]);
}
</script>
