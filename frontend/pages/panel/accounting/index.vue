<template>
  <BasePageShell>
    <!-- Header -->
    <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-6">
      <div>
        <h1 class="text-2xl font-light text-text-default">Resumen</h1>
        <p class="text-sm text-text-subtle mt-1">
          Panorama financiero anual: ingresos, gastos, utilidades y saldos.
        </p>
      </div>
      <div class="flex flex-wrap items-center gap-3">
        <BaseSelect
          :model-value="String(store.selectedYear)"
          :options="yearOptions"
          class="w-full panel-portrait:w-28"
          data-testid="accounting-year-select"
          @update:model-value="onYearChange"
        />
        <BaseButton
          variant="secondary"
          size="md"
          class="flex-1 panel-portrait:flex-none"
          :disabled="isExportingWorkbook"
          data-testid="accounting-export-workbook-button"
          @click="exportWorkbook"
        >
          <BaseActionIcon action="export" />
          <span>{{ isExportingWorkbook ? 'Exportando...' : 'Exportar Excel' }}</span>
        </BaseButton>
        <BaseButton
          variant="primary"
          size="md"
          class="flex-1 panel-portrait:flex-none"
          data-testid="accounting-new-income-button"
          @click="openIncomeModal"
        >
          <BaseActionIcon action="create" />
          <span>Nuevo ingreso</span>
        </BaseButton>
      </div>
    </div>

    <AccountingSubnav active="index" />

    <!-- Loading -->
    <div v-if="store.isLoading && !summary" class="grid grid-cols-1 lg:grid-cols-3 gap-3 mb-4">
      <AccountingHeroKpi class="lg:col-span-2" label="Utilidad líquida" loading />
      <div class="grid grid-cols-2 gap-3 lg:grid-cols-1 lg:content-start">
        <div
          v-for="n in 4"
          :key="`kpi-skeleton-${n}`"
          class="h-24 rounded-xl border border-border-muted bg-surface-raised motion-safe:animate-pulse"
          :class="n > 2 ? 'hidden panel-landscape:block' : ''"
        />
      </div>
    </div>

    <template v-else-if="summary">
      <!-- Row 1: hero utility + side totals -->
      <div class="grid grid-cols-1 items-start lg:grid-cols-3 gap-3 mb-4">
        <AccountingHeroKpi
          class="lg:col-span-2"
          data-enter
          :label="`Utilidad líquida ${summary.year}`"
          :value="Number(summary.liquid_utility ?? 0)"
          :tone="toneBySign(summary.liquid_utility)"
          :progress="receivedProgress"
          :progress-label="receivedProgressLabel"
        >
          <template #details>
            <UtilityStatsPanel
              :monthly="summary.monthly || []"
              :summary="summary"
              :partners="summary.partners || {}"
            />
          </template>
        </AccountingHeroKpi>
        <AccountingIndicatorGroup
          :columns="1"
          :secondary-count="2"
          class="lg:content-start"
          data-enter
          style="--enter-delay: 80ms"
        >
          <template #primary>
            <AccountingStatCard
              data-testid="accounting-card-receivables"
              label="Pendiente por cobrar"
              :value="money(summary.receivables?.high_total)"
              :sub="receivablesSub"
              tone="success"
              clickable
              @click="showReceivables = true"
            />
            <AccountingStatCard
              data-testid="accounting-card-debt"
              label="Deuda tarjetas"
              :value="money(summary.card_debt?.total)"
              :sub="cardDebtSub"
              tone="danger"
              clickable
              @click="openCardsStats"
            />
          </template>
          <template #secondary>
            <AccountingStatCard
              data-testid="accounting-card-liquid-income"
              label="Ingresos líquidos"
              :value="money(summary.liquid_total)"
              :sub="receivedPct"
              clickable
              @click="openIncomeStats"
            />
            <AccountingStatCard
              label="Bolsillo ProjectApp"
              :value="money(summary.pocket_balance)"
              tone="brand"
            />
          </template>
        </AccountingIndicatorGroup>
      </div>

      <!-- Row 3: partners -->
      <div
        class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 mb-6"
        data-enter
        style="--enter-delay: 140ms"
      >
        <div
          v-for="partner in partnerCards"
          :key="partner.key"
          :data-testid="`accounting-partner-card-${partner.key}`"
          class="bg-surface rounded-xl border border-border-muted shadow-sm p-4 sm:p-5"
        >
          <p class="text-xs text-text-muted uppercase tracking-wider mb-3">{{ partner.label }}</p>
          <dl class="space-y-1.5 text-sm">
            <div class="flex items-center justify-between">
              <dt class="text-text-muted">Esperado</dt>
              <dd class="tabular-nums text-text-default">{{ money(partner.data.expected) }}</dd>
            </div>
            <div class="flex items-center justify-between">
              <dt class="text-text-muted">Líquido</dt>
              <dd class="tabular-nums text-text-default">{{ money(partner.data.liquid) }}</dd>
            </div>
            <div class="flex items-center justify-between">
              <dt class="text-text-muted">Gastos</dt>
              <dd class="tabular-nums text-text-default">{{ money(partner.data.expenses) }}</dd>
            </div>
            <div class="flex items-center justify-between pt-1.5 border-t border-border-muted">
              <dt class="font-medium text-text-default">Neto</dt>
              <dd
                class="tabular-nums font-semibold"
                :class="Number(partner.data.net) < 0 ? 'text-danger-strong' : 'text-success-strong'"
              >
                {{ money(partner.data.net) }}
              </dd>
            </div>
          </dl>
        </div>
      </div>

      <!-- Row 4: monthly table -->
      <div class="mb-6" data-enter style="--enter-delay: 200ms">
        <h2 class="text-sm font-semibold text-text-subtle uppercase tracking-wider mb-2">
          Detalle mensual {{ summary.year }}
        </h2>
        <AccountingMonthlyTable :monthly="summary.monthly || []" />
      </div>

      <!-- Row 4.5: evolution charts -->
      <div class="mb-6" data-enter style="--enter-delay: 260ms">
        <div class="flex flex-wrap items-center justify-between gap-3 mb-2">
          <h2 class="text-sm font-semibold text-text-subtle uppercase tracking-wider">
            Evolución {{ summary.year }}
          </h2>
          <div class="flex items-center gap-2">
            <span class="text-[10px] font-semibold uppercase tracking-wider text-text-muted">Meses</span>
            <BaseSelect
              :model-value="String(monthFrom)"
              :options="monthOptions"
              class="w-32"
              data-testid="accounting-month-from"
              @update:model-value="onMonthFromChange"
            />
            <span class="text-text-subtle text-xs">—</span>
            <BaseSelect
              :model-value="String(monthTo)"
              :options="monthOptions"
              class="w-32"
              data-testid="accounting-month-to"
              @update:model-value="onMonthToChange"
            />
          </div>
        </div>
        <div class="grid grid-cols-1 lg:grid-cols-2 gap-3">
          <AccountingMonthlyChart
            :monthly="summary.monthly || []"
            :month-from="monthFrom"
            :month-to="monthTo"
          />
          <CardDebtChart
            :snapshots="store.cardSnapshots"
            :month-from="monthFrom"
            :month-to="monthTo"
          />
        </div>
      </div>

      <!-- Row 5: operative cards -->
      <div
        class="grid grid-cols-2 lg:grid-cols-3 gap-3 mb-6"
        data-enter
        style="--enter-delay: 320ms"
      >
        <AccountingStatCard
          data-testid="accounting-card-expenses"
          :label="`Gastos ${summary.year}`"
          :value="money(summary.expenses_total)"
          :sub="deductionsSub"
          clickable
          @click="openExpenseStats"
        />
        <AccountingStatCard
          label="Ads del año"
          :value="money(summary.ads?.year_total)"
          :sub="`Mes actual: ${money(summary.ads?.current_month_total)}`"
        />
        <AccountingStatCard
          label="Hostings activos"
          :value="String(Number(summary.hostings?.active_count ?? 0))"
          :sub="`Ingreso mensual: ${money(summary.hostings?.monthly_income)}`"
        />
      </div>

      <!-- Card snapshots -->
      <div
        v-if="(summary.latest_card_snapshots || []).length > 0"
        class="mb-6"
        data-enter
        style="--enter-delay: 380ms"
      >
        <div class="flex items-center justify-between gap-3 mb-2">
          <h2 class="text-sm font-semibold text-text-subtle uppercase tracking-wider">
            Tarjetas
          </h2>
          <NuxtLink
            :to="localePath('/panel/accounting/cards')"
            class="text-xs text-text-brand hover:underline"
            data-testid="accounting-cards-link"
          >
          <BaseActionIcon action="forward" /> Ver historial de tarjetas
          </NuxtLink>
        </div>
        <AccountingTable
          :columns="summaryCardColumns"
          :rows="summary.latest_card_snapshots"
          row-key="card_name"
          :show-actions="false"
        >
          <template #cell-debt_amount="{ row }">
            <span class="tabular-nums text-danger-strong">{{ money(row.debt_amount) }}</span>
          </template>
        </AccountingTable>
      </div>
    </template>

    <!-- Error -->
    <AccountingErrorState
      v-else-if="store.error === 'summary_failed'"
      title="No se pudo cargar el resumen contable"
      :retrying="store.isLoading"
      @retry="loadSummary()"
    />

    <!-- Empty -->
    <div v-else class="text-center py-16 text-text-subtle text-sm">
      No hay datos del resumen contable para mostrar.
    </div>

    <!-- New income modal -->
    <IncomeFormModal
      :open="showIncomeModal"
      :saving="store.isUpdating"
      @close="showIncomeModal = false"
      @submit="submitIncome"
    />

    <ReceivablesModal
      :open="showReceivables"
      @close="showReceivables = false"
    />

    <!-- Stats modals -->
    <IncomeStatsModal
      :open="showIncomeStats"
      :monthly="summary?.monthly || []"
      :summary="summary"
      :stats="store.stats"
      :loading="statsLoading"
      @close="showIncomeStats = false"
    />
    <ExpenseStatsModal
      :open="showExpenseStats"
      :monthly="summary?.monthly || []"
      :summary="summary"
      :stats="store.stats"
      :loading="statsLoading"
      @close="showExpenseStats = false"
    />
    <CardsStatsModal
      :open="showCardsStats"
      :snapshots="store.cardSnapshots"
      :card-debt="summary?.card_debt || null"
      :credit-cards="store.creditCards"
      :loading="cardsStatsLoading"
      @close="showCardsStats = false"
    />
  </BasePageShell>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue';
import AccountingSubnav from '~/components/accounting/AccountingSubnav.vue';
import AccountingErrorState from '~/components/accounting/AccountingErrorState.vue';
import AccountingHeroKpi from '~/components/accounting/AccountingHeroKpi.vue';
import AccountingIndicatorGroup from '~/components/accounting/AccountingIndicatorGroup.vue';
import AccountingStatCard from '~/components/accounting/AccountingStatCard.vue';
import AccountingTable from '~/components/accounting/AccountingTable.vue';
import AccountingMonthlyTable from '~/components/accounting/AccountingMonthlyTable.vue';
import AccountingMonthlyChart from '~/components/accounting/charts/AccountingMonthlyChart.vue';
import CardDebtChart from '~/components/accounting/charts/CardDebtChart.vue';
import IncomeFormModal from '~/components/accounting/IncomeFormModal.vue';
import ReceivablesModal from '~/components/accounting/ReceivablesModal.vue';
import UtilityStatsPanel from '~/components/accounting/stats/UtilityStatsPanel.vue';
import IncomeStatsModal from '~/components/accounting/stats/IncomeStatsModal.vue';
import ExpenseStatsModal from '~/components/accounting/stats/ExpenseStatsModal.vue';
import CardsStatsModal from '~/components/accounting/stats/CardsStatsModal.vue';
import BaseSelect from '~/components/base/BaseSelect.vue';
import BaseButton from '~/components/base/BaseButton.vue';
import { usePanelNotify } from '~/composables/usePanelNotify';
import { usePanelRefresh } from '~/composables/usePanelRefresh';
import { useAccountingStore } from '~/stores/accounting';
import { get_request } from '~/stores/services/request_http';
import { downloadBlob, filenameFromDisposition } from '~/utils/downloadFile';
import { formatMoney } from '~/utils/formatMoney';

definePageMeta({ layout: 'admin', middleware: ['admin-auth', 'superuser-only'] });

const localePath = useLocalePath();
const route = useRoute();
const router = useRouter();
const store = useAccountingStore();
const notify = usePanelNotify();

const summary = computed(() => store.summary);

const summaryCardColumns = [
  {
    key: 'card_name', label: 'Tarjeta', size: 'name',
    responsive: { primary: true, compact: 'keep', portrait: 'keep', landscape: 'keep' },
  },
  {
    key: 'snapshot_date', label: 'Fecha', format: 'date',
    responsive: { compact: 'group', portrait: 'group', landscape: 'keep' },
  },
  {
    key: 'available_amount', label: 'Disponible', format: 'money',
    responsive: { compact: 'group', portrait: 'group', landscape: 'keep' },
  },
  {
    key: 'debt_amount', label: 'Deuda', format: 'money',
    responsive: { compact: 'keep', portrait: 'keep', landscape: 'keep' },
  },
];

const yearOptions = computed(() => {
  const maxYear = new Date().getFullYear() + 1;
  const options = [];
  for (let year = 2025; year <= maxYear; year++) {
    options.push({ value: String(year), label: String(year) });
  }
  return options;
});

function money(value) {
  return formatMoney(Number(value ?? 0), 'COP');
}

function toneBySign(value) {
  return Number(value) < 0 ? 'danger' : 'success';
}

// Deductions (gateway/bank fees, withholdings) are discounted from an income
// before it lands, so they are excluded from `expenses_total` and from
// utility. Naming them here keeps the year's spending reconcilable.
const deductionsSub = computed(() => {
  const recurring = `Recurrentes/mes: ${money(summary.value?.recurring_monthly_cost)}`;
  const deductions = Number(summary.value?.deductions_total ?? 0);
  if (!deductions) return recurring;
  return `${recurring} · Descuentos de ingresos: ${money(deductions)}`;
});

const receivedPct = computed(() => {
  const expected = Number(summary.value?.expected_total);
  const liquid = Number(summary.value?.liquid_total);
  if (!expected || expected <= 0) return '';
  return `${Math.round((liquid / expected) * 100)}% recibido`;
});

const receivablesSub = computed(() => {
  const count = Number(summary.value?.receivables?.high_count ?? 0);
  return `${count} ${count === 1 ? 'ingreso seleccionado en verde' : 'ingresos seleccionados en verde'}`;
});

const cardDebtSub = computed(() => {
  const debt = summary.value?.card_debt;
  if (!debt) return '';
  const cards = `${debt.card_count} ${debt.card_count === 1 ? 'tarjeta' : 'tarjetas'}`;
  if (debt.utilization_pct === null || debt.utilization_pct === undefined) return cards;
  return `${cards} · ${debt.utilization_pct}% del cupo`;
});

const receivedProgress = computed(() => {
  const expected = Number(summary.value?.expected_total);
  const liquid = Number(summary.value?.liquid_total);
  if (!expected || expected <= 0) return null;
  return (liquid / expected) * 100;
});

const receivedProgressLabel = computed(() => {
  if (receivedProgress.value === null) return '';
  return `${Math.round(receivedProgress.value)}% de lo esperado ya está recibido`;
});

const partnerCards = computed(() => {
  const partners = summary.value?.partners || {};
  const empty = { expected: 0, liquid: 0, expenses: 0, net: 0 };
  return [
    { key: 'gustavo', label: 'Gustavo', data: partners.gustavo || empty },
    { key: 'carlos', label: 'Carlos', data: partners.carlos || empty },
    { key: 'company', label: 'ProjectApp (Empresa)', data: partners.company || empty },
  ];
});

async function loadSummary(year) {
  // The statistics windows describe these same records: what they kept from
  // before this load would contradict the totals next to them.
  store.stats = null;
  store.statsYear = null;
  const result = await store.fetchSummary(year || store.selectedYear);
  if (!result.success) {
    notify.error({ title: 'No se pudo cargar el resumen contable', detail: result.message });
  }
}

async function loadCardSnapshots() {
  await store.fetchRecords('cards', { year: store.selectedYear });
}

function syncYearQueryParam() {
  // El año en curso es el default del store: dejarlo en la URL la vuelve una
  // foto del día en que se compartió el enlace.
  const query = { ...route.query };
  if (store.selectedYear === new Date().getFullYear()) delete query.year;
  else query.year = String(store.selectedYear);
  router.replace({ query });
}

function onYearChange(value) {
  loadSummary(Number(value)).then(() => {
    syncYearQueryParam();
    loadCardSnapshots();
  });
}

// -------------------------------------------------------------------
// Evolution charts: month range applied client-side to both charts
// -------------------------------------------------------------------

const MONTH_LABELS = [
  'Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio',
  'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre',
];

const monthOptions = MONTH_LABELS.map((label, index) => ({
  value: String(index + 1),
  label,
}));

const monthFrom = ref(1);
const monthTo = ref(12);

function onMonthFromChange(value) {
  monthFrom.value = Number(value);
  if (monthFrom.value > monthTo.value) monthTo.value = monthFrom.value;
}

function onMonthToChange(value) {
  monthTo.value = Number(value);
  if (monthTo.value < monthFrom.value) monthFrom.value = monthTo.value;
}

// -------------------------------------------------------------------
// Full workbook export (summary sheet + one sheet per section)
// -------------------------------------------------------------------

const isExportingWorkbook = ref(false);

async function exportWorkbook() {
  if (isExportingWorkbook.value) return;
  isExportingWorkbook.value = true;
  try {
    const response = await get_request(
      `accounting/export/workbook/?year=${store.selectedYear}`,
      { responseType: 'blob' },
    );
    const filename = filenameFromDisposition(
      response.headers?.['content-disposition'],
    ) || `contabilidad_projectapp_${store.selectedYear}.xlsx`;
    downloadBlob(response.data, filename);
  } catch (error) {
    notify.error({
      title: 'No se pudo exportar el Excel',
      detail: 'Intenta de nuevo en unos segundos.',
    });
  } finally {
    isExportingWorkbook.value = false;
  }
}

// -------------------------------------------------------------------
// New income modal
// -------------------------------------------------------------------

const showIncomeModal = ref(false);
const showReceivables = ref(false);

// -------------------------------------------------------------------
// Stats modals: lazy accounting/stats/ fetch cached per year
// -------------------------------------------------------------------

const showIncomeStats = ref(false);
const showExpenseStats = ref(false);
const showCardsStats = ref(false);
const statsLoading = ref(false);
const cardsStatsLoading = ref(false);

async function ensureStats() {
  statsLoading.value = true;
  const result = await store.fetchStats(store.selectedYear);
  statsLoading.value = false;
  if (!result.success) {
    notify.error({ title: 'No se pudieron cargar las estadísticas', detail: result.message });
  }
}

function openIncomeStats() {
  showIncomeStats.value = true;
  ensureStats();
}

function openExpenseStats() {
  showExpenseStats.value = true;
  ensureStats();
}

async function openCardsStats() {
  showCardsStats.value = true;
  if (!store.creditCards.length) {
    cardsStatsLoading.value = true;
    await store.fetchRecords('creditCards');
    cardsStatsLoading.value = false;
  }
}

function openIncomeModal() {
  showIncomeModal.value = true;
}

async function submitIncome(payload) {
  const result = await store.createRecord('incomes', payload);
  if (result.success) {
    showIncomeModal.value = false;
    notify.success('Ingreso creado');
    await loadSummary(store.selectedYear);
  } else {
    notify.error({ title: 'No se pudo crear el ingreso', detail: result.message });
  }
}

onMounted(() => {
  const queryYear = Number(route.query.year);
  if (Number.isInteger(queryYear) && queryYear >= 2000) {
    store.selectedYear = queryYear;
  }
  loadSummary();
  loadCardSnapshots();
});
usePanelRefresh(() => {
  loadSummary(store.selectedYear);
  loadCardSnapshots();
});
</script>

<style scoped>
/* Staggered fade-up entrance for the dashboard sections. CSS-driven (not
 * GSAP) because the summary renders async: the animation runs whenever the
 * section first mounts, with no JS timing involved. */
@keyframes dashboard-enter {
  from {
    opacity: 0;
    transform: translateY(12px);
  }
}
[data-enter] {
  animation: dashboard-enter 0.45s ease-out both;
  animation-delay: var(--enter-delay, 0ms);
}
@media (prefers-reduced-motion: reduce) {
  [data-enter] {
    animation: none;
  }
}
</style>
