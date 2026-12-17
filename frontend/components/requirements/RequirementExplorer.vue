<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { readRequirementFilters, requirementUrl, stateLabels } from '~/utils/requirementFilters'
import BaseActionButton from '~/components/base/BaseActionButton.vue'
import BaseButton from '~/components/base/BaseButton.vue'
import RequirementCatalog from './RequirementCatalog.vue'
import RequirementHighlight from './RequirementHighlight.vue'
import RequirementPicker from './RequirementPicker.vue'

const props = defineProps({
  request: { type: Function, required: true }, scope: { type: String, required: true },
  admin: Boolean, discovery: Boolean, version: { type: Number, default: 0 },
})
const emit = defineEmits(['review', 'browse', 'changed'])
const route = useRoute() || { query: {} }
const router = useRouter()
const filters = ref(readRequirementFilters(route.query))
const search = ref(filters.value.text)
const lastQuery = ref(null)
const catalog = ref(null)
const catalogView = ref(null)
const editor = ref(null)
const preview = ref(null)
const clientPreview = ref(false)
const selected = ref([])
const proposed = ref([])
const pending = ref(false)
const error = ref('')
const notice = ref('')
const ready = ref(false)
const axis = ref('')
const assignAxis = ref('')
const assignKeys = ref([])
const expanded = reactive({})
let sequence = 0
let timer
const field = computed(() => props.discovery ? 'req_id' : 'delivery_requirement_id')
const editing = computed(() => props.admin && !clientPreview.value)
// The two tree shapes are incompatible. Keep the selectors available during
// a transition, but only render rows produced by the current, authorized query.
const queryKey = computed(() => JSON.stringify({ ...filters.value, client_preview: clientPreview.value }))
const result = computed(() => lastQuery.value?.key === queryKey.value ? lastQuery.value.data : null)
const facets = computed(() => lastQuery.value?.clientPreview === clientPreview.value ? lastQuery.value.data.facets : {})
const axes = computed(() => facets.value.categories || [])
const assignable = computed(() => catalog.value?.categories.filter(a => !a.archived) || [])
const category = computed(() => assignable.value.find(a => a.key === assignAxis.value))
const activeAxis = computed(() => axes.value.find(a => a.key === axis.value))
const currentSubs = computed(() => filters.value.subcategories.filter(p => p.category === axis.value).map(p => p.subcategory))
const rows = computed(() => new Map((result.value?.requirements || []).map(r => [r.id, r])))
const grouped = computed(() => filters.value.group_by !== 'stage')
const filtering = computed(() => chips.value.length > 0 || grouped.value || !!selected.value.length || showList.value)
const showList = ref(props.discovery)
const groups = computed(() => {
  const tree = result.value?.tree || []
  if (!grouped.value) return tree.map(s => ({ ...s, name: s.phase + ' · ' + s.name, phases: [{ ...s, name: '' }] }))
  return tree[0]?.children || []
})
const label = pair => {
  const parent = axes.value.find(a => a.key === pair.category)
  return (parent?.name || pair.category) + ' › ' + (parent?.subcategories.find(s => s.key === pair.subcategory)?.name || pair.subcategory)
}
const chips = computed(() => {
  const f = filters.value
  const values = f.subcategories.map((pair, i) => ({ text: label(pair), clear: () => f.subcategories.splice(i, 1) }))
  f.status.forEach((key, i) => values.push({ text: stateLabels[key], clear: () => f.status.splice(i, 1) }))
  for (const dim of ['phase_id', 'stage_id']) {
    if (f[dim]) values.push({ text: facets.value[dim]?.find(o => o.id === f[dim])?.name || String(f[dim]), clear: () => { f[dim] = undefined } })
  }
  if (f.text) values.push({ text: f.text, clear: () => { search.value = ''; f.text = '' } })
  if (f.uncategorized) values.push({ text: 'Sin categoría', clear: () => { f.uncategorized = false } })
  return values
})
function setSubs(keys) {
  filters.value.subcategories = [...filters.value.subcategories.filter(p => p.category !== axis.value),
    ...keys.map(subcategory => ({ category: axis.value, subcategory }))]
}
function reset() {
  search.value = ''
  filters.value = readRequirementFilters({ ver: filters.value.group_by })
}
function message(e) {
  return e.response?.data?.detail || e.response?.data?.code || 'No se pudo actualizar. Vuelve a intentarlo.'
}
async function refresh() {
  const id = ++sequence
  error.value = ''
  try {
    const key = queryKey.value
    const response = await props.request('query', JSON.parse(key))
    if (id !== sequence || key !== queryKey.value || !response?.facets) return
    lastQuery.value = { key, data: response, clientPreview: clientPreview.value }
    if (!activeAxis.value) axis.value = grouped.value ? filters.value.group_by.replace(/^category:/, '') : axes.value[0]?.key
  } catch (e) {
    if (id === sequence) error.value = message(e)
  }
}
async function load() {
  await refresh()
  if (!props.admin) return
  try {
    const data = await props.request('catalog', {})
    if (!data?.categories) return
    catalog.value = data
    proposed.value = (await props.request('suggest', {})).assignments
  } catch (e) { error.value = message(e) }
}
function confirmCatalog() {
  const current = preview.value
  if (!current || !editing.value) return
  save({ ...current.request, confirm: true, preview_hash: current.preview_hash })
}
async function save(values) {
  if (pending.value || !catalog.value) return
  pending.value = true
  error.value = ''
  notice.value = ''
  try {
    const response = await props.request(values.action === 'assign' ? 'assign' : 'manage', {
      ...values, request_id: globalThis.crypto.randomUUID(), if_match: catalog.value.categories_etag,
      ...(!props.discovery ? { expected_version: props.version } : {}),
    })
    if (response.requires_confirmation) {
      preview.value = { ...response, request: values }
      return
    }
    preview.value = null
    selected.value = []
    assignKeys.value = []
    await load()
    notice.value = 'Clasificación guardada.'
    emit('changed')
  } catch (e) { error.value = message(e) }
  finally { pending.value = false }
}
function apply(mode) {
  const categories = assignKeys.value.map(subcategory => ({ category: assignAxis.value, subcategory }))
  save({ action: 'assign', assignments: selected.value.map(pk => ({ [field.value]: pk, mode, categories })) })
}
function accept(assignments) {
  save({ action: 'assign', assignments, accept_suggestions: true, confirm: true })
}
async function createSub(name) {
  catalogView.value.open = true
  editor.value.edit(null, category.value, name)
  await nextTick()
  catalogView.value.querySelector('form input')?.focus()
}
const progress = node => Object.entries(node.progress || {}).map(([key, n]) => stateLabels[key] + ' ' + n).join(' · ')
const nodeId = node => filters.value.group_by + '/' + (node.key ?? '-')
function toggle(id, value) {
  expanded[id] = value
  try { sessionStorage.setItem('classification/' + props.scope, JSON.stringify(expanded)) } catch { /* Storage optional. */ }
}
function entries(keys) {
  return keys.map(id => rows.value.get(id)).filter(Boolean)
}
function other(row, node) {
  return row.categories.filter(pair => pair.category === filters.value.group_by.replace(/^category:/, '') && pair.subcategory !== node.key)
}
function pickGroup() {
  axis.value = grouped.value ? filters.value.group_by.replace(/^category:/, '') : axes.value[0]?.key
  showList.value = props.discovery
}
onMounted(() => {
  try { Object.assign(expanded, JSON.parse(sessionStorage.getItem('classification/' + props.scope) || '{}')) } catch { /* Optional. */ }
  ready.value = true
  load()
})
watch(search, value => {
  clearTimeout(timer)
  timer = setTimeout(() => { filters.value.text = value }, 250)
})
watch(() => JSON.stringify({ ...filters.value, page: 1 }), () => { filters.value.page = 1 }, { flush: 'sync' })
watch(filters, () => {
  if (!ready.value) return
  router.replace({ query: requirementUrl(route.query, filters.value), hash: route.hash })
}, { deep: true })
watch(queryKey, () => { if (ready.value) refresh() })
watch(() => route.query, next => {
  const incoming = readRequirementFilters(next)
  if (JSON.stringify(incoming) !== JSON.stringify(filters.value)) {
    filters.value = incoming
    search.value = incoming.text
  }
})
watch(filtering, value => emit('browse', value), { immediate: true })
watch(() => props.version, load)
watch(clientPreview, () => { selected.value = []; reset(); filters.value.group_by = 'stage' }, { flush: 'sync' })
watch(assignAxis, () => { assignKeys.value = [] })
onBeforeUnmount(() => { sequence++; clearTimeout(timer) })
</script>

<template>
  <section class="min-w-0 space-y-4 rounded-2xl border border-border-default bg-surface-raised p-3 text-sm text-text-default sm:p-5" aria-label="Explorar requerimientos" data-testid="requirement-explorer">
    <header class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h3 class="text-base font-semibold">Requerimientos</h3>
        <p v-if="result" role="status" class="text-text-muted">{{ result.count }} resultados · {{ progress(result) }}</p>
        <p v-else-if="ready && !error" role="status" class="text-text-muted">Consultando requerimientos…</p>
      </div>
      <label v-if="admin && discovery"><input v-model="clientPreview" type="checkbox"> Vista del cliente</label>
      <BaseButton v-if="admin && !discovery" size="sm" variant="secondary" @click="showList = !showList">{{ showList ? 'Volver a etapas' : 'Clasificar requerimientos' }}</BaseButton>
    </header>
    <div v-if="error" role="alert" class="rounded-lg border border-border-default p-3">
      {{ error }} <button type="button" class="underline" @click="load">Actualizar</button>
    </div>
    <p v-if="notice" role="status">{{ notice }}</p>
    <details v-if="editing && catalog" ref="catalogView">
      <summary class="cursor-pointer py-2 font-medium">Administrar catálogo · {{ catalog.categories.length }}</summary>
      <RequirementCatalog ref="editor" :catalog="catalog" :pending="pending" :preview="preview?.preview" @save="save" @confirm="confirmCatalog" @cancel="preview = null" />
    </details>
    <details v-if="editing && proposed.length" class="rounded-lg border border-border-default bg-surface p-3">
      <summary class="cursor-pointer font-medium">Sugerencias para {{ proposed.length }} requerimientos</summary>
      <div class="max-h-60 overflow-auto">
        <div v-for="item in proposed" :key="item[field]" class="flex flex-wrap items-center justify-between gap-2 py-2">
          <span>{{ item[field] }} · {{ item.categories.map(label).join(', ') }}</span>
          <BaseButton variant="secondary" size="sm" :loading="pending" @click="accept([item])">Aceptar</BaseButton>
        </div>
      </div>
      <BaseButton size="sm" :loading="pending" @click="accept(proposed)">Aceptar todas</BaseButton>
    </details>
    <div class="grid min-w-0 gap-3 sm:grid-cols-2 lg:grid-cols-3">
      <label>Ver por
        <select v-model="filters.group_by" @change="pickGroup">
          <option value="stage">Etapas</option>
          <option v-for="a in axes" :key="a.key" :value="a.key === 'stage' ? 'category:stage' : a.key">{{ a.name }}</option>
        </select>
      </label>
      <label class="sm:col-span-1 lg:col-span-2">Buscar
        <input v-model="search" type="search" placeholder="Clave, título, descripción o guía">
      </label>
      <label v-if="!discovery">Fase
        <select v-model="filters.phase_id"><option :value="undefined">Todas las fases</option>
          <option v-for="o in facets.phase_id" :key="o.id" :value="o.id">{{ o.name }} ({{ o.count }})</option>
        </select>
      </label>
      <label v-if="!discovery">Etapa
        <select v-model="filters.stage_id"><option :value="undefined">Todas las etapas</option>
          <option v-for="o in facets.stage_id" :key="o.id" :value="o.id">{{ o.name }} ({{ o.count }})</option>
        </select>
      </label>
      <RequirementPicker v-if="!discovery" v-model="filters.status" label="Estado" multiple :options="Object.entries(facets.status || {}).map(([key, count]) => ({ key, name: stateLabels[key], count }))" />
      <RequirementPicker v-if="axes.length" :options="axes" label="Categoría" :model-value="[axis]" @update:model-value="axis = $event[0]" />
      <RequirementPicker v-if="activeAxis" :options="activeAxis.subcategories" label="Subcategorías" multiple :model-value="currentSubs" @update:model-value="setSubs" />
      <label class="flex items-center gap-2"><input v-model="filters.uncategorized" type="checkbox"> Sin categoría ({{ facets.uncategorized || 0 }})</label>
    </div>
    <div v-if="chips.length" class="flex flex-wrap gap-2">
      <button v-for="(chip, i) in chips" :key="i" type="button" class="rounded-full border border-border-default bg-surface px-3 py-1" :aria-label="'Quitar ' + chip.text" @click="chip.clear">{{ chip.text }} ×</button>
      <button type="button" class="px-2 underline" @click="reset">Limpiar filtros</button>
    </div>
    <template v-if="filtering && result">
      <div v-if="editing && selected.length" class="space-y-3 rounded-lg border border-border-default bg-surface p-3">
        <p class="font-medium">{{ selected.length }} seleccionados</p>
        <div class="grid gap-2 md:grid-cols-2">
          <RequirementPicker :options="assignable" label="Asignar categoría" :model-value="[assignAxis]" @update:model-value="assignAxis = $event[0]" />
          <RequirementPicker v-if="category" v-model="assignKeys" label="Asignar subcategoría" :options="category.subcategories.filter(s => !s.archived)" :multiple="category.selection === 'multiple'" can-create @create="createSub" />
        </div>
        <div class="flex flex-wrap gap-2">
          <BaseButton size="sm" :disabled="!assignKeys.length" :loading="pending" @click="apply('add')">Asignar</BaseButton>
          <BaseButton size="sm" variant="secondary" :disabled="!assignKeys.length" :loading="pending" @click="apply('remove')">Quitar</BaseButton>
          <BaseButton size="sm" variant="ghost" @click="selected = []">Cancelar selección</BaseButton>
        </div>
      </div>
      <p v-if="!result.count" role="status">Sin resultados. Prueba otra palabra o quita un filtro.</p>
      <h4 v-if="grouped && result.tree.length" class="font-semibold">{{ result.tree[0].name }} · {{ result.count }}</h4>
      <template v-for="node in groups" :key="nodeId(node)">
        <details v-if="node.phases.some(p => p.requirements.length)" :open="expanded[nodeId(node)] ?? !grouped"
          class="min-w-0 rounded-xl border border-border-default bg-surface p-3" @toggle="toggle(nodeId(node), $event.target.open)">
          <summary class="cursor-pointer break-words font-medium">{{ node.name }} · {{ node.count }} <span class="text-xs font-normal text-text-muted">{{ progress(node) }}</span></summary>
          <div v-for="phase in node.phases.filter(p => p.requirements.length)" :key="phase.id" class="space-y-2 pt-2">
            <h5 v-if="phase.name" class="font-medium">{{ phase.name }} · {{ phase.count }} · {{ progress(phase) }}</h5>
            <article v-for="row in entries(phase.requirements)" :key="row.id" class="min-w-0 space-y-2 border-t border-border-default py-3">
              <div class="flex flex-wrap items-center justify-between gap-2 text-xs">
                <label class="flex items-center gap-2">
                  <input v-if="editing" v-model="selected" :value="row.id" type="checkbox" :aria-label="'Clasificar ' + row.key">
                  <RequirementHighlight :text="row.key" :search="filters.text" />
                  <span v-if="row.discovery_ref">· {{ row.discovery_ref.req_id }}</span>
                </label>
                <span>{{ stateLabels[row.review_status] }}</span>
              </div>
              <details :open="expanded[nodeId(node) + '/' + row.id] ?? !!filters.text" @toggle="toggle(nodeId(node) + '/' + row.id, $event.target.open)">
                <summary class="cursor-pointer break-words font-medium"><RequirementHighlight :text="row.title" :search="filters.text" /></summary>
                <p class="my-2 whitespace-pre-line break-words"><RequirementHighlight :text="row.description" :search="filters.text" /></p>
                <template v-if="row.guide">
                  <slot name="guide" :row="row" :search="filters.text" />
                </template>
                <p v-else class="break-words"><strong>Resultado esperado</strong> · <RequirementHighlight :text="row.expected_result" :search="filters.text" /></p>
                <BaseButton v-if="!admin && row.review_status === 'in_review'" size="sm" class="mt-3" @click="emit('review', row)">Validar requerimiento</BaseButton>
              </details>
              <div class="flex flex-wrap gap-1.5 text-xs">
                <span v-if="!row.categories.length" class="text-text-muted">Sin categoría</span>
                <span v-for="tag in row.categories" :key="tag.category + '.' + tag.subcategory" class="break-words rounded-full bg-surface-raised px-2 py-1">
                  {{ label(tag) }}
                  <BaseActionButton v-if="editing" action="remove" size="sm" :label="'Quitar ' + label(tag) + ' de ' + row.key" @click="save({ action: 'assign', assignments: [{ [field]: row.id, mode: 'remove', categories: [tag] }] })" />
                </span>
              </div>
              <p v-if="other(row, node).length" class="text-xs text-text-muted">También en {{ other(row, node).map(label).join(', ') }}</p>
            </article>
          </div>
        </details>
      </template>
      <nav v-if="result.count > result.page_size || filters.page > 1" aria-label="Páginas de requerimientos" class="flex flex-wrap items-center gap-3">
        <BaseButton variant="secondary" size="sm" :disabled="filters.page <= 1" @click="filters.page--">Anterior</BaseButton>
        {{ filters.page }} / {{ Math.ceil(result.count / result.page_size) }}
        <BaseButton variant="secondary" size="sm" :disabled="filters.page * result.page_size >= result.count" @click="filters.page++">Siguiente</BaseButton>
      </nav>
    </template>
  </section>
</template>

<style scoped>
label, details, summary, article { min-width:0; overflow-wrap:anywhere }
select, input[type=search] { display:block; width:100%; min-height:2.5rem; border:1px solid currentColor; border-radius:.5rem; background:transparent; padding:.5rem }
summary:focus-visible,button:focus-visible { outline:2px solid currentColor; outline-offset:2px }
</style>
