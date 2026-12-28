<script setup>
import { computed, ref } from 'vue'
import { normalize } from '~/utils/requirementFilters'
import { isApart } from '~/utils/requirementOutline'
import { formatDateTime } from '~/utils/formatDate'
import BaseButton from '~/components/base/BaseButton.vue'
import RequirementDataMove from './RequirementDataMove.vue'

const props = defineProps({ catalog: { type: Object, required: true }, pending: Boolean, preview: Object })
const emit = defineEmits(['save', 'confirm', 'cancel'])
const editing = ref(null)
const aliases = ref('')
const dragging = ref(null)
const merge = ref(null)
const axes = computed(() => props.catalog.categories)
/** What a previous client left does not count: whoever starts now has no category yet. */
const starting = computed(() => axes.value.every(axis => isApart(axis.key)))
function edit(item, parent, name = '') {
  merge.value = null
  editing.value = {
    ...(parent ? { category: parent.key } : { selection: 'multiple', client_visible: true, required: false, derive_from: '' }),
    name, key: '', ...(item || {}),
  }
  aliases.value = (item?.aliases || []).join(', ')
}
function save() {
  const { id, count, subcategories, ...entry } = editing.value
  entry.aliases = aliases.value.split(',').map(s => s.trim()).filter(Boolean)
  entry.key ||= normalize(entry.name).replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')
  emit('save', { action: 'upsert', entries: [entry] })
  editing.value = null
}
function reorder(parent, from, to) {
  const list = [...(parent?.subcategories || axes.value)]
  if (to < 0 || to >= list.length || from === to) return
  list.splice(to, 0, list.splice(from, 1)[0])
  emit('save', { action: 'upsert', entries: list.map(({ key }, order) => ({
    key, order, ...(parent ? { category: parent.key } : {}),
  })) })
}
function drop(parent, i) {
  if (dragging.value?.key === parent?.key) reorder(parent, dragging.value.index, i)
  dragging.value = null
}
function startMerge(parent, item) {
  editing.value = null
  merge.value = { parent, item, into: '' }
}
const reach = d => d.general ? 'generales' : 'de ' + [d.category, d.subcategory].filter(Boolean).join(' › ')
const DATA_EVENTS = {
  test_data: d => `Datos de prueba ${reach(d)}: ${d.added} agregados, ${d.updated} cambiados, ${d.removed} quitados`,
  password: d => `${d.person} vio una contraseña de los datos de prueba ${reach(d)}`,
}
defineExpose({ edit })
</script>

<template>
  <section class="space-y-3" aria-label="Catálogo de requerimientos">
    <div class="flex flex-wrap items-center gap-2">
      <BaseButton size="sm" @click="edit()">Nueva categoría</BaseButton>
      <BaseButton v-if="starting" size="sm" variant="secondary" @click="emit('save', { action: 'seed', template: 'default' })">Usar plantilla global</BaseButton>
    </div>
    <aside v-if="preview" role="status" class="space-y-2 rounded-lg border border-border-default bg-surface p-3">
      <h4 class="font-semibold">Revisar antes de aplicar</h4>
      <p v-if="preview.from">{{ preview.from.name }} → {{ preview.into.name }} · {{ preview.assignments }} asignaciones. Se archivará el origen.</p>
      <p v-if="preview.published_cases">El cliente ya ve {{ preview.published_cases === 1 ? '1 de esos casos: cambia' : `${preview.published_cases} de esos casos: cambian` }} de grupo para él al confirmar.</p>
      <RequirementDataMove v-if="preview.test_data" :move="preview.test_data" :live="preview.client_reads_target" />
      <ul v-if="preview.archive" class="list-inside list-disc">
        <li v-for="item in preview.archive" :key="item.category ? item.category + '/' + item.key : item.key">
          {{ item.category ? item.category + ' › ' : '' }}{{ item.key }} · Se conservarán {{ item.assignments }} asignaciones.
        </li>
      </ul>
      <p v-else-if="!preview.from">{{ preview.join(' · ') }}</p>
      <BaseButton size="sm" :loading="pending" @click="emit('confirm')">Confirmar</BaseButton>
      <BaseButton size="sm" variant="ghost" @click="emit('cancel')">Cancelar</BaseButton>
    </aside>
    <form v-if="editing" class="grid gap-3 rounded-lg border border-border-default bg-surface p-3 sm:grid-cols-2" @submit.prevent="save">
      <label>Nombre<input v-model.trim="editing.name" maxlength="120" required></label>
      <label>Clave<input v-model="editing.key" pattern="[a-z0-9][a-z0-9_-]{0,79}" :disabled="!!editing.id" placeholder="Automática"></label>
      <label>Nombre en español<input v-model.trim="editing.name_es" maxlength="120"></label>
      <label>Nombre en inglés<input v-model.trim="editing.name_en" maxlength="120"></label>
      <label>Alias separados por coma<input v-model="aliases"></label>
      <label class="sm:col-span-2">Descripción<textarea v-model.trim="editing.description" rows="2" maxlength="1000" /></label>
      <template v-if="!editing.category">
        <label>Selección<select v-model="editing.selection"><option value="multiple">Múltiple</option><option value="single">Única</option></select></label>
        <label>Sugerencias<select v-model="editing.derive_from"><option value="">Desactivadas</option><option value="role_labels">Etiquetas de rol</option><option value="module_labels">Módulos del levantamiento</option><option value="scope_items">Referencias de alcance</option></select></label>
        <label><input v-model="editing.required" type="checkbox"> Obligatoria</label>
        <label><input v-model="editing.client_visible" type="checkbox"> Visible para el cliente</label>
      </template>
      <div class="flex gap-2 sm:col-span-2">
        <BaseButton type="submit" size="sm" :loading="pending">Guardar</BaseButton>
        <BaseButton type="button" size="sm" variant="ghost" @click="editing = null">Cancelar</BaseButton>
      </div>
    </form>
    <div v-if="merge" class="flex flex-wrap items-center gap-2">
      <label>Fusionar {{ merge.item.name }} con
        <select v-model="merge.into">
          <option value="">Elige destino</option>
          <option v-for="sub in merge.parent.subcategories.filter(s => !s.archived && s.id !== merge.item.id)" :key="sub.key" :value="sub.key">{{ sub.name }}</option>
        </select>
      </label>
      <BaseButton size="sm" :disabled="!merge.into" @click="emit('save', { action: 'merge', category: merge.parent.key, from: merge.item.key, into: merge.into }); merge = null">Vista previa</BaseButton>
    </div>
    <div v-for="(axis, index) in axes" :key="axis.id" class="rounded-xl border border-border-default bg-surface">
      <template v-for="level in [null, axis]" :key="level?.key || 'root'">
        <div v-for="(item, offset) in (level ? level.subcategories : [axis])" :key="item.key"
          class="flex flex-wrap items-center gap-2 px-3 py-2" :class="level ? 'ml-4 border-t border-border-default' : 'font-semibold'"
          draggable="true" @dragstart="dragging = { key: level?.key, index: level ? offset : index }"
          @dragover.prevent @drop.prevent="drop(level, level ? offset : index)">
          <span class="cursor-grab" aria-hidden="true">⠿</span>
          <span class="min-w-0 flex-1 break-words">{{ item.name }} · {{ item.count }} {{ item.archived ? '· Archivada' : '' }} {{ item.client_visible === false ? '· Interna' : '' }}</span>
          <button v-for="step in [-1, 1]" :key="step" type="button" :aria-label="(step < 0 ? 'Subir ' : 'Bajar ') + item.name" @click="reorder(level, level ? offset : index, (level ? offset : index) + step)">{{ step < 0 ? '↑' : '↓' }}</button>
          <button type="button" :aria-label="'Editar ' + item.name" @click="edit(item, level)">Editar</button>
          <button v-if="!level || !level.archived" type="button" @click="emit('save', { action: 'upsert', entries: [{ key: item.key, ...(level ? { category: level.key } : {}), archived: !item.archived }] })">{{ item.archived ? 'Restaurar' : 'Archivar' }}</button>
          <button v-if="!level && !item.archived" type="button" @click="edit(null, axis)">+ Subcategoría</button>
          <button v-if="level && !item.archived && !level.archived" type="button" @click="startMerge(level, item)">Fusionar</button>
        </div>
      </template>
    </div>
    <details v-if="catalog.history?.length"><summary>Historial reciente</summary>
      <p v-for="event in catalog.history" :key="event.id">{{ formatDateTime(event.created_at) }} · <template v-if="DATA_EVENTS[event.action]">{{ DATA_EVENTS[event.action](event.detail) }}</template><template v-else>{{ event.action }} · {{ event.detail.req_id || event.detail.delivery_requirement_id }} {{ event.detail.subcategory }}</template></p>
    </details>
  </section>
</template>

<style scoped>
input:not([type=checkbox]), select, textarea { display:block; width:100%; max-width:100%; background:transparent; padding:.45rem; border:1px solid currentColor; border-radius:.5rem }
button { padding:.35rem; text-decoration: underline; font-size:.875rem }
</style>
