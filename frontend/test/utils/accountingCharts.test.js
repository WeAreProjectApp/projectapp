import {
  cardDebtSeries,
  cardSnapshotHistorySeries,
  monthlySeries,
  shortMonthLabels,
  sliceMonthly,
} from '../../utils/accountingCharts';

const MONTHLY = Array.from({ length: 12 }, (_, index) => ({
  period: `2026-${String(index + 1).padStart(2, '0')}`,
  label: `Mes ${index + 1}`,
  expected: String((index + 1) * 100),
  liquid: String((index + 1) * 50),
  expenses: String((index + 1) * 20),
}));

describe('sliceMonthly', () => {
  it('slices the inclusive month range', () => {
    const rows = sliceMonthly(MONTHLY, 3, 5);
    expect(rows.map((r) => r.label)).toEqual(['Mes 3', 'Mes 4', 'Mes 5']);
  });

  it('swaps inverted bounds and tolerates non-arrays', () => {
    expect(sliceMonthly(MONTHLY, 5, 3)).toHaveLength(3);
    expect(sliceMonthly(null)).toEqual([]);
  });
});

describe('shortMonthLabels', () => {
  it('maps period YYYY-MM to the three-letter Spanish month', () => {
    expect(shortMonthLabels(MONTHLY)).toEqual([
      'Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun',
      'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic',
    ]);
  });

  it('falls back to the long label when period is missing or invalid', () => {
    expect(shortMonthLabels([
      { label: 'Enero 2026' },
      { period: '2026-13', label: 'Raro' },
    ])).toEqual(['Ene', 'Rar']);
    expect(shortMonthLabels(null)).toEqual([]);
  });
});

describe('monthlySeries', () => {
  it('builds the three fixed series with numeric data', () => {
    const { series, categories } = monthlySeries(MONTHLY.slice(0, 2));
    expect(categories).toEqual(['Ene', 'Feb']);
    expect(series.map((s) => s.name)).toEqual(['Esperado', 'Líquido', 'Gastos']);
    expect(series[0].data).toEqual([100, 200]);
    expect(series[2].data).toEqual([20, 40]);
  });
});

describe('cardDebtSeries', () => {
  const SNAPSHOTS = [
    { card_name: 'T.C 0655', snapshot_date: '2026-06-05', debt_amount: '100' },
    { card_name: 'T.C 0064', snapshot_date: '2026-07-01', debt_amount: '900' },
    { card_name: 'T.C 0064', snapshot_date: '2026-06-17', debt_amount: '800' },
    { card_name: 'T.C 0064', snapshot_date: '2026-01-10', debt_amount: '50' },
  ];

  it('groups by card in fixed alphabetical order with sorted points', () => {
    const series = cardDebtSeries(SNAPSHOTS);
    expect(series.map((s) => s.name)).toEqual(['T.C 0064', 'T.C 0655']);
    expect(series[0].data.map((p) => p.x)).toEqual([
      '2026-01-10', '2026-06-17', '2026-07-01',
    ]);
    expect(series[0].data[1].y).toBe(800);
  });

  it('filters points to the month range', () => {
    const series = cardDebtSeries(SNAPSHOTS, { fromMonth: 6, toMonth: 6 });
    expect(series.map((s) => s.name)).toEqual(['T.C 0064', 'T.C 0655']);
    expect(series[0].data).toHaveLength(1);
    expect(series[0].data[0].x).toBe('2026-06-17');
  });
});

describe('cardSnapshotHistorySeries', () => {
  const snapshots = [
    { id: 10, snapshot_date: '2026-07-01', created_at: '2026-07-01T16:00:00Z', available_amount: '10.10', debt_amount: '89.90' },
    { id: 8, snapshot_date: '2026-06-24', created_at: '2026-06-24T16:00:00Z', available_amount: '0.00', debt_amount: '100.00' },
    { id: 9, snapshot_date: '2026-07-01', created_at: '2026-07-01T08:00:00Z', available_amount: '30.25', debt_amount: '69.75' },
  ];

  it('plots each historical amount in the corresponding series', () => {
    const [available, debt] = cardSnapshotHistorySeries(snapshots);

    expect(available.name).toBe('Disponible');
    expect(available.data.map(({ y }) => y)).toEqual([0, 30.25, 10.1]);
    expect(debt.name).toBe('Deuda');
    expect(debt.data.map(({ y }) => y)).toEqual([100, 69.75, 89.9]);
  });

  it('preserves distinct records captured on the same calendar date', () => {
    const [available, debt] = cardSnapshotHistorySeries(snapshots);
    const keys = [
      { snapshotId: 8, x: Date.UTC(2026, 5, 24) },
      { snapshotId: 9, x: Date.UTC(2026, 6, 1) },
      { snapshotId: 10, x: Date.UTC(2026, 6, 1) },
    ];

    expect(available.data.map(({ snapshotId, x }) => ({ snapshotId, x }))).toEqual(keys);
    expect(debt.data.map(({ snapshotId, x }) => ({ snapshotId, x }))).toEqual(keys);
  });
});
