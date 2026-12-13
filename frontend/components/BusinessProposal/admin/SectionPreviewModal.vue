<template>
  <Teleport to="body">
    <div
      v-if="visible"
      class="fixed inset-0 z-[9999] flex items-center justify-center bg-black/60 backdrop-blur-sm"
      @click.self="$emit('close')"
    >
      <!-- Close button -->
      <div ref="closeAction" class="absolute right-4 top-4 z-[10000]">
        <BaseActionButton action="close" label="Cerrar vista previa" @click="$emit('close')" />
      </div>

      <!-- Preview panel -->
      <div class="preview-panel w-[95vw] h-[90vh] rounded-2xl overflow-hidden shadow-2xl bg-surface">
        <div class="w-full h-full overflow-y-auto">
          <RawContentSection
            v-if="subSection && subSection.group._pasteMode"
            :title="subSection.group.title"
            :index="subSection.subIndex"
            :rawText="subSection.group._pasteText"
          />
          <FunctionalRequirementsGroup
            v-else-if="subSection"
            :group="subSection.group"
            :subIndex="subSection.subIndex"
          />
          <RawContentSection
            v-else-if="isPaste"
            :title="pastePanelTitle"
            :index="pastePanelIndex"
            :rawText="pastePanelRawText"
          />
          <component
            v-else-if="resolvedComponent"
            :is="resolvedComponent"
            v-bind="resolvedProps"
          />
          <div v-else class="flex items-center justify-center h-full text-text-subtle text-sm">
            No hay vista previa disponible para este tipo de sección.
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import {
  Greeting,
  ExecutiveSummary,
  ContextDiagnostic,
  ConversionStrategy,
  DesignUX,
  CreativeSupport,
  DevelopmentStages,
  FunctionalRequirements,
  Timeline,
  Investment,
  FinalNote,
  NextSteps,
} from '~/components/BusinessProposal';
import RawContentSection from '~/components/BusinessProposal/RawContentSection.vue';
import FunctionalRequirementsGroup from '~/components/BusinessProposal/FunctionalRequirementsGroup.vue';
import { buildItemRequirementsMap } from '~/utils/itemRequirementLinks';

const sectionComponentMap = {
  greeting: Greeting,
  executive_summary: ExecutiveSummary,
  context_diagnostic: ContextDiagnostic,
  conversion_strategy: ConversionStrategy,
  design_ux: DesignUX,
  creative_support: CreativeSupport,
  development_stages: DevelopmentStages,
  functional_requirements: FunctionalRequirements,
  timeline: Timeline,
  investment: Investment,
  final_note: FinalNote,
  next_steps: NextSteps,
};

const props = defineProps({
  visible: { type: Boolean, default: false },
  focusCloseOnOpen: { type: Boolean, default: false },
  section: { type: Object, default: () => ({}) },
  proposalData: { type: Object, default: () => ({}) },
  subSection: { type: Object, default: null },
});

defineEmits(['close']);

const closeAction = ref(null);
watch(closeAction, (element) => {
  if (props.focusCloseOnOpen) element?.querySelector('button')?.focus();
}, { flush: 'post' });

const isPaste = computed(() => {
  const cj = props.section?.content_json;
  return cj?._editMode === 'paste' && cj?.rawText;
});

const pastePanelTitle = computed(() => props.section?.content_json?.title || props.section?.title || '');
const pastePanelIndex = computed(() => props.section?.content_json?.index || '');
const pastePanelRawText = computed(() => props.section?.content_json?.rawText || '');

const resolvedComponent = computed(() => {
  return sectionComponentMap[props.section?.section_type] || null;
});

// Item → technical requirements map so the preview shows the same
// "Ver requerimientos (N)" links the public proposal renders.
const itemRequirementsMap = computed(() => {
  const sections = props.proposalData?.sections;
  if (!Array.isArray(sections)) return {};
  const tech = sections.find((s) => s?.section_type === 'technical_document');
  return tech?.content_json ? buildItemRequirementsMap(tech.content_json) : {};
});

const resolvedProps = computed(() => {
  const section = props.section || {};
  const content = section.content_json || {};
  const sType = section.section_type;

  if (sType === 'greeting') {
    return {
      proposalTitle: content.proposalTitle || props.proposalData?.title || '',
      clientName: content.clientName || props.proposalData?.client_name || '',
      inspirationalQuote: content.inspirationalQuote,
    };
  }

  if ([
    'executive_summary', 'context_diagnostic', 'conversion_strategy',
    'design_ux', 'creative_support',
  ].includes(sType)) {
    return { content };
  }

  if (sType === 'functional_requirements') {
    const groups = content.groups || [];
    return {
      data: {
        ...content,
        groups,
        additionalModules: content.additionalModules || [],
      },
      itemRequirementsMap: itemRequirementsMap.value,
    };
  }

  // development_stages, timeline, investment, final_note, next_steps
  return content;
});
</script>

<style scoped>
.preview-panel {
  animation: modalIn 0.25s ease-out;
}

.preview-panel :deep(section) {
  align-items: flex-start;
}

@keyframes modalIn {
  from {
    opacity: 0;
    transform: scale(0.96);
  }
  to {
    opacity: 1;
    transform: scale(1);
  }
}
</style>
