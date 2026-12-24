import { makeChart, reportColumns } from './bankingWorkbenchApi.ts';
import { applyRowFilters } from './filters.ts';
import type { Entry } from './workspace';
import type { ChartType } from '../types/dashboard';

const viewTypes = new Set<ChartType>([
  'table', 'line', 'bar', 'horizontal-bar', 'stacked-bar', 'combo', 'donut',
]);

export function validViewType(value: unknown): value is ChartType {
  return typeof value === 'string' && viewTypes.has(value as ChartType);
}

// A saved workspace can predate this release. If its filters or rows cannot
// be interpreted, avoid dropping filters or guessing at an unfiltered chart.
function visibleRows(entry: Entry): Entry['rows'] {
  const { rows, rowFilters, rowSearch, displayOptions } = entry;
  if (
    entry.source === 'unsupported' || entry.source === 'unavailable' ||
    !Array.isArray(rows) || !rows.length ||
    (rowSearch != null && typeof rowSearch !== 'string') ||
    (rowFilters != null && (!Array.isArray(rowFilters) ||
      rowFilters.some((f) => !f || typeof f.column !== 'string' || typeof f.value !== 'string'))) ||
    (displayOptions?.onlySeries != null && typeof displayOptions.onlySeries !== 'string') ||
    (displayOptions?.excludeSeries != null && (!Array.isArray(displayOptions.excludeSeries) ||
      displayOptions.excludeSeries.some((s) => typeof s !== 'string'))) ||
    rows.some((row) => !row || typeof row !== 'object' || Array.isArray(row))
  ) return [];
  return applyRowFilters(rows, rowFilters ?? [], rowSearch ?? '');
}

// Chart-only requests and the renderer must agree, including on fallback
// tables, the single-value summary and filtered or mixed-currency results.
export function displayColumns(entry: Entry) {
  const names = reportColumns(entry.rows);
  if ((entry.metric_id || entry.id) !== 'c360-accounts') return names;
  const order = ['account_no', 'currency', 'acc_current_bal_acy', 'acc_current_bal_lcy'];
  return [...order.filter((key) => names.includes(key)), ...names.filter((key) => !order.includes(key))];
}

export function reportDisplay(entry: Entry, columns: string[], rows: Entry['rows'], dark: boolean) {
  const chart = makeChart(entry.id, { ...entry, rows }, columns, {
    dark,
    monochrome: entry.monochrome,
    colorOverride: entry.colorOverride,
    gradient: entry.gradient,
    gradientDirection: entry.gradientDirection,
    gradientSpread: entry.gradientSpread,
    seriesColors: entry.seriesColors,
    chartTypeOverride: validViewType(entry.chartTypeOverride) ? entry.chartTypeOverride : undefined,
    displayOptions: entry.displayOptions,
  });
  const tableByDefault =
    ['ceo-large-exposure', 'mkt-dormant-by-branch', 'mkt-retail-status'].includes(entry.metric_id || entry.id) &&
    !/\b(?:charts?|plots?|graphs?|graphical(?:ly)?|visuali[sz](?:e|ation))\b/i.test(entry.question?.prompt ?? '');
  const selectedType = entry.chartTypeOverride ?? entry.view ?? (tableByDefault ? 'table' : undefined);
  const view = entry.cardView
    ? 'cards'
    : selectedType === 'table' || (selectedType != null && !validViewType(selectedType)) || !chart
      ? 'table'
      : !selectedType && rows.length === 1 && entry.rows.length === 1
        ? 'summary'
        : 'chart';
  return { chart, selectedType, tableByDefault, view };
}

export function isChart(entry: Entry) {
  return viewDescriptor(entry).display_kind === 'chart';
}

// Send the view a banker actually sees, so "second chart" and "second widget"
// count different things. Never send data cells or local filter values here.
export function viewDescriptor(entry: Entry) {
  if (entry.cardView) return { display_kind: 'cards', display_type: '' };
  const table = { display_kind: 'table', display_type: 'table' };
  if ((entry.chartTypeOverride ?? entry.view) === 'table') return table;
  const rows = visibleRows(entry);
  if (!rows.length || rows.length > 60) return table;
  const { chart, view } = reportDisplay(entry, displayColumns(entry), rows, false);
  return { display_kind: view, display_type: view === 'chart' ? chart!.chartType : view };
}

export function supportsView(entry: Entry, type: Entry['chartTypeOverride']) {
  if (!validViewType(type)) return false;
  const rows = visibleRows(entry);
  if (!rows.length) return false;
  if (type === 'table') return true;
  if (rows.length > 60 || (entry.metric_id ?? entry.id) === 'c360-profile') return false;
  const { chart } = reportDisplay(
    { ...entry, cardView: false, chartTypeOverride: type },
    displayColumns(entry),
    rows,
    false,
  );
  if (!chart || chart.chartType !== type || !chart.series.length ||
      chart.series.some((series) => !series.data.some(Number.isFinite))) return false;
  return !['stacked-bar', 'combo'].includes(type) || chart.series.length >= 2;
}
