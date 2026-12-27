<template>
  <BaseModal :model-value="true" kind="detail" title-id="requirement-versions-title" @update:model-value="emit('close')">
    <div class="min-w-0 space-y-5 p-4 text-sm text-text-default panel-portrait:p-6" data-testid="requirement-versions">
      <header class="space-y-1">
        <h2 id="requirement-versions-title" class="text-lg font-semibold">Versiones de {{ requirement.id }}</h2>
        <p class="text-text-muted">Sólo las ve el equipo. Cada una conserva su texto, sus datos y lo que respondió el cliente.</p>
      </header>
      <p v-if="loading" role="status" class="text-text-muted">Cargando versiones…</p>
      <div v-else-if="failed" role="alert" class="flex flex-wrap items-center gap-3 text-danger-strong">
        <p>No se pudieron cargar.</p>
        <BaseButton variant="secondary" size="sm" @click="load">Reintentar</BaseButton>
      </div>
      <article v-for="version in versions" v-else :key="version.number" class="space-y-3 rounded-xl border border-border-default bg-surface-raised p-4" :data-testid="`requirement-version-${version.number}`">
        <div class="flex flex-wrap items-center gap-2">
          <h3 class="font-semibold">Versión {{ version.number }}</h3>
          <BaseBadge v-if="version.number === inForce" variant="info">Vigente</BaseBadge>
          <BaseBadge v-if="version.approved" variant="success">Aprobada</BaseBadge>
        </div>
        <dl class="space-y-1">
          <div v-if="version.change_note"><dt class="inline font-semibold">Por qué cambió:</dt> <dd class="inline whitespace-pre-line [overflow-wrap:anywhere]">{{ version.change_note }}</dd></div>
          <div v-if="version.parts.length"><dt class="inline font-semibold">Qué cambió:</dt> <dd class="inline">{{ named(version.parts) }}</dd></div>
          <div v-if="version.created_by"><dt class="inline font-semibold">La escribió:</dt> <dd class="inline">{{ version.created_by }} · {{ formatDate(version.created_at) }}</dd></div>
          <div v-for="answer in version.answers" :key="answer.at"><dt class="inline font-semibold">{{ DID[answer.decision] }} {{ answer.by }}:</dt> <dd class="inline [overflow-wrap:anywhere]">{{ [formatDate(answer.at), answer.message].filter(Boolean).join(' · ') }}</dd></div>
        </dl>
        <details class="rounded-xl border border-border-default bg-surface p-3">
          <summary class="cursor-pointer font-semibold">{{ version.number === inForce ? 'Ver lo que dice' : 'Ver lo que decía' }}</summary>
          <div class="space-y-4 pt-3">
            <p class="font-semibold [overflow-wrap:anywhere]">{{ version.title }}</p>
            <RequirementBody :content="version" />
            <RequirementTestData v-if="version.test_data.length" title="Sus datos" :entries="version.test_data" :level="4" />
          </div>
        </details>
      </article>
      <BaseModalActions><BaseButton variant="ghost" @click="emit('close')">Cerrar</BaseButton></BaseModalActions>
    </div>
  </BaseModal>
</template>

<script setup>
/** Every version of a case with its internal note, from the newest one. Nothing here ever reaches a client. */
import { onMounted, ref } from 'vue';
import BaseBadge from '~/components/base/BaseBadge.vue';
import BaseButton from '~/components/base/BaseButton.vue';
import BaseModal from '~/components/base/BaseModal.vue';
import BaseModalActions from '~/components/base/BaseModalActions.vue';
import RequirementBody from '~/components/requirements/outline/RequirementBody.vue';
import RequirementTestData from '~/components/requirements/outline/RequirementTestData.vue';
import { formatDate } from '~/utils/formatDate';

const DID = { approved: 'La aprobó', objected: 'Le puso observaciones', rejected: 'La rechazó' };

const props = defineProps({
  requirement: { type: Object, required: true },
  read: { type: Function, required: true },
});
const emit = defineEmits(['close']);
const { t } = useI18n();
const named = (parts) => new Intl.ListFormat('es', { type: 'conjunction' }).format(parts.map((part) => t(`requirementOutline.parts.${part}`)));
const versions = ref([]);
const inForce = ref(0);
const loading = ref(true);
const failed = ref(false);

async function load() {
  loading.value = true;
  failed.value = false;
  try {
    const result = await props.read(props.requirement.id);
    versions.value = result.versions;
    inForce.value = result.in_force;
  } catch { failed.value = true; } finally { loading.value = false; }
}
onMounted(load);
</script>
