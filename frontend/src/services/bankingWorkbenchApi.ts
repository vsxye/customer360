import type { ChartDisplayOptions, ChartType, WidgetConfig } from '../types/dashboard';

type Cell = string | number | boolean | null;

export type Dataset = {
  id?: string;
  metric_id?: string;
  title: string;
  tool?: string;
  description?: string;
  scope?: string;
  as_of_date: string;
  source: 'oracle-thin' | 'postgres-snapshot' | 'demo' | 'unavailable' | 'unsupported' | 'partial';
  snapshot_at?: string | null;
  rows: Record<string, Cell>[];
  row_limit?: number;
  primary_measure?: string | null;
  message?: string;
  view?: 'table' | 'line' | 'bar' | 'horizontal-bar' | 'stacked-bar' | 'combo' | 'donut';
  is_custom?: boolean;
};

export type UiAction = {
  type:
    | 'set_widget_color'
    | 'set_all_colors'
    | 'set_series_color'
    | 'set_palette'
    | 'set_gradient'
    | 'reset_colors'
    | 'set_chart_type'
    | 'set_chart_option'
    | 'set_widget_size'
    | 'rename_widget'
    | 'remove_widget'
    | 'clear_board'
    | 'switch_dashboard'
    | 'set_theme'
    | 'set_accessibility'
    | 'set_pii_mask';
  scope?: 'all' | 'widgets' | 'latest';
  target_ids?: string[];
  target_hint?: string;
  color?: string;
  color_name?: string;
  palette?: string[];
  direction?: 'horizontal' | 'vertical' | 'diagonal';
  spread?: 'inside' | 'across';
  load_all?: boolean;
  series_index?: number;
  option?: keyof ChartDisplayOptions | 'excludeSeries' | 'reset';
  chart_type?: ChartType;
  size?: 'full' | 'half';
  value?: string | boolean | number;
  key?: 'highContrast' | 'reducedMotion';
  dashboard_id?: string;
  label?: string;
};

export type Metric = { id: string; title: string; tool?: string; scope?: string };

export type DashboardMetricsResponse = {
  dashboard_id?: string;
  scope?: string;
  scope_label?: string;
  metrics: Metric[];
};

export type QueryResult = {
  credit_assessment?: CreditAssessment | null;
  widget_ids: string[];
  summary: string;
  mode?: string;
  used_fallback?: boolean;
  confidence?: number;
  datasets: Record<string, Dataset>;
  ui_actions?: UiAction[];
  custom_widgets?: Dataset[];
  as_of_date: string;
  trace: { node: string; status: string; detail: string }[];
};

export type CreditAssessment = {
  status: string;
  source_mode: 'HYPOTHETICAL' | 'LIVE_EVIDENCE' | 'LOCAL_SNAPSHOT' | 'UNAVAILABLE';
  policy_id: string;
  policy_version: string;
  policy_mode: string;
  currency: string;
  as_of_date: string;
  inputs: Record<string, number>;
  flags: string[];
  missing_fields?: string[];
  evidence: { source: string; records: number; as_of_date: string | null; verified: boolean; observations?: Record<string, Cell>[] }[];
  human_review_required: true;
  loan_approval: null;
  [key: string]: unknown;
};

export type CustomerSummaryResponse = {
  cust_no: string;
  as_of_date: string;
  source: string;
  profile: Record<string, Cell> | null;
  kpis?: {
    total_assets?: number | null;
    total_liabilities?: number | null;
    net_position?: number | null;
  };
  accounts?: Record<string, Cell>[];
  loans?: Record<string, Cell>[];
  delinquency?: Record<string, Cell>[];
  metrics?: {
    deposits_total?: number | null;
    loans_total?: number | null;
    net_position?: number | null;
    total_revenue?: number | null;
    interest_earned?: number | null;
    interest_paid?: number | null;
    fees_total?: number | null;
    net_interest?: number | null;
    inflow_ytd?: number | null;
    outflow_ytd?: number | null;
    net_cash_flow?: number | null;
    digital_ytd?: number | null;
    digital_txns?: number | null;
    products_count?: number;
    accounts_count?: number;
    loans_count?: number;
    delinquent_count?: number;
    tenure_years?: number | null;
    risk_rating?: string | null;
  };
  message?: string | null;
};

export async function fetchJson<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch('/api' + path, {
    ...options,
    headers: { Accept: 'application/json', 'Content-Type': 'application/json', ...options.headers },
    signal: options.signal ?? AbortSignal.timeout(20000),
  });
  if (!response.headers.get('content-type')?.includes('application/json')) {
    throw new Error('The banking service is unavailable.');
  }
  const result = await response.json();
  if (!response.ok) throw new Error(result.message ?? result.error ?? 'The request could not be completed.');
  return result as T;
}

const NUMBER = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 2 });

export function formatValue(value?: Cell) {
  return value === null || value === undefined ? '—'
    : typeof value === 'number' ? NUMBER.format(value)
      : typeof value === 'string' ? value.replace(/T00:00:00$/, '') : String(value);
}

export function formatCompact(value?: number | null, signed = false): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—';
  const sign = signed && value > 0 ? '+' : value < 0 ? '-' : '';
  const abs = Math.abs(value);
  if (abs >= 1_000_000_000) return `${sign}${(abs / 1_000_000_000).toFixed(2)}B`;
  if (abs >= 1_000_000) return `${sign}${(abs / 1_000_000).toFixed(2)}M`;
  if (abs >= 1_000) return `${sign}${(abs / 1_000).toFixed(1)}K`;
  return `${sign}${abs.toFixed(abs % 1 === 0 ? 0 : 1)}`;
}

export function humanize(key: string) {
  const label = key.replace(/[_-]+/g, ' ').replace(/\blcy\b/gi, 'LCY').replace(/\bpct\b/gi, '%')
    .replace(/\bnpl\b/gi, 'NPL').replace(/\brm\b/gi, 'RM').replace(/\bgl\b/gi, 'GL').replace(/\bnim\b/gi, 'NIM');
  return label.slice(0, 1).toUpperCase() + label.slice(1);
}

export function getMonochromePalette(dark = false): string[] {
  return dark
    ? ['#fafafa', '#a1a1aa', '#71717a', '#52525b', '#d4d4d8', '#3f3f46']
    : ['#09090b', '#52525b', '#71717a', '#a1a1aa', '#27272a', '#d4d4d8'];
}

function tintVariant(hex: string, step: number): string {
  if (!/^#[0-9a-fA-F]{6}$/.test(hex) || step === 0) return hex;
  const r = parseInt(hex.slice(1, 3), 16);
  const g = parseInt(hex.slice(3, 5), 16);
  const b = parseInt(hex.slice(5, 7), 16);
  const mix = Math.min(0.6, step * 0.24);
  const nr = Math.round(r + (255 - r) * mix);
  const ng = Math.round(g + (255 - g) * mix);
  const nb = Math.round(b + (255 - b) * mix);
  return `#${nr.toString(16).padStart(2, '0')}${ng.toString(16).padStart(2, '0')}${nb.toString(16).padStart(2, '0')}`;
}

export function makeChart(
  id: string,
  dataset: Dataset,
  columns: string[],
  options?: {
    dark?: boolean;
    colorOverride?: string;
    gradient?: string[];
    gradientDirection?: 'horizontal' | 'vertical' | 'diagonal';
    gradientSpread?: 'inside' | 'across';
    seriesColors?: Record<number, string>;
    chartTypeOverride?: ChartType;
    displayOptions?: ChartDisplayOptions;
  },
): WidgetConfig | null {
  if (!dataset.rows.length || dataset.rows.length > 60) return null;
  const isNumeric = (col: string) =>
    dataset.rows.every(row => row[col] === null || row[col] === undefined || (typeof row[col] === 'number' && Number.isFinite(row[col])));
  const hasAnyNumber = (col: string) => dataset.rows.some(row => typeof row[col] === 'number' && Number.isFinite(row[col]));
  const key = columns.find(col => /^(month_start|exec_date|transaction_date|report_date|branch_name|product|business_segment|account_status|category|metric|access_channel|currency)$/i.test(col))
    ?? columns.find(col => dataset.rows.every(row => typeof row[col] === 'string' || row[col] === null));
  const single = dataset.rows.length === 1;
  if (!key && !single) return null;
  const numbers = columns.filter(col => col !== key && !/(?:_id|_code|_rank|^year|^month)$/.test(col) && isNumeric(col) && hasAnyNumber(col));
  if (!numbers.length) return null;

  const unitKind = (col: string) => /pct|ratio|share|percent/i.test(col) ? 'percent'
    : /count|accounts|customers|rank|transactions|loans_financed/i.test(col) ? 'count' : 'value';
  const preferred = dataset.primary_measure ?? ({
    'ceo-npl-segment': 'npl_pct',
    'crd-npl-branch': 'npl_pct',
    'ceo-cost-income': 'cost_to_income_pct',
    'cfo-branch-profit': 'net_result_lcy',
    'cfo-mtd-pnl': 'daily_change_lcy',
    'mkt-deposit-mix': 'balance_lcy',
    'agb-top-inflow': 'credit_inflow_lcy',
    'agb-branch-deposits': 'deposit_balance_lcy',
  } as Record<string, string>)[id];
  const primary = numbers.includes(preferred) ? preferred : numbers[0];
  const sameUnit = unitKind(primary);
  const units = new Set(dataset.rows.map(row => row.currency ?? row.unit).filter(Boolean));
  if (units.size > 1 && sameUnit === 'value' && !primary.endsWith('_lcy')) return null;

  const disp = options?.displayOptions;
  let measures = [primary, ...numbers.filter(col => col !== primary && unitKind(col) === sameUnit
    && (!primary.endsWith('_lcy') || col.endsWith('_lcy')))].slice(0, 4);
  if (disp?.onlySeries) {
    const q = disp.onlySeries.toLowerCase();
    const focused = measures.filter(col => col.toLowerCase().includes(q) || humanize(col).toLowerCase().includes(q));
    if (focused.length) measures = focused;
  }
  if (disp?.excludeSeries?.length) {
    const excl = disp.excludeSeries.map(s => s.toLowerCase());
    const remaining = measures.filter(col => !excl.some(ex => col.toLowerCase().includes(ex) || humanize(col).toLowerCase().includes(ex)));
    if (remaining.length) measures = remaining;
  }
  measures = measures.slice(0, 3);

  let workingRows = [...dataset.rows];
  if (!single && disp?.sortOrder && disp.sortOrder !== 'none') {
    const sortCol = measures[0];
    if (disp.sortOrder === 'alpha' && key) {
      workingRows.sort((a, b) => formatValue(a[key]).localeCompare(formatValue(b[key])));
    } else if (sortCol) {
      workingRows.sort((a, b) => {
        const va = a[sortCol];
        const vb = b[sortCol];
        if (typeof va !== 'number') return typeof vb === 'number' ? 1 : 0;
        if (typeof vb !== 'number') return -1;
        return disp.sortOrder === 'asc' ? va - vb : vb - va;
      });
    }
  }
  if (!single && disp?.topN && disp.topN > 0) {
    workingRows = workingRows.slice(0, disp.topN);
  }

  const labels = single ? measures.map(humanize) : workingRows.map(row => {
    const label = formatValue(row[key!]);
    if (units.size > 1) return label + ' · ' + formatValue(row.currency ?? row.unit);
    if (key !== 'category' && row.category) return label + ' · ' + formatValue(row.category);
    return label;
  });

  const inferredType: ChartType = single ? 'bar'
    : dataset.view === 'donut' && workingRows.every(row => Number(row[primary] ?? 0) >= 0)
      ? 'donut'
      : dataset.view === 'horizontal-bar' || dataset.view === 'stacked-bar' || dataset.view === 'combo' || dataset.view === 'line' || dataset.view === 'bar'
        ? dataset.view
        : /^(exec_date|month_start|transaction_date|report_date)$/.test(key ?? '') && !dataset.view
          ? 'line'
          : 'bar';

  const chartType: ChartType =
    options?.chartTypeOverride && options.chartTypeOverride !== 'table'
      ? options.chartTypeOverride
      : inferredType;

  const monoPalette = getMonochromePalette(options?.dark);
  const resolveSeriesColor = (idx: number) => {
    if (options?.seriesColors?.[idx]) return options.seriesColors[idx];
    if (options?.colorOverride) return tintVariant(options.colorOverride, idx);
    return monoPalette[idx % monoPalette.length];
  };

  const series = single
    ? [{
        name: dataset.title,
        data: measures.map(col => Number(workingRows[0][col] ?? NaN)),
        color: resolveSeriesColor(0),
        type: (chartType === 'line' ? 'line' : 'bar') as 'bar' | 'line',
      }]
    : (chartType === 'donut' ? [measures[0] ?? primary] : measures).map((col, index) => ({
        name: humanize(col),
        data: workingRows.map(row => Number(row[col] ?? NaN)),
        color: resolveSeriesColor(index),
        type: (chartType === 'line' || (chartType === 'combo' && index === measures.length - 1 && measures.length > 1)
          ? 'line'
          : 'bar') as 'bar' | 'line',
      }));

  return {
    id,
    templateId: id,
    dashboardId: 'customer-360',
    title: dataset.title,
    subtitle: dataset.description ?? '',
    iconKey: 'grid',
    width: 'full',
    chartType,
    viewMode: 'chart',
    theme: 'slate',
    period: dataset.as_of_date,
    periodOptions: [],
    filterValue: '',
    filterOptions: [],
    labels,
    series,
    colorOverride: options?.colorOverride,
    gradient: options?.gradient,
    gradientDirection: options?.gradientDirection,
    gradientSpread: options?.gradientSpread,
    seriesColors: options?.seriesColors,
    displayOptions: disp,
    tableColumns: [],
    tableRows: [],
    createdAt: '',
    valueUnit: unitKind(primary) === 'percent' ? '%' : primary.endsWith('_lcy') ? 'LCY' : undefined,
  };
}
