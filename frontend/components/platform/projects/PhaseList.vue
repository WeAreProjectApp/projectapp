<template>
  <div class="rounded-2xl border border-border-default bg-surface p-6">
    <div class="flex items-center justify-between">
      <h2 class="text-base font-medium text-text-default">{{ t('platformDelivery.commercialPhases') }}</h2>
    </div>
    <p v-if="!phases.length" class="mt-4 text-sm text-text-muted">
      Este proyecto no tiene fases vinculadas todavía.
    </p>
    <draggable
      v-else
      v-model="shown"
      :disabled="!authStore.isAdmin || saving"
      handle=".drag-handle"
      item-key="id"
      class="mt-4 space-y-2"
      @end="onReorderEnd"
    >
      <template #item="{ element }">
        <div class="flex items-center gap-2 rounded-xl border border-border-muted bg-surface-muted/30 px-3 py-3 sm:gap-3 sm:px-4">
          <span v-if="authStore.isAdmin" class="drag-handle shrink-0 cursor-grab select-none text-text-muted" aria-label="Arrastrar">⠿</span>
          <span class="min-w-0 flex-1 truncate font-medium text-text-default">{{ element.order }}. {{ element.proposal.title }}</span>
          <span class="shrink-0 text-sm text-text-muted">${{ element.proposal.total_amount }}</span>
          <template v-if="authStore.isAdmin">
            <BaseButton variant="secondary" size="sm" class="shrink-0" @click="onEditProposal(element.proposal.id)">Editar</BaseButton>
            <BaseButton variant="danger-ghost" icon-only size="sm" class="shrink-0" aria-label="Eliminar" :data-testid="`remove-phase-${element.id}`" @click="onRemove(element.id)">×</BaseButton>
          </template>
        </div>
      </template>
    </draggable>
    <p v-if="failure" role="alert" class="mt-3 text-sm text-danger-strong">{{ failure }}</p>
    <BaseButton variant="secondary" size="md" class="mt-4" v-if="authStore.isAdmin" @click="$emit('add-phase')">+ Agregar fase desde propuesta del cliente</BaseButton>
  </div>
</template>

<script setup>
import { ref, watch } from 'vue'
import draggable from 'vuedraggable'
import { usePlatformAuthStore } from '~/stores/platform-auth'
import { usePlatformProjectsStore } from '~/stores/platform-projects'

const props = defineProps({
  projectId: { type: [String, Number], required: true },
  phases: { type: Array, required: true },
})
const emit = defineEmits(['add-phase', 'changed'])

const { t } = useI18n()
const authStore = usePlatformAuthStore()
const store = usePlatformProjectsStore()

// A drop rewrites this copy, never the prop: the order on screen is ours until the server keeps it.
const shown = ref([])
const saving = ref(false)
const failure = ref('')
// An answer that is not a list counts as none: copying it throws, and in development that leaves the render half done.
watch(() => props.phases, (phases) => { shown.value = Array.isArray(phases) ? [...phases] : [] }, { immediate: true })

/** Why the server refused it, when it says so in words and not with a code such as `phase_not_found`. */
function reasonOf(error) {
  const detail = error?.response?.data?.detail
  return typeof detail === 'string' && detail.includes(' ') ? detail : ''
}

/** The store lets both requests throw, so a refusal is said here. */
async function save(request, message) {
  saving.value = true
  failure.value = ''
  try {
    await request()
    emit('changed')
  } catch (error) {
    failure.value = reasonOf(error) || message
    shown.value = [...props.phases]
  } finally {
    saving.value = false
  }
}

function onReorderEnd() {
  const ids = shown.value.map(phase => phase.id)
  if (ids.join() === props.phases.map(phase => phase.id).join()) return
  return save(
    () => store.reorderPhases(props.projectId, ids.map((id, index) => ({ id, order: index + 1 }))),
    'No se pudo guardar el orden de las fases. Inténtalo de nuevo.',
  )
}

function onRemove(phaseId) {
  if (!window.confirm('¿Quitar esta fase del proyecto?')) return
  return save(() => store.removePhase(props.projectId, phaseId), 'No se pudo quitar la fase. Inténtalo de nuevo.')
}

function onEditProposal(proposalId) {
  window.open(`/panel/proposals/${proposalId}/edit`, '_blank')
}
</script>
