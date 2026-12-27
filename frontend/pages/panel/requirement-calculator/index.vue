<script setup>
import { computed, onMounted, ref, watch } from 'vue';
import { REVISION_PAGE_SIZE, useRequirementCalculatorStore } from '~/stores/requirement_calculator';
import CostCoverage from '~/components/RequirementCalculator/CostCoverage.vue';
import DefinitionEditor from '~/components/RequirementCalculator/DefinitionEditor.vue';
import ConfirmModal from '~/components/ConfirmModal.vue';
import { formatDateTime } from '~/utils/formatDate';

definePageMeta({ layout: 'admin', middleware: ['admin-auth'] });
const { t, locale } = useI18n();
const route = useRoute();
const localePath = useLocalePath();
const store = useRequirementCalculatorStore();
const projectId = computed(() => Number(route.query.project) || null);
const tab = ref('definition');
const definition = ref(null);
const baseline = ref('');
const note = ref('');
const documentId = ref('');
const selectedVersionId = ref(null);
const baseRevisionId = ref(null);
const confirmation = ref('');
const preview = ref('');
const success = ref('');
const historyOffset = ref(0);
const historyStatus = ref('idle');
const estimateOffset = ref(0);
const calibrationOffset = ref(0);
const estimateDetails = ref({});
const coverageDigest = ref('');
const sampleFilter = ref(null);
const costLines = ref([]);
const actual = ref({ estimate_id: '', actual_hours: '', hourly_cost_cop: '', evidence: '', cause: '' });
const selectedVersion = computed(() => store.projectVersion?.id === Number(selectedVersionId.value) ? store.projectVersion : null);
const readOnly = computed(() => Boolean(projectId.value && selectedVersion.value?.status !== 'draft'));
const dirty = computed(() => definition.value && JSON.stringify(definition.value) !== baseline.value);
const errorText = computed(() => store.error ? JSON.stringify(store.error, null, 2) : '');
const fieldClass = 'w-full rounded-lg border border-input-border bg-input-bg px-3 py-2 text-sm text-input-text';

function setDefinition(value) {
  definition.value = value ? JSON.parse(JSON.stringify(value)) : null;
  baseline.value = JSON.stringify(definition.value);
  preview.value = '';
}
async function reload() {
  success.value = '';
  const general = await store.loadGeneral();
  if (!general) return;
  baseRevisionId.value = general.revision_id || null;
  documentId.value = general.document_candidates?.length === 1 ? general.document_candidates[0].id : '';
  if (projectId.value) {
    const project = await store.loadProject(projectId.value);
    if (!project) return;
    selectedVersionId.value = project.versions.find((row) => row.status === 'draft')?.id
      || project.versions.find((row) => row.document_id === project.calculator_document_id)?.id || null;
    await loadSelectedVersion(selectedVersionId.value);
  } else setDefinition(general.definition);
}
async function loadSelectedVersion(id) {
  setDefinition(null);
  if (!id) return;
  const version = await store.loadProjectVersion(Number(id));
  if (version && version.id === Number(selectedVersionId.value)) setDefinition(version.definition);
}
watch(projectId, reload);
onMounted(reload);

function payload() {
  const result = JSON.parse(JSON.stringify(definition.value));
  for (const size of result.sizes) if (size.standard_value_cop === '') size.standard_value_cop = null;
  for (const modifier of result.modifiers) {
    if (modifier.minimum === '') modifier.minimum = null;
    if (modifier.maximum === '') modifier.maximum = null;
  }
  if (result.calibration.hourly_cost_cop === '') result.calibration.hourly_cost_cop = null;
  return result;
}
async function save() {
  let result;
  if (projectId.value) {
    result = await store.saveDraft(selectedVersion.value.id, { definition: payload(), note: note.value, if_match: selectedVersion.value.if_match });
  } else {
    result = await store.saveGeneral({ definition: payload(), note: note.value, if_match: store.general.if_match,
      ...(!store.general.initialized && documentId.value ? { document_id: Number(documentId.value) } : {}) });
  }
  confirmation.value = '';
  if (result) {
    await reload();
    note.value = '';
    success.value = t('requirementCalculator.saved');
  }
}
async function createDraft() {
  const result = await store.createDraft(projectId.value, { base_revision_id: Number(baseRevisionId.value), note: note.value, if_match: store.project.if_match });
  if (result) {
    await reload();
    selectedVersionId.value = result.id;
    note.value = '';
    success.value = t('requirementCalculator.draftCreated');
  }
}
async function approve() {
  const result = await store.approveDraft(selectedVersion.value.id, { if_match: selectedVersion.value.if_match, note: note.value });
  confirmation.value = '';
  if (result) {
    await reload();
    selectedVersionId.value = result.id;
    note.value = '';
    success.value = t('requirementCalculator.approvedMessage');
  }
}
async function showPreview() {
  const result = await store.preview(payload());
  if (result) preview.value = result.markdown;
}
async function restoreToEditor(id) {
  const revision = await store.loadRevision(id);
  if (revision) {
    setDefinition(revision.definition);
    note.value = t('requirementCalculator.restoreNote', { id });
    tab.value = 'definition';
  }
}
async function selectTab(value) {
  tab.value = value;
  if (value === 'versions') await loadHistory(historyOffset.value);
  if (value === 'calibration') {
    await store.loadCalibration(calibrationOffset.value, coverageDigest.value);
    await store.loadEstimates(estimateOffset.value, sampleFilter.value?.definition_digest, sampleFilter.value?.size);
  }
}
async function loadHistory(offset) {
  if (historyStatus.value === 'loading') return;
  historyStatus.value = 'loading';
  const result = await store.loadRevisions(offset);
  historyStatus.value = result ? 'loaded' : 'error';
  if (result) historyOffset.value = offset;
}
async function estimatesPage(direction) {
  estimateOffset.value += direction * 20;
  await store.loadEstimates(estimateOffset.value, sampleFilter.value?.definition_digest, sampleFilter.value?.size);
}
async function calibrationPage(direction) {
  calibrationOffset.value += direction * 20;
  await store.loadCalibration(calibrationOffset.value, coverageDigest.value);
}
async function selectCoverage(key = '') {
  coverageDigest.value = key;
  await store.loadCalibration(calibrationOffset.value, key);
}
async function inspectSamples(row = null) {
  sampleFilter.value = row;
  actual.value.estimate_id = '';
  estimateOffset.value = 0;
  await store.loadEstimates(0, row?.definition_digest, row?.size);
}
async function acceptCost(row, note) {
  const result = await store.acceptCostReview({ definition_digest: row.definition_digest, size: row.size,
    corpus_digest: row.corpus_digest, note });
  if (result) {
    await selectCoverage(coverageDigest.value);
    success.value = t('requirementCalculator.costDecisionSaved');
  }
}
async function loadEstimateDetails(id, offset = 0) {
  const [detail, history] = await Promise.all([store.getEstimate(id), store.loadActualHistory(id, offset)]);
  if (detail && history) estimateDetails.value[id] = { ...detail, actuals: history.results, actualCount: history.count, offset };
}
async function saveActual() {
  const estimate = store.estimates.find((row) => row.id === Number(actual.value.estimate_id));
  const corrected = new Set(estimate?.actuals.map((row) => row.supersedes_id) || []);
  const last = estimate?.actuals.find((row) => !corrected.has(row.id));
  const result = await store.recordActual({ estimate_id: Number(actual.value.estimate_id),
    actual_hours: actual.value.actual_hours, evidence: actual.value.evidence, cause: actual.value.cause,
    ...(costLines.value.length ? { cost_breakdown: costLines.value }
      : actual.value.hourly_cost_cop ? { hourly_cost_cop: actual.value.hourly_cost_cop } : {}),
    ...(last ? { supersedes_id: last.id } : {}) });
  if (result) {
    actual.value = { estimate_id: '', actual_hours: '', hourly_cost_cop: '', evidence: '', cause: '' };
    costLines.value = [];
    estimateDetails.value = {};
    await selectTab('calibration');
    success.value = t('requirementCalculator.actualSaved');
  }
}
</script>

<template>
  <BasePageShell width="panel">
    <header class="mb-6 space-y-3">
      <h1 class="text-2xl font-light text-text-default">{{ t('requirementCalculator.title') }}</h1>
      <p class="text-sm text-text-muted">{{ projectId ? store.project?.project_name : t('requirementCalculator.intro') }}</p>
      <BaseButton v-if="projectId" as="NuxtLink" variant="link" :to="localePath('/panel/requirement-calculator')">{{ t('requirementCalculator.general') }}</BaseButton>
    </header>
    <p v-if="store.busy" role="status" class="mb-4 text-sm text-text-muted">{{ t('requirementCalculator.loading') }}</p>
    <pre v-if="store.error" role="alert" class="mb-4 whitespace-pre-wrap break-words rounded-xl bg-danger-soft p-4 text-sm text-danger-strong" data-testid="calculator-error">{{ errorText }}</pre>
    <p v-if="success" role="status" class="mb-4 rounded-xl bg-surface-muted p-4 text-sm text-text-default">{{ success }}</p>
    <nav v-if="!projectId" class="mb-6 flex flex-wrap gap-2" :aria-label="t('requirementCalculator.tabs')">
      <BaseButton v-for="value in ['definition', 'versions', 'calibration']" :key="value" :variant="tab === value ? 'primary' : 'secondary'" :aria-current="tab === value ? 'page' : undefined" @click="selectTab(value)">{{ t(`requirementCalculator.${value}`) }}</BaseButton>
    </nav>
    <section v-if="projectId && store.project" class="mb-6 space-y-4 rounded-xl border border-border-default p-4">
      <p class="text-sm text-text-muted">{{ store.project.calculator_document_id ? t('requirementCalculator.assigned') : t('requirementCalculator.unassigned') }}</p>
      <label v-if="store.project.versions.length" class="block text-sm text-text-default">{{ t('requirementCalculator.projectVersion') }}<select v-model="selectedVersionId" :class="fieldClass" data-testid="calculator-project-version" @change="loadSelectedVersion(selectedVersionId)"><option v-for="version in store.project.versions" :key="version.id" :value="version.id">#{{ version.id }} · {{ t(`requirementCalculator.${version.status}`) }} {{ version.document_id === store.project.calculator_document_id ? '✓' : '' }}</option></select></label>
      <BaseButton v-if="selectedVersion" as="NuxtLink" variant="link" :to="localePath(selectedVersion.document_url)">{{ t('requirementCalculator.openDocument') }}</BaseButton>
      <template v-if="!store.project.versions.some((row) => row.status === 'draft') && store.general?.initialized">
        <label class="block text-sm text-text-default">{{ t('requirementCalculator.baseVersion') }}<input v-model="baseRevisionId" type="number" min="1" :class="fieldClass"></label>
        <label class="block text-sm text-text-default">{{ t('requirementCalculator.note') }}<input v-model="note" :class="fieldClass" data-testid="calculator-note"></label>
        <BaseButton :disabled="store.busy || !note.trim() || !baseRevisionId" :disabled-reason="t('requirementCalculator.noteRequired')" @click="createDraft">{{ t('requirementCalculator.createDraft') }}</BaseButton>
      </template>
      <details v-if="selectedVersion?.changes?.length" class="rounded-xl border border-border-default p-3"><summary class="cursor-pointer text-sm font-medium text-text-default">{{ t('requirementCalculator.versions') }}</summary><p v-for="change in selectedVersion.changes" :key="change.id" class="mt-2 text-sm text-text-muted">{{ formatDateTime(change.created_at, { locale: locale.startsWith('en') ? 'en' : 'es' }) }} · {{ t(`requirementCalculator.${change.status}`) }} · {{ change.note }}</p></details>
      <p v-if="!store.general?.initialized" class="text-sm text-text-muted">{{ t('requirementCalculator.initializeFirst') }}</p>
    </section>
    <section v-if="tab === 'definition' && definition" class="space-y-5">
      <template v-if="readOnly">
        <p class="rounded-xl bg-surface-muted p-4 text-sm text-text-default">{{ t('requirementCalculator.frozen') }}</p>
        <dl class="grid gap-4 sm:grid-cols-2"><div v-for="size in definition.sizes" :key="size.id" class="rounded-xl border border-border-default p-4"><dt class="font-semibold text-text-default">{{ size.id }} · {{ size.label }}</dt><dd class="mt-2 text-sm text-text-muted">{{ size.definition }}</dd></div></dl>
      </template>
      <template v-else>
        <label v-if="!projectId && !store.general?.initialized" class="block text-sm text-text-default">{{ t('requirementCalculator.existingDocument') }}<select v-model="documentId" :class="fieldClass"><option value="">{{ t('requirementCalculator.newDocument') }}</option><option v-for="doc in store.general?.document_candidates || []" :key="doc.id" :value="doc.id">{{ doc.title }}</option></select></label>
        <DefinitionEditor v-model="definition" :parameters-only="Boolean(projectId)" />
        <label class="block text-sm text-text-default">{{ t('requirementCalculator.note') }}<textarea v-model="note" :class="fieldClass" data-testid="calculator-note" /></label>
        <div class="flex flex-wrap gap-3">
          <BaseButton variant="secondary" :disabled="store.busy" :disabled-reason="t('requirementCalculator.loading')" @click="showPreview">{{ t('requirementCalculator.preview') }}</BaseButton>
          <BaseButton :disabled="store.busy || !note.trim()" :disabled-reason="t('requirementCalculator.noteRequired')" data-testid="calculator-save" @click="projectId ? save() : confirmation = 'publish'">{{ t('requirementCalculator.save') }}</BaseButton>
          <BaseButton v-if="projectId" variant="accent" :disabled="store.busy || dirty || !note.trim()" :disabled-reason="dirty ? t('requirementCalculator.saveFirst') : t('requirementCalculator.noteRequired')" data-testid="calculator-approve" @click="confirmation = 'approve'">{{ t('requirementCalculator.approve') }}</BaseButton>
          <BaseButton v-if="!projectId && store.general?.document_url" as="NuxtLink" variant="link" :to="localePath(store.general.document_url)">{{ t('requirementCalculator.openDocument') }}</BaseButton>
        </div>
      </template>
      <pre v-if="preview" class="max-h-96 overflow-auto whitespace-pre-wrap break-words rounded-xl bg-surface-muted p-4 text-sm text-text-default" data-testid="calculator-preview">{{ preview }}</pre>
    </section>
    <section v-if="tab === 'versions' && !projectId" class="space-y-4">
      <BaseEmptyState
        v-if="historyStatus === 'loaded' && store.revisionCount === 0"
        :title="t('requirementCalculator.noPublishedVersions')"
        role="status"
      />
      <article v-for="revision in store.revisions" :key="revision.id" class="space-y-2 rounded-xl border border-border-default p-4">
        <p class="font-semibold text-text-default">#{{ revision.id }} · {{ formatDateTime(revision.created_at, { locale: locale.startsWith('en') ? 'en' : 'es' }) }}</p><p class="text-sm text-text-muted">{{ revision.note }}</p>
        <BaseButton variant="secondary" @click="restoreToEditor(revision.id)">{{ t('requirementCalculator.restore') }}</BaseButton>
      </article>
      <div v-if="store.revisionCount > REVISION_PAGE_SIZE" class="flex flex-wrap gap-3">
        <BaseButton
          variant="secondary"
          :disabled="historyOffset === 0 || store.busy"
          :disabled-reason="t('requirementCalculator.firstPage')"
          @click="loadHistory(historyOffset - REVISION_PAGE_SIZE)"
        >{{ t('requirementCalculator.previous') }}</BaseButton>
        <BaseButton
          variant="secondary"
          :disabled="historyOffset + REVISION_PAGE_SIZE >= store.revisionCount || store.busy"
          :disabled-reason="t('requirementCalculator.lastPage')"
          @click="loadHistory(historyOffset + REVISION_PAGE_SIZE)"
        >{{ t('requirementCalculator.next') }}</BaseButton>
      </div>
    </section>
    <section v-if="tab === 'calibration' && !projectId" class="space-y-6">
      <p class="rounded-xl bg-surface-muted p-4 text-sm text-text-muted">{{ t('requirementCalculator.provisional') }}</p>
      <p v-if="store.calibration" class="text-sm text-text-default">{{ t('requirementCalculator.consistency', store.calibration.consistency) }}</p>
      <BaseButton v-if="coverageDigest" variant="link" :disabled="store.busy" @click="selectCoverage()">{{ t('requirementCalculator.currentCoverage') }}</BaseButton>
      <BaseButton v-if="store.error && store.calibration" variant="link" :disabled="store.busy" @click="selectCoverage(coverageDigest)">{{ t('requirementCalculator.reloadCoverage') }}</BaseButton>
      <CostCoverage v-if="store.calibration?.package_coverage?.length" :rows="store.calibration.package_coverage" :busy="store.busy" @inspect="inspectSamples" @accept="acceptCost" />
      <article v-for="cohort in store.calibration?.cohorts || []" :key="`${cohort.definition_digest}-${cohort.size}`" class="space-y-2 rounded-xl border border-border-default p-4">
        <p class="font-semibold text-text-default">{{ cohort.size }} · {{ t('requirementCalculator.revision') }} #{{ cohort.revision_id }}</p>
        <p class="text-sm text-text-muted">{{ t('requirementCalculator.measurement', { samples: cohort.samples, minimum: cohort.minimum_samples, hours: cohort.median_hours, deviation: cohort.deviation_percent }) }}</p>
        <p class="text-sm text-text-default">{{ t(`requirementCalculator.${cohort.status}`) }}</p>
        <p v-if="cohort.median_cost_cop" class="text-sm text-text-muted">{{ t('requirementCalculator.costMeasurement', { cost: cohort.median_cost_cop, value: cohort.standard_value_cop || '—', samples: cohort.cost_samples }) }}</p>
        <p v-if="cohort.covers_median_cost === false" data-testid="calculator-cost-warning" class="text-sm text-danger-strong">{{ t('requirementCalculator.underCost') }}</p>
        <p v-if="cohort.propose_hours_review" class="text-sm font-semibold text-danger-strong" data-testid="calculator-hours-warning">{{ t('requirementCalculator.hoursReview') }}</p>
        <BaseButton v-if="cohort.definition_digest !== store.calibration?.package_coverage?.[0]?.definition_digest" variant="link" :disabled="store.busy" @click="selectCoverage(cohort.definition_digest)">{{ t('requirementCalculator.showCoverage') }}</BaseButton>
      </article>
      <div v-if="!store.calibration?.cohorts.length" class="text-sm text-text-muted">{{ t('requirementCalculator.noActuals') }}</div>
      <div v-if="store.calibration?.count > 20" class="flex flex-wrap gap-3">
        <BaseButton variant="secondary" :disabled="calibrationOffset === 0 || store.busy" :disabled-reason="t('requirementCalculator.firstPage')" @click="calibrationPage(-1)">{{ t('requirementCalculator.previous') }}</BaseButton>
        <BaseButton variant="secondary" :disabled="calibrationOffset + 20 >= store.calibration.count || store.busy" :disabled-reason="t('requirementCalculator.lastPage')" @click="calibrationPage(1)">{{ t('requirementCalculator.next') }}</BaseButton>
      </div>
      <h2 class="text-lg font-semibold text-text-default">{{ t('requirementCalculator.estimates') }}</h2>
      <BaseButton v-if="sampleFilter" variant="link" @click="inspectSamples()">{{ t('requirementCalculator.clearSamples', { size: sampleFilter.size }) }}</BaseButton>
      <article v-for="estimate in store.estimates" :key="estimate.id" class="space-y-2 rounded-xl border border-border-default p-4">
        <p class="font-medium text-text-default">#{{ estimate.id }} · {{ estimate.size }} · {{ estimate.project_name }}</p>
        <p class="whitespace-pre-wrap text-sm text-text-muted">{{ estimate.requirement }}</p>
        <p class="text-sm text-text-default">{{ estimate.explanation }}</p>
        <p v-for="event in estimate.actuals" :key="event.id" class="text-sm text-text-muted">#{{ event.id }} · {{ t('requirementCalculator.actual_hours') }}: {{ event.actual_hours }} · {{ event.evidence }} · {{ event.cause }}</p>
        <BaseButton variant="secondary" :disabled="store.busy" :disabled-reason="t('requirementCalculator.loading')" :data-testid="`calculator-estimate-detail-${estimate.id}`" @click="loadEstimateDetails(estimate.id)">{{ t('requirementCalculator.fullRecord') }}</BaseButton>
        <div v-if="estimateDetails[estimate.id]" class="space-y-3 border-t border-border-default pt-3">
          <p class="whitespace-pre-wrap text-sm text-text-default">{{ estimateDetails[estimate.id].requirement }}</p>
          <p class="whitespace-pre-wrap text-sm text-text-muted">{{ estimateDetails[estimate.id].explanation }}</p>
          <div v-for="event in estimateDetails[estimate.id].actuals" :key="event.id" class="space-y-1 break-words text-sm text-text-muted">
            <p>#{{ event.id }} · {{ event.evidence }} · {{ event.cause }}</p>
            <p v-for="(line, index) in event.cost_breakdown" :key="index">{{ t('requirementCalculator.costLineDetail', line) }}</p>
          </div>
          <div class="flex flex-wrap gap-3">
            <BaseButton variant="secondary" :disabled="estimateDetails[estimate.id].offset === 0 || store.busy" :disabled-reason="t('requirementCalculator.firstPage')" @click="loadEstimateDetails(estimate.id, estimateDetails[estimate.id].offset - 3)">{{ t('requirementCalculator.previous') }}</BaseButton>
            <BaseButton variant="secondary" :disabled="estimateDetails[estimate.id].offset + 3 >= estimateDetails[estimate.id].actualCount || store.busy" :disabled-reason="t('requirementCalculator.lastPage')" @click="loadEstimateDetails(estimate.id, estimateDetails[estimate.id].offset + 3)">{{ t('requirementCalculator.next') }}</BaseButton>
          </div>
        </div>
      </article>
      <div class="flex flex-wrap gap-3"><BaseButton variant="secondary" :disabled="estimateOffset === 0 || store.busy" :disabled-reason="t('requirementCalculator.firstPage')" @click="estimatesPage(-1)">{{ t('requirementCalculator.previous') }}</BaseButton><BaseButton variant="secondary" :disabled="estimateOffset + 20 >= store.estimateCount || store.busy" :disabled-reason="t('requirementCalculator.lastPage')" @click="estimatesPage(1)">{{ t('requirementCalculator.next') }}</BaseButton></div>
      <form class="space-y-4 rounded-xl border border-border-default p-4" @submit.prevent="saveActual">
        <h2 class="font-semibold text-text-default">{{ t('requirementCalculator.recordActual') }}</h2>
        <label class="block text-sm text-text-default">{{ t('requirementCalculator.estimate') }}<select v-model="actual.estimate_id" data-testid="calculator-actual-estimate_id" required :class="fieldClass"><option value="">{{ t('requirementCalculator.choose') }}</option><option v-for="estimate in store.estimates" :key="estimate.id" :value="estimate.id">#{{ estimate.id }} · {{ estimate.size }}</option></select></label>
        <div class="grid gap-3 sm:grid-cols-2"><label v-for="field in costLines.length ? ['actual_hours'] : ['actual_hours', 'hourly_cost_cop']" :key="field" class="block text-sm text-text-default">{{ t(`requirementCalculator.${field}`) }}<input v-model="actual[field]" :data-testid="`calculator-actual-${field}`" type="number" min="0.01" step="0.01" :required="field === 'actual_hours'" :class="fieldClass"></label></div>
        <fieldset v-for="(line, index) in costLines" :key="index" class="space-y-2 rounded-lg border border-border-default p-3">
          <legend>{{ t('requirementCalculator.costLine', { number: index + 1 }) }}</legend>
          <label v-for="field in ['participant', 'period']" :key="field" class="block text-sm">{{ t('requirementCalculator.' + field) }}
            <input v-model="line[field]" required maxlength="160" :class="fieldClass">
          </label>
          <label v-for="field in ['hours', 'hourly_cost_cop']" :key="field" class="block text-sm">{{ t('requirementCalculator.' + field) }}
            <input v-model="line[field]" type="number" step="0.01" min="0.01" required :class="fieldClass">
          </label>
          <label class="block text-sm">{{ t('requirementCalculator.costEvidence') }}
            <input v-model="line.evidence" required maxlength="2000" :class="fieldClass">
          </label>
          <BaseButton variant="link" type="button" @click="costLines.splice(index, 1)">{{ t('requirementCalculator.removeCostLine') }}</BaseButton>
        </fieldset>
        <BaseButton variant="secondary" type="button" :disabled="costLines.length >= 100" :disabled-reason="t('requirementCalculator.costLineLimit')" @click="costLines.push({ participant: '', period: '', hours: '', hourly_cost_cop: '', evidence: '' })">{{ t('requirementCalculator.addCostLine') }}</BaseButton>
        <label v-for="field in ['evidence', 'cause']" :key="field" class="block text-sm text-text-default">{{ t(`requirementCalculator.${field}`) }}<textarea v-model="actual[field]" :data-testid="`calculator-actual-${field}`" required :class="fieldClass" /></label>
        <p class="text-sm text-text-muted">{{ t('requirementCalculator.correctionHint') }}</p>
        <BaseButton data-testid="calculator-actual-submit" type="submit" :disabled="store.busy" :disabled-reason="t('requirementCalculator.loading')">{{ t('requirementCalculator.recordActual') }}</BaseButton>
      </form>
    </section>
    <ConfirmModal :model-value="Boolean(confirmation)" :title="t(confirmation === 'approve' ? 'requirementCalculator.approve' : 'requirementCalculator.save')" :message="t(confirmation === 'approve' ? 'requirementCalculator.approveConfirm' : 'requirementCalculator.publishConfirm')" :loading="store.busy" @confirm="confirmation === 'approve' ? approve() : save()" @cancel="confirmation = ''" />
  </BasePageShell>
</template>
