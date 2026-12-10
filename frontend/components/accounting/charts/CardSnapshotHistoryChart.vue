<script setup>
import { computed } from 'vue';
import { useChartTheme } from '~/composables/useChartTheme';
import { cardSnapshotHistorySeries } from '~/utils/accountingCharts';
import { formatDate, formatDayMonth } from '~/utils/formatDate';
import { formatCompactMoney, formatMoney } from '~/utils/formatMoney';

const props = defineProps({
  cardName: { type: String, required: true },
  snapshots: { type: Array, required: true },
});

const currency = 'COP';
const { palette, baseOptions } = useChartTheme();
const series = computed(() => cardSnapshotHistorySeries(props.snapshots));

function snapshotDay(timestamp) {
  const time = Number(timestamp);
  return Number.isFinite(time) ? new Date(time).toISOString().slice(0, 10) : '';
}

const options = computed(() => ({
  ...baseOptions.value,
  colors: palette.value.categorical.slice(0, 2),
  stroke: { ...baseOptions.value.stroke, curve: 'straight', dashArray: [0, 5] },
  markers: { size: 4, hover: { size: 6 } },
  xaxis: {
    type: 'datetime',
    labels: {
      datetimeUTC: true,
      formatter: (_value, timestamp) => formatDayMonth(snapshotDay(timestamp)),
    },
  },
  yaxis: { labels: { formatter: formatCompactMoney } },
  tooltip: {
    ...baseOptions.value.tooltip,
    // A date can have multiple snapshots. A point tooltip keeps each amount
    // tied to the selected record instead of grouping series by date.
    shared: false,
    intersect: true,
    x: { formatter: (value) => formatDate(snapshotDay(value)) },
    y: { formatter: (value) => formatMoney(value, currency, { decimals: 'auto' }) },
  },
}));
</script>

<template>
  <section
    class="min-w-0 rounded-xl border border-border-muted bg-surface p-4"
    aria-labelledby="card-snapshot-history-title"
  >
    <h2 id="card-snapshot-history-title" class="text-sm font-semibold text-text-default">
      Historial de disponible y deuda
    </h2>
    <p class="mt-1 text-sm text-text-muted">{{ cardName }} · {{ currency }}</p>
    <ClientOnly>
      <LazyApexChart type="line" height="260" :options="options" :series="series" />
      <template #fallback>
        <div class="h-64" aria-hidden="true" />
      </template>
    </ClientOnly>
  </section>
</template>
