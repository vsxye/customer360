import { lazy, Suspense, useEffect, useId, useMemo, useRef, useState } from 'react';
import {
  ArrowUp,
  BriefcaseBusiness,
  ChartNoAxesCombined,
  ChevronDown,
  Landmark,
  Layers3,
  LayoutGrid,
  Megaphone,
  MessageCircle,
  Moon,
  Network,
  PanelLeft,
  PanelLeftClose,
  PanelRightClose,
  RotateCcw,
  ShieldCheck,
  Sun,
  UsersRound,
} from 'lucide-react';
import rumangoWordmark from './assets/rumango-wordmark.png';
import { CustomerCard, type Customer } from './components/CustomerCard';
import { CustomerProfilePanel } from './components/CustomerProfilePanel';
import {
  DEFAULT_SCORECARD_FILTERS,
  DashboardContextCard,
  DashboardScorecard,
  type ScorecardFilters,
} from './components/DashboardScorecards';
import { LegalModal, type LegalDocType } from './components/LegalModal';
import { CreditCapacityWidget } from './components/CreditCapacityWidget';
import { WidgetBoard, type Pos, type Size } from './components/WidgetBoard';
import { DASHBOARD_LIST, SAMPLE_CUSTOMERS, getWidgetTemplates } from './data/mockBankingData';
import type { ChartDisplayOptions, ChartType, DashboardId } from './types/dashboard';
import {
  fetchJson,
  formatValue,
  humanize,
  makeChart,
  type CreditAssessment,
  type Dataset,
  type Metric,
  type QueryResult,
  type UiAction,
} from './services/bankingWorkbenchApi';

const TEMPLATES = getWidgetTemplates();
const EChartView = lazy(() => import('./components/EChartView').then(module => ({ default: module.EChartView })));
const DEMO = SAMPLE_CUSTOMERS[0];
const DEMO_DATE = DEMO.asOfDate;
const LABELS = { 'oracle-thin': 'Oracle', 'postgres-snapshot': 'Local snapshot', demo: 'Demo', unavailable: 'Unavailable', unsupported: 'Unavailable', partial: 'Partial' };

type RowFilterOp = 'eq' | 'neq' | 'contains' | 'gt' | 'gte' | 'lt' | 'lte';
type RowFilter = { id: string; column: string; op: RowFilterOp; value: string };

const FILTER_OP_LABELS: Record<RowFilterOp, string> = {
  eq: '=',
  neq: '≠',
  contains: 'contains',
  gt: '>',
  gte: '≥',
  lt: '<',
  lte: '≤',
};

function applyRowFilters<T extends Record<string, unknown>>(rows: T[], filters: RowFilter[], search: string): T[] {
  const needle = search.trim().toLowerCase();
  const active = filters.filter(f => f.column && f.value.trim() !== '');
  if (!needle && !active.length) return rows;
  return rows.filter(row => {
    if (needle) {
      const hit = Object.values(row).some(v => v != null && String(v).toLowerCase().includes(needle));
      if (!hit) return false;
    }
    return active.every(f => {
      const raw = row[f.column];
      const targetStr = f.value.trim();
      const targetLower = targetStr.toLowerCase();
      const rawStr = raw == null ? '' : String(raw);
      const rawLower = rawStr.toLowerCase();
      if (f.op === 'contains') return rawLower.includes(targetLower);
      const numRaw = typeof raw === 'number' ? raw : Number(rawStr.replace(/[,_\s]/g, ''));
      const numTarget = Number(targetStr.replace(/[,_\s]/g, ''));
      const bothNumeric = rawStr.trim() !== '' && targetStr !== '' && Number.isFinite(numRaw) && Number.isFinite(numTarget);
      if (f.op === 'eq') return bothNumeric ? numRaw === numTarget : rawLower === targetLower;
      if (f.op === 'neq') return bothNumeric ? numRaw !== numTarget : rawLower !== targetLower;
      if (bothNumeric) {
        if (f.op === 'gt') return numRaw > numTarget;
        if (f.op === 'gte') return numRaw >= numTarget;
        if (f.op === 'lt') return numRaw < numTarget;
        if (f.op === 'lte') return numRaw <= numTarget;
      }
      if (f.op === 'gt') return rawLower > targetLower;
      if (f.op === 'gte') return rawLower >= targetLower;
      if (f.op === 'lt') return rawLower < targetLower;
      return rawLower <= targetLower;
    });
  });
}

type Entry = Dataset & {
  id: string;
  tile: string;
  dashboardId: DashboardId;
  colorOverride?: string;
  gradient?: string[];
  gradientDirection?: 'horizontal' | 'vertical' | 'diagonal';
  gradientSpread?: 'inside' | 'across';
  seriesColors?: Record<number, string>;
  chartTypeOverride?: ChartType;
  displayOptions?: ChartDisplayOptions;
  rowFilters?: RowFilter[];
  rowSearch?: string;
  forceFull?: boolean;
};
const GRADIENT_PRESETS_UI: { id: string; label: string; stops: string[] }[] = [
  { id: 'sunset', label: 'Sunset', stops: ['#1e1b4b', '#be123c', '#f97316', '#facc15'] },
  { id: 'ocean', label: 'Ocean', stops: ['#0f172a', '#1d4ed8', '#0891b2', '#5eead4'] },
  { id: 'aurora', label: 'Aurora', stops: ['#0f766e', '#10b981', '#38bdf8', '#8b5cf6'] },
  { id: 'viridis', label: 'Viridis', stops: ['#440154', '#3b528b', '#21918c', '#5ec962', '#fde725'] },
  { id: 'rainbow', label: 'Rainbow', stops: ['#dc2626', '#ea580c', '#eab308', '#16a34a', '#2563eb', '#7c3aed'] },
  { id: 'fire', label: 'Fire', stops: ['#450a0a', '#dc2626', '#f97316', '#fde047'] },
  { id: 'ice', label: 'Ice', stops: ['#1e3a8a', '#0284c7', '#38bdf8', '#e0f2fe'] },
  { id: 'twilight', label: 'Twilight', stops: ['#0f172a', '#312e81', '#6d28d9', '#db2777'] },
];
const QUICK_COLORS = [
  { label: 'Mono', value: '' },
  { label: 'Red', value: '#dc2626' },
  { label: 'Blue', value: '#2563eb' },
  { label: 'Emerald', value: '#059669' },
  { label: 'Amber', value: '#d97706' },
  { label: 'Purple', value: '#7c3aed' },
];

type Turn = { actor: 'You' | 'Assistant'; text: string; mode?: string };

function AssistantAnswer({ text }: { text: string }) {
  return text.split(/\n\n+/).map((paragraph, index) => {
    const section = /^(Descriptive analysis|Prescriptive next steps)\.\s*/.exec(paragraph);
    if (!section) return <p key={index}>{paragraph}</p>;
    const heading = section[1] === 'Descriptive analysis' ? 'What the data shows' : 'What to do next';
    const [body, rationale] = paragraph.slice(section[0].length).split(' How AI helps decide. ');
    return (
      <section className="answer-analysis" key={index} aria-label={heading}>
        <h3>{heading}</h3>
        <p>{body}</p>
        {rationale && <p className="answer-rationale">{rationale}</p>}
      </section>
    );
  });
}
type HealthState = { oracle: boolean | null; postgres: boolean; redis: boolean; llm: string; reportingBackend?: string; snapshotAt?: string };

const compactViewport = '(max-width: 959px)';
const DASHBOARD_ICONS = [
  UsersRound,          // Customer 360
  BriefcaseBusiness,   // RM
  ChartNoAxesCombined, // CEO
  Landmark,            // CFO
  Layers3,             // Head Of Business
  Megaphone,           // Marketing
  ShieldCheck,         // Credit Dashboard
  Network,             // Branches & Inflows
];

function tileDimensions(entry: Entry) {
  const fields = Object.keys(entry.rows[0] ?? {}).length;
  const compact = entry.rows.length <= 1 && entry.view !== 'bar' && entry.view !== 'line';
  const wide = entry.forceFull || (!compact && (fields >= 6 || entry.rows.length >= 6 || entry.view === 'line'));
  return { wide, height: compact ? 260 : wide ? 390 : 340 };
}

function Brand({ variant = 'rail' }: { variant?: 'rail' | 'gate' }) {
  if (variant === 'gate') {
    return (
      <div className="brand brand-gate">
        <img src={rumangoWordmark} alt="Rumango" className="brand-wordmark gate-wordmark" />
      </div>
    );
  }
  return (
    <div className="brand brand-rail">
      <img src={rumangoWordmark} alt="Rumango" className="brand-wordmark" />
    </div>
  );
}

function Result({
  entry,
  open,
  dark,
  onToggle,
  onRemove,
  onToggleChartType,
  onCustomize,
}: {
  entry: Entry;
  open: boolean;
  dark: boolean;
  onToggle: () => void;
  onRemove: () => void;
  onToggleChartType: (type: ChartType) => void;
  onCustomize: (patch: {
    colorOverride?: string | null;
    gradient?: string[] | null;
    gradientDirection?: 'horizontal' | 'vertical' | 'diagonal' | null;
    gradientSpread?: 'inside' | 'across' | null;
    chartTypeOverride?: ChartType | null;
    displayOptions?: ChartDisplayOptions | null;
    rowFilters?: RowFilter[] | null;
    rowSearch?: string | null;
  }) => void;
}) {
  const bodyId = useId();
  const [customOpen, setCustomOpen] = useState(false);
  const [filterOpen, setFilterOpen] = useState(false);
  const columns = useMemo(() => [...new Set(entry.rows.flatMap(row => Object.keys(row)))], [entry.rows]);
  const rowFilters = useMemo(() => entry.rowFilters ?? [], [entry.rowFilters]);
  const rowSearch = entry.rowSearch ?? '';
  const activeFilterCount =
    rowFilters.filter(f => f.column && f.value.trim() !== '').length + (rowSearch.trim() ? 1 : 0);
  const filteredRows = useMemo(
    () => applyRowFilters(entry.rows, rowFilters, rowSearch),
    [entry.rows, rowFilters, rowSearch],
  );
  const chart = useMemo(
    () =>
      makeChart(entry.id, { ...entry, rows: filteredRows }, columns, {
        dark,
        colorOverride: entry.colorOverride,
        gradient: entry.gradient,
        gradientDirection: entry.gradientDirection,
        gradientSpread: entry.gradientSpread,
        seriesColors: entry.seriesColors,
        chartTypeOverride: entry.chartTypeOverride,
        displayOptions: entry.displayOptions,
      }),
    [entry, filteredRows, columns, dark],
  );
  const hasAnyChart = useMemo(
    () =>
      Boolean(
        makeChart(entry.id, entry, columns, {
          dark,
          chartTypeOverride: entry.chartTypeOverride,
        }),
      ),
    [entry, columns, dark],
  );
  const columnSamples = useMemo(() => {
    const map: Record<string, string[]> = {};
    for (const col of columns) {
      const seen = new Set<string>();
      for (const row of entry.rows) {
        const val = row[col];
        if (val == null || val === '') continue;
        seen.add(String(val));
        if (seen.size >= 25) break;
      }
      map[col] = [...seen];
    }
    return map;
  }, [entry.rows, columns]);
  const [view, setView] = useState<'table' | 'chart'>(
    entry.chartTypeOverride === 'table' || entry.view === 'table' || !hasAnyChart ? 'table' : 'chart',
  );
  const opts = entry.displayOptions ?? {};

  useEffect(() => {
    if (entry.chartTypeOverride === 'table') setView('table');
    else if (entry.chartTypeOverride && hasAnyChart) setView('chart');
  }, [entry.chartTypeOverride, hasAnyChart]);

  return (
    <article className="entry">
      <button
        type="button"
        className="entry-title"
        aria-expanded={open}
        aria-controls={open ? bodyId : undefined}
        onClick={onToggle}
      >
        <span className="entry-title-text">
          <strong>{entry.title}</strong>
          <small className="mono">
            {entry.as_of_date}
            {entry.tool ? ` · ${entry.is_custom ? 'Custom view' : entry.tool}` : ''}
            {entry.snapshot_at ? ` · imported ${entry.snapshot_at.slice(0, 10)}` : ''}
          </small>
        </span>
        <span className="entry-end">
          {(entry.colorOverride || entry.gradient?.length) && (
            <span
              className="custom-color-swatch"
              style={{
                background: entry.gradient?.length
                  ? `linear-gradient(${entry.gradientDirection === 'vertical' ? '180deg' : entry.gradientDirection === 'diagonal' ? '135deg' : '90deg'}, ${entry.gradient.join(', ')})`
                  : entry.colorOverride,
              }}
              title={entry.gradient?.length ? `${entry.gradient.length}-color gradient` : `Custom color ${entry.colorOverride}`}
              aria-label={entry.gradient?.length ? `${entry.gradient.length}-color gradient` : `Custom color ${entry.colorOverride}`}
            />
          )}
          {entry.is_custom && <span className="source">Custom</span>}
          <span className={'source ' + ((entry.source === 'oracle-thin' || entry.source === 'postgres-snapshot') ? 'live' : '')}>
            {LABELS[entry.source]}
          </span>
          <ChevronDown aria-hidden="true" className="entry-arrow" size={14} />
        </span>
      </button>

      {open && (
        <div className="entry-body" id={bodyId}>
          <div className="entry-actions">
            <span className="mono">
              {activeFilterCount > 0
                ? `${filteredRows.length} of ${entry.rows.length} rows · filtered`
                : `${entry.rows.length} ${entry.rows.length === 1 ? 'row' : 'rows'}`}
              {entry.row_limit && entry.rows.length === entry.row_limit ? ' · cap reached' : ''}
              {entry.scope ? ` · ${humanize(entry.scope)}` : ''}
            </span>
            {hasAnyChart && (
              <div className="view-toggle" role="group" aria-label="Result view">
                <button type="button" aria-pressed={view === 'table'} onClick={() => setView('table')}>
                  Table
                </button>
                <button type="button" aria-pressed={view === 'chart'} onClick={() => setView('chart')}>
                  Chart
                </button>
                {view === 'chart' && chart && (
                  <button
                    type="button"
                    aria-label="Cycle chart style"
                    title="Switch chart type"
                    onClick={() => {
                      const order: ChartType[] = ['bar', 'horizontal-bar', 'line', 'donut'];
                      const next = order[(order.indexOf(chart.chartType) + 1) % order.length];
                      onToggleChartType(next);
                    }}
                  >
                    {chart.chartType === 'horizontal-bar' ? 'H-Bar' : humanize(chart.chartType)}
                  </button>
                )}
              </div>
            )}
            {columns.length > 0 && entry.rows.length > 0 && (
              <button
                type="button"
                className={'quiet ' + (activeFilterCount > 0 ? 'filter-btn-active' : '')}
                aria-expanded={filterOpen}
                onClick={() => setFilterOpen(v => !v)}
              >
                {activeFilterCount > 0 ? `Filter (${activeFilterCount})` : 'Filter'}
              </button>
            )}
            {hasAnyChart && (
              <button
                type="button"
                className="quiet"
                aria-expanded={customOpen}
                onClick={() => setCustomOpen(v => !v)}
              >
                Customize
              </button>
            )}
            <button type="button" className="quiet" onClick={onRemove} aria-label={'Remove ' + entry.title}>
              Remove
            </button>
          </div>

          {!filterOpen && activeFilterCount > 0 && (
            <div className="active-filter-chips" aria-label="Active filters">
              {rowSearch.trim() && (
                <span className="filter-chip">
                  <span>Search: {rowSearch.trim()}</span>
                  <button type="button" aria-label="Clear search filter" onClick={() => onCustomize({ rowSearch: null })}>×</button>
                </span>
              )}
              {rowFilters.filter(f => f.column && f.value.trim() !== '').map(f => (
                <span className="filter-chip" key={f.id}>
                  <span>{humanize(f.column)} {FILTER_OP_LABELS[f.op]} {f.value}</span>
                  <button
                    type="button"
                    aria-label={`Remove filter ${humanize(f.column)}`}
                    onClick={() => onCustomize({ rowFilters: rowFilters.filter(x => x.id !== f.id) })}
                  >
                    ×
                  </button>
                </span>
              ))}
              <button
                type="button"
                className="quiet mini-btn"
                onClick={() => onCustomize({ rowFilters: null, rowSearch: null })}
              >
                Clear
              </button>
            </div>
          )}

          {filterOpen && (
            <div className="customize-panel filter-panel reveal-card" role="region" aria-label="Row filters">
              <div className="customize-row">
                <label htmlFor={`rsearch-${entry.tile}`}>Search</label>
                <input
                  id={`rsearch-${entry.tile}`}
                  type="search"
                  className="row-search-input"
                  placeholder="Search all columns…"
                  value={rowSearch}
                  onChange={e => onCustomize({ rowSearch: e.target.value || null })}
                />
              </div>
              {rowFilters.map(f => {
                const listId = `vals-${entry.tile}-${f.id}`;
                return (
                  <div className="filter-rule-row" key={f.id}>
                    <select
                      aria-label="Filter column"
                      value={f.column}
                      onChange={e => onCustomize({
                        rowFilters: rowFilters.map(x => (x.id === f.id ? { ...x, column: e.target.value } : x)),
                      })}
                    >
                      {columns.map(col => (
                        <option key={col} value={col}>{humanize(col)}</option>
                      ))}
                    </select>
                    <select
                      aria-label="Filter operator"
                      value={f.op}
                      onChange={e => onCustomize({
                        rowFilters: rowFilters.map(x => (x.id === f.id ? { ...x, op: e.target.value as RowFilterOp } : x)),
                      })}
                    >
                      {(Object.keys(FILTER_OP_LABELS) as RowFilterOp[]).map(op => (
                        <option key={op} value={op}>{FILTER_OP_LABELS[op]}</option>
                      ))}
                    </select>
                    <input
                      type="text"
                      list={listId}
                      aria-label="Filter value"
                      placeholder="Value…"
                      value={f.value}
                      onChange={e => onCustomize({
                        rowFilters: rowFilters.map(x => (x.id === f.id ? { ...x, value: e.target.value } : x)),
                      })}
                    />
                    <datalist id={listId}>
                      {(columnSamples[f.column] ?? []).map(sample => (
                        <option key={sample} value={sample} />
                      ))}
                    </datalist>
                    <button
                      type="button"
                      className="quiet mini-btn"
                      aria-label="Remove filter rule"
                      onClick={() => onCustomize({ rowFilters: rowFilters.filter(x => x.id !== f.id) })}
                    >
                      ×
                    </button>
                  </div>
                );
              })}
              <div className="filter-panel-actions">
                <button
                  type="button"
                  className="quiet mini-btn"
                  onClick={() => onCustomize({
                    rowFilters: [
                      ...rowFilters,
                      { id: `${Date.now()}-${rowFilters.length}`, column: columns[0] ?? '', op: 'contains', value: '' },
                    ],
                  })}
                >
                  + Add filter
                </button>
                {(rowFilters.length > 0 || rowSearch.trim() !== '') && (
                  <button
                    type="button"
                    className="quiet mini-btn"
                    onClick={() => onCustomize({ rowFilters: null, rowSearch: null })}
                  >
                    Clear filters
                  </button>
                )}
              </div>
            </div>
          )}

          {customOpen && chart && (
            <div className="customize-panel reveal-card" role="region" aria-label="Chart customization">
              <div className="customize-row">
                <span>Color</span>
                <div className="swatch-row">
                  {QUICK_COLORS.map(sw => (
                    <button
                      key={sw.label}
                      type="button"
                      className={'swatch-btn ' + ((entry.colorOverride ?? '') === sw.value ? 'active' : '')}
                      style={sw.value ? { backgroundColor: sw.value } : undefined}
                      title={sw.label}
                      aria-label={`Color ${sw.label}`}
                      onClick={() => onCustomize({ colorOverride: sw.value || null })}
                    />
                  ))}
                  <input
                    type="color"
                    className="color-picker"
                    value={entry.colorOverride || '#18181b'}
                    aria-label="Pick custom hex color"
                    onChange={e => onCustomize({ colorOverride: e.target.value })}
                  />
                </div>
              </div>
              <div className="customize-row">
                <span>Gradient</span>
                <div className="gradient-preset-row" role="group" aria-label="Gradient presets">
                  {GRADIENT_PRESETS_UI.map(preset => {
                    const active = entry.gradient?.join(',').toLowerCase() === preset.stops.join(',').toLowerCase();
                    return (
                      <button
                        key={preset.id}
                        type="button"
                        className={'gradient-preset-btn ' + (active ? 'active' : '')}
                        style={{ background: `linear-gradient(90deg, ${preset.stops.join(', ')})` }}
                        title={`${preset.label} gradient (${preset.stops.length} stops)`}
                        aria-label={`${preset.label} gradient`}
                        onClick={() => onCustomize({ gradient: [...preset.stops] })}
                      />
                    );
                  })}
                </div>
              </div>
              {entry.gradient && entry.gradient.length >= 2 && (
                <div className="customize-row gradient-controls">
                  <span>Stops</span>
                  <div className="stop-list">
                    {entry.gradient.map((stop, idx) => (
                      <input
                        key={idx}
                        type="color"
                        className="color-picker"
                        value={stop}
                        aria-label={`Gradient stop ${idx + 1}`}
                        onChange={e => {
                          const next = [...(entry.gradient ?? [])];
                          next[idx] = e.target.value;
                          onCustomize({ gradient: next });
                        }}
                      />
                    ))}
                    {entry.gradient.length < 16 && (
                      <button
                        type="button"
                        className="quiet mini-btn"
                        aria-label="Add gradient stop"
                        onClick={() => onCustomize({ gradient: [...(entry.gradient ?? []), entry.gradient?.at(-1) ?? '#2563eb'] })}
                      >
                        + Stop
                      </button>
                    )}
                    {entry.gradient.length > 2 && (
                      <button
                        type="button"
                        className="quiet mini-btn"
                        aria-label="Remove last gradient stop"
                        onClick={() => onCustomize({ gradient: (entry.gradient ?? []).slice(0, -1) })}
                      >
                        −
                      </button>
                    )}
                    <button
                      type="button"
                      className="quiet mini-btn"
                      onClick={() => onCustomize({ gradient: null, gradientDirection: null, gradientSpread: null })}
                    >
                      Clear
                    </button>
                  </div>
                  <select
                    aria-label="Gradient direction"
                    value={entry.gradientDirection ?? ''}
                    onChange={e => onCustomize({ gradientDirection: (e.target.value || null) as 'horizontal' | 'vertical' | 'diagonal' | null })}
                  >
                    <option value="">Auto dir</option>
                    <option value="vertical">Vertical</option>
                    <option value="horizontal">Horizontal</option>
                    <option value="diagonal">Diagonal</option>
                  </select>
                  <select
                    aria-label="Gradient spread"
                    value={entry.gradientSpread ?? ''}
                    onChange={e => onCustomize({ gradientSpread: (e.target.value || null) as 'inside' | 'across' | null })}
                  >
                    <option value="">Auto spread</option>
                    <option value="inside">Inside bar</option>
                    <option value="across">Across bars</option>
                  </select>
                </div>
              )}
              <div className="customize-row">
                <label htmlFor={`sort-${entry.tile}`}>Sort</label>
                <select
                  id={`sort-${entry.tile}`}
                  value={opts.sortOrder ?? 'none'}
                  onChange={e => onCustomize({ displayOptions: { ...opts, sortOrder: e.target.value as ChartDisplayOptions['sortOrder'] } })}
                >
                  <option value="none">Default</option>
                  <option value="desc">Highest first</option>
                  <option value="asc">Lowest first</option>
                  <option value="alpha">A–Z</option>
                </select>
                <label htmlFor={`top-${entry.tile}`}>Top</label>
                <input
                  id={`top-${entry.tile}`}
                  type="number"
                  min={1}
                  max={50}
                  placeholder="All"
                  value={opts.topN ?? ''}
                  onChange={e => onCustomize({ displayOptions: { ...opts, topN: e.target.value ? Math.max(1, Math.min(50, Number(e.target.value))) : undefined } })}
                />
              </div>
              <div className="customize-checks">
                <label className="checkbox">
                  <input type="checkbox" checked={Boolean(opts.showLabels)} onChange={e => onCustomize({ displayOptions: { ...opts, showLabels: e.target.checked } })} />
                  Labels
                </label>
                <label className="checkbox">
                  <input type="checkbox" checked={opts.showLegend ?? true} onChange={e => onCustomize({ displayOptions: { ...opts, showLegend: e.target.checked } })} />
                  Legend
                </label>
                <label className="checkbox">
                  <input type="checkbox" checked={opts.showGrid ?? true} onChange={e => onCustomize({ displayOptions: { ...opts, showGrid: e.target.checked } })} />
                  Grid
                </label>
                <label className="checkbox">
                  <input type="checkbox" checked={opts.smoothLine ?? true} onChange={e => onCustomize({ displayOptions: { ...opts, smoothLine: e.target.checked } })} />
                  Smooth
                </label>
                <button
                  type="button"
                  className="quiet"
                  onClick={() => onCustomize({ colorOverride: null, gradient: null, gradientDirection: null, gradientSpread: null, chartTypeOverride: null, displayOptions: null })}
                >
                  Reset
                </button>
              </div>
            </div>
          )}

          {entry.description && <p className="definition">{entry.description}</p>}
          {entry.message && <p className="empty">{entry.message}</p>}

          {activeFilterCount > 0 && filteredRows.length === 0 ? (
            <div className="empty-filter-state">
              <p className="empty">No returned rows match these filters.</p>
              <button
                type="button"
                className="quiet mini-btn"
                onClick={() => onCustomize({ rowFilters: null, rowSearch: null })}
              >
                Clear filters
              </button>
            </div>
          ) : view === 'chart' && chart ? (
            <div className="widget-chart">
              <Suspense fallback={<div className="chart-skeleton" role="status" aria-label="Loading chart" />}>
                <EChartView widget={chart} minHeight={180} dark={dark} />
              </Suspense>
            </div>
          ) : filteredRows.length > 0 ? (
            <div className="table-scroll" tabIndex={0} aria-label={entry.title + ' table'}>
              <table>
                <thead>
                  <tr>
                    {columns.map(column => (
                      <th key={column} scope="col">{humanize(column)}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {filteredRows.map((row, i) => (
                    <tr key={i}>
                      {columns.map(column => (
                        <td key={column} className={typeof row[column] === 'number' ? 'numeric mono' : undefined}>
                          {formatValue(row[column])}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            !entry.message && <p className="empty">No Oracle records for this scope and reporting period.</p>
          )}
        </div>
      )}
    </article>
  );
}

export default function App() {
  const [customer, setCustomer] = useState<Customer | null>(null);
  const [session, setSession] = useState<'loading' | 'signed-in' | 'required' | 'offline'>('loading');
  const [health, setHealth] = useState<HealthState>({ oracle: null, postgres: false, redis: false, llm: '' });
  const [dashboardId, setDashboardId] = useState<DashboardId>('customer-360');
  const [identifier, setIdentifier] = useState('');
  const [identifierType, setIdentifierType] = useState('cif');
  const [date, setDate] = useState(DEMO_DATE);
  const [lookupError, setLookupError] = useState('');
  const [lookingUp, setLookingUp] = useState(false);
  const [chatOpen, setChatOpen] = useState(false);
  const [navOpen, setNavOpen] = useState(false);
  const [canvasActive, setCanvasActive] = useState(false);
  const [compact, setCompact] = useState(() => window.matchMedia(compactViewport).matches);
  const [prompt, setPrompt] = useState('');
  const [turns, setTurns] = useState<Turn[]>([]);
  const [creditAssessment, setCreditAssessment] = useState<CreditAssessment | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [entries, setEntries] = useState<Entry[]>([]);
  const [openRows, setOpenRows] = useState<Set<string>>(new Set());
  const [sizes, setSizes] = useState<Record<string, Size>>({});
  const [positions, setPositions] = useState<Record<string, Pos>>({});
  const [reveal, setReveal] = useState<{ id: string } | null>(null);
  const [metrics, setMetrics] = useState<Metric[]>([]);
  const [chosenMetric, setChosenMetric] = useState('');
  const [filter, setFilter] = useState('');
  const [activity, setActivity] = useState<QueryResult['trace']>([]);
  const [dark, setDark] = useState(false);
  const [highContrast, setHighContrast] = useState(false);
  const [largeText, setLargeText] = useState(false);
  const [reducedMotion, setReducedMotion] = useState(false);
  const [piiMasked, setPiiMasked] = useState(true);
  const [legalDoc, setLegalDoc] = useState<LegalDocType | null>(null);
  const [profileMenuOpen, setProfileMenuOpen] = useState(false);
  const [overviewCache, setOverviewCache] = useState<
    Record<string, { datasets: Record<string, Dataset>; loading: boolean; error: string }>
  >({});
  const [overviewNonce, setOverviewNonce] = useState(0);
  const [scFilters, setScFilters] = useState<ScorecardFilters>(DEFAULT_SCORECARD_FILTERS);

  const question = useRef<HTMLTextAreaElement>(null);
  const dock = useRef<HTMLButtonElement>(null);
  const navToggle = useRef<HTMLButtonElement>(null);
  const closeNav = useRef<HTMLButtonElement>(null);
  const closeChat = useRef<HTMLButtonElement>(null);
  const log = useRef<HTMLDivElement>(null);
  const conversation = useRef<{ ids: string[]; date: string | null }>({ ids: [], date: null });
  const request = useRef<AbortController | null>(null);

  const dashboard = DASHBOARD_LIST.find(item => item.id === dashboardId) ?? DASHBOARD_LIST[0];
  const displayed = entries.filter(item =>
    item.dashboardId === dashboardId &&
    (item.title + ' ' + (item.tool ?? '')).toLowerCase().includes(filter.trim().toLowerCase()),
  );
  const hasCustomColors = entries.some(item => Boolean(item.gradient?.length || item.colorOverride || (item.seriesColors && Object.keys(item.seriesColors).length)));
  const lastReply = turns.at(-1);
  const bothCollapsed = !navOpen && !chatOpen;
  const hasDashWidgets = Boolean(creditAssessment) || entries.some(entry => entry.dashboardId === dashboardId);
  const drawer = compact && customer ? (chatOpen ? 'assistant' : navOpen ? 'navigation' : null) : null;

  useEffect(() => {
    void fetchJson<{ authenticated: boolean }>('/auth/me')
      .then(data => setSession(data.authenticated ? 'signed-in' : 'required'))
      .catch(() => setSession('offline'));
    void fetchJson<{ services: Record<string, string> }>('/health')
      .then(data => {
        const s = data.services ?? {};
        setHealth({
          oracle: (s.reporting_backend === 'postgres' ? s.reporting : s.oracle ?? '').startsWith('connected'),
          reportingBackend: s.reporting_backend,
          snapshotAt: s.snapshot_at,
          postgres: (s.postgres ?? '').startsWith('connected'),
          redis: (s.redis ?? '').startsWith('connected'),
          llm: s.llm ?? '',
        });
      })
      .catch(() => setHealth({ oracle: false, postgres: false, redis: false, llm: '' }));
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    setMetrics([]);
    void fetchJson<{ metrics: Metric[]; scope_label?: string }>('/dashboards/' + dashboardId + '/metrics', { signal: controller.signal })
      .then(data => {
        setMetrics(data.metrics);
      })
      .catch(() => {});
    return () => controller.abort();
  }, [dashboardId]);

  const overviewKey = customer ? `${dashboardId}:${customer.date}` : '';
  const activeOverview = overviewKey ? overviewCache[overviewKey] : undefined;

  useEffect(() => {
    if (!customer || !canvasActive || dashboardId === 'customer-360' || customer.demo) return;
    const key = `${dashboardId}:${customer.date}`;
    const existing = overviewCache[key];
    if (existing && (existing.loading || (!existing.error && Object.keys(existing.datasets).length > 0))) return;
    const controller = new AbortController();
    setOverviewCache(current => ({
      ...current,
      [key]: { datasets: current[key]?.datasets ?? {}, loading: true, error: '' },
    }));
    const query = new URLSearchParams({ as_of_date: customer.date });
    if (dashboardId === 'rm' && customer.cif) query.set('cif', customer.cif);
    void fetchJson<{ datasets: Record<string, Dataset>; source: string }>(
      `/dashboards/${dashboardId}/overview?${query.toString()}`,
      { signal: controller.signal },
    )
      .then(data => {
        if (controller.signal.aborted) return;
        setOverviewCache(current => ({
          ...current,
          [key]: {
            datasets: data.datasets ?? {},
            loading: false,
            error: data.source === 'unavailable' ? 'Live Oracle snapshot is currently unavailable.' : '',
          },
        }));
      })
      .catch(err => {
        if (controller.signal.aborted) return;
        setOverviewCache(current => ({
          ...current,
          [key]: {
            datasets: {},
            loading: false,
            error: err instanceof Error ? err.message : 'Could not load dashboard overview.',
          },
        }));
      });
    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [customer, canvasActive, dashboardId, overviewNonce]);

  useEffect(() => {
    const query = window.matchMedia(compactViewport);
    const change = (event: MediaQueryListEvent) => {
      setCompact(event.matches);
      if (event.matches) setNavOpen(false);
    };
    query.addEventListener('change', change);
    return () => query.removeEventListener('change', change);
  }, []);

  useEffect(() => {
    if (drawer === 'navigation') closeNav.current?.focus();
    if (drawer === 'assistant') closeChat.current?.focus();
  }, [drawer]);

  useEffect(() => {
    if (chatOpen && log.current) {
      log.current.scrollTo({ top: log.current.scrollHeight, behavior: reducedMotion ? 'auto' : 'smooth' });
    }
  }, [chatOpen, turns.length, busy, reducedMotion]);

  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light';
    document.documentElement.dataset.contrast = highContrast ? 'high' : 'normal';
    document.documentElement.dataset.textSize = largeText ? 'large' : 'normal';
    document.documentElement.dataset.motion = reducedMotion ? 'reduced' : 'full';
  }, [dark, highContrast, largeText, reducedMotion]);

  function resetConversation() {
    request.current?.abort();
    request.current = null;
    conversation.current = { ids: [], date: null };
    setTurns([]);
    setCreditAssessment(null);
    setPrompt('');
    setFilter('');
    setChosenMetric('');
    setError('');
    setActivity([]);
    setBusy(false);
  }

  function clearBoard() {
    setCreditAssessment(null);
    setEntries(current => current.filter(item => item.dashboardId !== dashboardId));
    setSizes({});
    setPositions({});
    setReveal(null);
    setFilter('');
  }

  function resetAllColors() {
    setEntries(current =>
      current.map(item => ({ ...item, colorOverride: undefined, gradient: undefined, gradientDirection: undefined, gradientSpread: undefined, seriesColors: undefined })),
    );
  }

  function openCustomer(nextCustomer: Customer) {
    resetConversation();
    setEntries([]);
    setOpenRows(new Set());
    setSizes({});
    setPositions({});
    setReveal(null);
    setNavOpen(false);
    setChatOpen(false);
    setCanvasActive(false);
    setCustomer(nextCustomer);
  }

  async function lookup() {
    const id = identifier.trim();
    if (!/^(?=.*[0-9])[A-Za-z0-9-]{1,64}$/.test(id) || !date) {
      setLookupError('Enter a valid CIF or account number and reporting date.');
      return;
    }
    setLookingUp(true);
    setLookupError('');
    try {
      const data = await fetchJson<{
        verified: boolean;
        cust_no: string;
        as_of_date: string;
        profile: Record<string, string | number | null> | null;
      }>('/search/resolve', {
        method: 'POST',
        body: JSON.stringify({ identifier: id, id_type: identifierType, as_of_date: date }),
      });
      if (!data.verified || !data.profile) throw new Error('The reporting database could not verify this customer.');
      openCustomer({
        cif: data.cust_no,
        date: data.as_of_date,
        demo: false,
        name: String(data.profile.cust_name || 'Customer ' + data.cust_no),
        segment: String(data.profile.business_segment || ''),
        branch: String(data.profile.cif_branch || ''),
        accountHint: identifierType === 'account_no' ? id.slice(-4) : undefined,
      });
    } catch (err) {
      setLookupError(err instanceof Error ? err.message : 'Customer lookup failed.');
    } finally {
      setLookingUp(false);
    }
  }

  function openDemo() {
    setDate(DEMO_DATE);
    openCustomer({ cif: DEMO.cif, name: DEMO.customerName, date: DEMO_DATE, segment: DEMO.segment, demo: true });
  }

  function minimize() {
    setChatOpen(false);
    requestAnimationFrame(() => dock.current?.focus({ preventScroll: true }));
  }

  function openAssistant() {
    if (compact) setNavOpen(false);
    setChatOpen(true);
    if (!compact) requestAnimationFrame(() => question.current?.focus({ preventScroll: true }));
  }

  function hideNavigation() {
    setNavOpen(false);
    requestAnimationFrame(() => navToggle.current?.focus({ preventScroll: true }));
  }

  function switchCustomer() {
    resetConversation();
    setEntries([]);
    setOpenRows(new Set());
    setSizes({});
    setPositions({});
    setIdentifier('');
    setProfileMenuOpen(false);
    setCanvasActive(false);
    setNavOpen(false);
    setChatOpen(false);
    setCustomer(null);
  }

  function applyUiActions(actions: UiAction[], newestTiles: string[]) {
    if (!actions.length) return;
    const latestTile = entries.filter(entry => entry.dashboardId === dashboardId).at(-1)?.tile;

    const matchTargets = (entry: Entry, action: UiAction): boolean => {
      if (entry.dashboardId !== dashboardId) return false;
      if (action.scope === 'all') return true;
      if (action.scope === 'widgets' && action.target_ids?.length) {
        return action.target_ids.some(tid => entry.tile === tid || entry.id === tid || entry.metric_id === tid);
      }
      if (action.target_hint && action.target_hint.length >= 3) {
        const words = action.target_hint.toLowerCase().split(/\s+/).filter(w => w.length >= 3);
        const title = entry.title.toLowerCase();
        if (words.some(w => title.includes(w))) return true;
      }
      if (action.scope === 'latest') {
        if (newestTiles.length) return newestTiles.includes(entry.tile);
        return entry.tile === latestTile;
      }
      return false;
    };

    for (const action of actions) {
      if (action.type === 'set_theme') {
        setDark(action.value === 'dark');
      } else if (action.type === 'set_accessibility') {
        if (action.key === 'highContrast') setHighContrast(Boolean(action.value));
        if (action.key === 'reducedMotion') setReducedMotion(Boolean(action.value));
      } else if (action.type === 'set_pii_mask') {
        setPiiMasked(Boolean(action.value));
      } else if (action.type === 'reset_colors') {
        resetAllColors();
      } else if (action.type === 'clear_board') {
        clearBoard();
      } else if (action.type === 'switch_dashboard' && action.dashboard_id) {
        const target = action.dashboard_id as DashboardId;
        if (DASHBOARD_LIST.some(d => d.id === target) && target !== dashboardId) {
          setCreditAssessment(null);
          conversation.current = { ids: [], date: null };
          setDashboardId(target);
        }
      } else if (action.type === 'set_gradient' && action.palette) {
        const stops = action.palette.filter(value => /^#[0-9a-f]{6}$/i.test(value)).slice(0, 16);
        if (stops.length < 2) continue;
        setEntries(current => current.map(e => matchTargets(e, action)
          ? {
              ...e,
              gradient: stops,
              gradientDirection: action.direction,
              gradientSpread: action.spread,
              colorOverride: undefined,
              seriesColors: undefined,
              chartTypeOverride: e.chartTypeOverride === 'table' ? undefined : e.chartTypeOverride,
              view: e.view === 'table' ? 'bar' : e.view,
            }
          : e));
      } else if (action.type === 'set_palette' && action.palette?.length) {
        const pal = action.palette;
        setEntries(current =>
          current.map((e, idx) => ({
            ...e,
            colorOverride: pal[idx % pal.length],
            gradient: undefined,
            seriesColors: undefined,
            chartTypeOverride: e.chartTypeOverride === 'table' ? undefined : e.chartTypeOverride,
          })),
        );
      } else if (action.type === 'set_widget_color' || action.type === 'set_all_colors') {
        const hex = action.color;
        if (!hex) continue;
        setEntries(current => {
          const hit = current.some(e => matchTargets(e, action));
          return current.map((e, idx) => {
            const shouldApply = action.type === 'set_all_colors'
              ? true
              : hit
                ? matchTargets(e, action)
                : action.scope !== 'widgets' && idx === current.length - 1 && e.dashboardId === dashboardId;
            return shouldApply ? { ...e, colorOverride: hex, gradient: undefined, seriesColors: undefined } : e;
          });
        });
      } else if (action.type === 'set_series_color' && action.color) {
        const sIdx = action.series_index ?? 0;
        const hex = action.color;
        setEntries(current =>
          current.map(e =>
            matchTargets(e, action)
              ? { ...e, seriesColors: { ...(e.seriesColors ?? {}), [sIdx]: hex } }
              : e,
          ),
        );
      } else if (action.type === 'set_chart_type' && action.chart_type) {
        const nextType = action.chart_type;
        setEntries(current => {
          const hit = current.some(e => matchTargets(e, action));
          return current.map((e, idx) => {
            const apply = hit ? matchTargets(e, action) : action.scope !== 'widgets' && idx === current.length - 1 && e.dashboardId === dashboardId;
            return apply ? { ...e, chartTypeOverride: nextType } : e;
          });
        });
      } else if (action.type === 'set_chart_option' && action.option) {
        const opt = action.option;
        const val = action.value;
        setEntries(current => {
          const hit = current.some(e => matchTargets(e, action));
          return current.map((e, idx) => {
            const apply = hit ? matchTargets(e, action) : action.scope !== 'widgets' && idx === current.length - 1 && e.dashboardId === dashboardId;
            if (!apply) return e;
            if (opt === 'reset') return { ...e, displayOptions: undefined };
            const prev = e.displayOptions ?? {};
            if (opt === 'excludeSeries' && typeof val === 'string') {
              return { ...e, displayOptions: { ...prev, excludeSeries: [...(prev.excludeSeries ?? []), val] } };
            }
            return { ...e, displayOptions: { ...prev, [opt]: val } };
          });
        });
      } else if (action.type === 'set_widget_size' && action.size) {
        const isFull = action.size === 'full';
        setEntries(current =>
          current.map(e => (matchTargets(e, action) ? { ...e, forceFull: isFull } : e)),
        );
      } else if (action.type === 'rename_widget' && typeof action.value === 'string') {
        const nextTitle = action.value;
        setEntries(current => {
          const hit = current.some(e => matchTargets(e, action));
          return current.map((e, idx) =>
            (hit ? matchTargets(e, action) : action.scope !== 'widgets' && idx === current.length - 1 && e.dashboardId === dashboardId)
              ? { ...e, title: nextTitle }
              : e,
          );
        });
      } else if (action.type === 'remove_widget') {
        setEntries(current => current.filter(e => !matchTargets(e, action)));
      }
    }
  }

  function selectDashboard(id: DashboardId) {
    setCanvasActive(true);
    if (compact && navOpen) hideNavigation();
    if (id === dashboardId) return;
    resetConversation();
    setDashboardId(id);
    setReveal(null);
  }

  function changeDate() {
    if (!customer || !date || date === customer.date) return;
    resetConversation();
    conversation.current = { ids: [], date };
    setEntries([]);
    setPositions({});
    setCustomer({ ...customer, date });
  }

  function buildEntriesFromResult(
    result: QueryResult,
    targetDash: DashboardId,
    submitted: string,
    activeCustomer: Customer,
  ): Entry[] {
    const view: Dataset['view'] = /\b(?:table|ledger)\b/i.test(submitted)
      ? 'table'
      : /\bhorizontal\s+bar\b/i.test(submitted)
        ? 'horizontal-bar'
        : /\bstacked\s+bar\b/i.test(submitted)
          ? 'stacked-bar'
          : /\b(?:line|trend)\s+chart\b/i.test(submitted)
            ? 'line'
            : /\b(?:pie|donut)\s+chart\b/i.test(submitted)
              ? 'donut'
              : /\b(?:bar chart|chart|plot|graph)\b/i.test(submitted)
                ? 'bar'
                : undefined;

    if (activeCustomer.demo) {
      return result.widget_ids.map(id => {
        const template = TEMPLATES[id];
        const rows = template && result.as_of_date === DEMO_DATE
          ? template.tableRows.map(row => Object.fromEntries(template.tableColumns.map((col, i) => [col, row[i] ?? null])))
          : [];
        return {
          id,
          dashboardId: targetDash,
          tile: `${targetDash}:${id}/${result.as_of_date}`,
          title: template?.title ?? metrics.find(metric => metric.id === id)?.title ?? humanize(id),
          source: 'demo' as const,
          rows,
          as_of_date: result.as_of_date,
          view,
          message: rows.length ? undefined : 'No demo snapshot for this metric and date.',
        };
      });
    }

    const fromDatasets = Object.entries(result.datasets).map(([id, data]) => ({
      id,
      dashboardId: targetDash,
      tile: `${targetDash}:${id}/${data.as_of_date || result.as_of_date}`,
      ...data,
      view: view ?? data.view,
    }));
    const existingIds = new Set(fromDatasets.map(d => d.id));
    const extras = (result.custom_widgets ?? [])
      .filter(cw => cw.id && !existingIds.has(cw.id))
      .map(cw => ({
        id: cw.id!,
        dashboardId: targetDash,
        tile: `${targetDash}:${cw.id}/${cw.as_of_date || result.as_of_date}`,
        ...cw,
        is_custom: true,
        view: view ?? cw.view,
      }));
    return [...fromDatasets, ...extras];
  }

  async function ask(text = prompt, ids: string[] = []) {
    const submitted = text.trim();
    if (!customer || request.current || (!submitted && !ids.length)) return;
    const controller = new AbortController();
    request.current = controller;
    setBusy(true);
    setError('');
    setPrompt('');
    setActivity([]);
    const label = submitted || ids.map(id => metrics.find(item => item.id === id)?.title ?? humanize(id)).join(', ');
    setTurns(current => [...current, { actor: 'You', text: label }]);
    setNavOpen(false);

    const historyPayload = turns.slice(-10).map(t => ({
      role: t.actor === 'You' ? 'user' : 'assistant',
      content: t.text,
    }));
    const activeWidgetsPayload = entries
      .filter(e => e.dashboardId === dashboardId)
      .slice(-60)
      .map(e => ({ id: e.id, title: e.title, metric_id: e.metric_id ?? e.id, tile_id: e.tile, as_of_date: e.as_of_date }));

    try {
      const result = await fetchJson<QueryResult>(customer.demo ? '/assistant/demo' : '/assistant/query', {
        method: 'POST',
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(95000)]),
        body: JSON.stringify({
          prompt: submitted,
          dashboard_id: dashboardId,
          cif: customer.cif,
          demo: customer.demo,
          as_of_date: conversation.current.date ?? customer.date,
          metric_ids: ids,
          previous_metric_ids: conversation.current.ids,
          conversation_history: historyPayload,
          active_widgets: activeWidgetsPayload,
        }),
      });
      if (request.current !== controller) return;
      if (result.credit_assessment) {
        setCreditAssessment(result.credit_assessment);
        setCanvasActive(true);
        setReveal({ id: '__credit_capacity__' });
      }
      if (result.as_of_date !== customer.date && !result.credit_assessment) setCreditAssessment(null);
      if (result.widget_ids.length) {
        conversation.current = { ids: result.widget_ids, date: result.as_of_date };
      }

      const built = buildEntriesFromResult(result, dashboardId, submitted, customer);
      const newTiles = built.map(item => item.tile);

      if (built.length) {
        setCanvasActive(true);
        setEntries(current => {
          const merged = new Map(current.map(entry => [entry.tile, entry]));
          built.forEach(entry => {
            const prev = merged.get(entry.tile);
            merged.set(entry.tile, prev
              ? {
                  ...entry,
                  colorOverride: prev.colorOverride,
                  gradient: prev.gradient,
                  gradientDirection: prev.gradientDirection,
                  gradientSpread: prev.gradientSpread,
                  seriesColors: prev.seriesColors,
                  chartTypeOverride: entry.view ? undefined : prev.chartTypeOverride,
                  displayOptions: prev.displayOptions,
                  rowFilters: prev.rowFilters,
                  rowSearch: prev.rowSearch,
                }
              : entry);
          });
          return [...merged.values()];
        });
        setReveal({ id: built[0].tile });
        setOpenRows(current => new Set([...current, ...newTiles]));
        setFilter('');
      }

      if (result.ui_actions?.length) {
        applyUiActions(result.ui_actions, newTiles);
      }

      setActivity(result.trace);
      setTurns(current => [
        ...current,
        {
          actor: 'Assistant',
          mode: result.mode,
          text:
            customer.demo && built.length && result.as_of_date !== DEMO_DATE
              ? `I don’t have a demo snapshot for ${result.as_of_date}. The demo date is ${DEMO_DATE}.`
              : result.summary || 'Updated the workspace.',
        },
      ]);
    } catch (err) {
      if (request.current !== controller) return;
      const note = err instanceof DOMException && err.name === 'TimeoutError'
        ? 'This query timed out. Try narrowing the request or asking for one metric at a time.'
        : err instanceof Error ? err.message : 'The banking service could not complete the request.';
      setError(note);
      setPrompt(submitted);
      setTurns(current => [...current, { actor: 'Assistant', text: note }]);
    } finally {
      if (request.current === controller) {
        request.current = null;
        setBusy(false);
      }
    }
  }

  const dateInput = (id: string) => (
    <input
      id={id}
      type="date"
      value={date}
      readOnly={customer?.demo}
      onChange={e => setDate(e.target.value)}
      required
    />
  );

  const dashboardSelect = (id: string) => (
    <select id={id} value={dashboardId} onChange={e => selectDashboard(e.target.value as DashboardId)}>
      {DASHBOARD_LIST.map(item => (
        <option key={item.id} value={item.id}>{item.tabLabel}</option>
      ))}
    </select>
  );

  if (!customer) {
    return (
      <main className="gate">
        <button
          type="button"
          className="icon-button floating-theme-gate"
          aria-label={dark ? 'Switch to light mode' : 'Switch to dark mode'}
          title={dark ? 'Switch to light mode' : 'Switch to dark mode'}
          onClick={() => setDark(v => !v)}
        >
          {dark ? <Sun size={16} aria-hidden="true" /> : <Moon size={16} aria-hidden="true" />}
        </button>
        <div className="gate-shell reveal-card glass-sheen">
          {(lookingUp || session === 'loading') && <span className="busy-beam" aria-hidden="true" />}
          <aside className="gate-aside">
            <Brand variant="gate" />
            <div>
              <h1>Customer 360</h1>
              <p>Enter a verified CIF or account number to inspect live Oracle records and converse with your banking analyst.</p>
            </div>
            <div className="connection-list">
              <div className="connection">
                <span className={'status-dot ' + (health.oracle ? 'live' : '')} />
                <span>{health.reportingBackend === 'postgres' ? 'Local snapshot' : 'Oracle'} {health.oracle === null ? 'checking' : health.oracle ? 'ready' : 'unavailable'}</span>
              </div>
              <div className="connection">
                <span className={'status-dot ' + (health.postgres ? 'live' : '')} />
                <span>pgvector {health.postgres ? 'ready' : 'offline'}</span>
              </div>
              <div className="connection">
                <span className={'status-dot ' + (health.redis ? 'live' : '')} />
                <span>Redis {health.redis ? 'ready' : 'offline'}</span>
              </div>
            </div>
          </aside>

          <section className="gate-form" aria-labelledby="lookup-title">
            <div>
              <h2 id="lookup-title">Account lookup</h2>
              <p>Customer names alone cannot resolve accounts. Use a CIF or account number.</p>
            </div>

            {session === 'required' && (
              <div className="signin">
                <span>Sign in to access live records.</span>
                <a className="button primary" href="/api/auth/login">Sign in</a>
              </div>
            )}

            <form onSubmit={e => { e.preventDefault(); void lookup(); }}>
              <div className="field">
                <label htmlFor="lookup-type">Identifier type</label>
                <select id="lookup-type" value={identifierType} onChange={e => setIdentifierType(e.target.value)}>
                  <option value="cif">Customer ID (CIF)</option>
                  <option value="account_no">Account number</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="identifier">{identifierType === 'cif' ? 'Customer ID (CIF)' : 'Account number'}</label>
                <input
                  id="identifier"
                  className="mono"
                  placeholder={identifierType === 'cif' ? 'Enter customer number' : 'Enter account number'}
                  value={identifier}
                  maxLength={64}
                  autoComplete="off"
                  onChange={e => setIdentifier(e.target.value)}
                  required
                />
              </div>
              <div className="lookup-options">
                <div className="field"><label htmlFor="lookup-date">Reporting date</label>{dateInput('lookup-date')}</div>
                <div className="field"><label htmlFor="lookup-dashboard">Dashboard</label>{dashboardSelect('lookup-dashboard')}</div>
              </div>
              {lookupError && <p className="form-error" role="alert">{lookupError}</p>}
              <div className="gate-actions">
                <button type="submit" className="primary" disabled={lookingUp || session !== 'signed-in' || !identifier.trim() || !date}>
                  {lookingUp ? 'Verifying in Oracle…' : 'Open workspace'}
                </button>
                <button type="button" disabled={lookingUp} onClick={openDemo}>Open demo</button>
              </div>
            </form>

            <div className="gate-legal">
              <button type="button" className="link-button" onClick={() => setLegalDoc('privacy')}>Privacy</button>
              <span>·</span>
              <button type="button" className="link-button" onClick={() => setLegalDoc('terms')}>Terms</button>
              <span>·</span>
              <button type="button" className="link-button" onClick={() => setLegalDoc('cookies')}>Cookies</button>
            </div>
          </section>
        </div>
        {legalDoc && <LegalModal doc={legalDoc} onClose={() => setLegalDoc(null)} />}
      </main>
    );
  }

  const tiles = displayed.map(entry => ({
    id: entry.tile,
    title: entry.title,
    ...tileDimensions(entry),
    content: (
      <Result
        key={entry.tile + (entry.chartTypeOverride ?? entry.view ?? '')}
        entry={entry}
        open={openRows.has(entry.tile)}
        dark={dark}
        onToggle={() =>
          setOpenRows(current => {
            const next = new Set(current);
            if (next.has(entry.tile)) next.delete(entry.tile);
            else next.add(entry.tile);
            return next;
          })
        }
        onToggleChartType={nextType => {
          setEntries(current =>
            current.map(e => (e.tile === entry.tile ? { ...e, chartTypeOverride: nextType } : e)),
          );
        }}
        onCustomize={patch => {
          setEntries(current =>
            current.map(e => {
              if (e.tile !== entry.tile) return e;
              return {
                ...e,
                colorOverride: patch.gradient ? undefined : (patch.colorOverride === undefined ? e.colorOverride : (patch.colorOverride ?? undefined)),
                gradient: patch.gradient !== undefined ? (patch.gradient ?? undefined) : (patch.colorOverride === undefined ? e.gradient : undefined),
                gradientDirection: patch.gradientDirection !== undefined ? (patch.gradientDirection ?? undefined) : (patch.colorOverride !== undefined ? undefined : e.gradientDirection),
                gradientSpread: patch.gradientSpread !== undefined ? (patch.gradientSpread ?? undefined) : (patch.colorOverride !== undefined ? undefined : e.gradientSpread),
                seriesColors: (patch.colorOverride === null || patch.gradient) ? undefined : e.seriesColors,
                chartTypeOverride: patch.chartTypeOverride === undefined ? e.chartTypeOverride : (patch.chartTypeOverride ?? undefined),
                displayOptions: patch.displayOptions === undefined ? e.displayOptions : (patch.displayOptions ?? undefined),
                rowFilters: patch.rowFilters === undefined ? e.rowFilters : (patch.rowFilters ?? undefined),
                rowSearch: patch.rowSearch === undefined ? e.rowSearch : (patch.rowSearch ?? undefined),
              };
            }),
          );
        }}
        onRemove={() => {
          setEntries(current => current.filter(item => item.tile !== entry.tile));
          setSizes(current => {
            const next = { ...current };
            delete next[entry.tile];
            return next;
          });
        }}
      />
    ),
  }));

  if (creditAssessment && dashboardId === 'customer-360' && 'credit repayment capacity'.includes(filter.trim().toLowerCase())) {
    tiles.unshift({ id: '__credit_capacity__', title: 'Credit & Repayment Capacity', wide: true, height: 640,
      content: <CreditCapacityWidget key={JSON.stringify(creditAssessment)} assessment={creditAssessment} busy={busy} onSimulate={text => void ask(text)} /> });
  }

  const analystInitials = customer.name
    .replace(/^(mr|mrs|ms|dr)\.?\s+/i, '')
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map(p => p[0] ?? '')
    .join('')
    .toUpperCase() || 'CT';

  return (
    <div className="shell" data-navigation={navOpen} data-assistant={chatOpen}>
      {!drawer && <a className="skip" href="#workspace">Skip to workspace</a>}

      {drawer && (
        <button
          type="button"
          className="drawer-backdrop"
          tabIndex={-1}
          aria-hidden="true"
          onClick={drawer === 'assistant' ? minimize : hideNavigation}
        />
      )}

      <aside
        id="dashboard-navigation"
        className="rail"
        data-open={navOpen}
        aria-hidden={!navOpen}
        inert={!navOpen}
        role={compact && navOpen ? 'dialog' : undefined}
        aria-modal={(compact && navOpen) || undefined}
        aria-label="Dashboards"
        onKeyDown={event => {
          if (event.key === 'Escape' && navOpen) hideNavigation();
        }}
      >
        <div className="rail-head">
          <Brand />
          <button
            type="button"
            ref={closeNav}
            className="icon-button quiet"
            aria-label="Collapse sidebar"
            title="Collapse sidebar"
            onClick={hideNavigation}
          >
            <PanelLeftClose size={16} aria-hidden="true" />
          </button>
        </div>

        <nav aria-label="Dashboards">
          {([
            ['customer', 'Customer'],
            ['relationship-manager', 'RM Portfolio'],
            ['bank', 'Bank-wide'],
          ] as const).map(([scopeKey, heading]) => (
            <div className="nav-group" key={scopeKey}>
              <span className="nav-group-label">{heading}</span>
              {DASHBOARD_LIST.filter(item => item.scope === scopeKey).map(item => {
                const index = DASHBOARD_LIST.indexOf(item);
                const Icon = DASHBOARD_ICONS[index] ?? LayoutGrid;
                return (
                  <button
                    type="button"
                    key={item.id}
                    aria-current={canvasActive && item.id === dashboardId ? 'page' : undefined}
                    onClick={() => selectDashboard(item.id)}
                  >
                    <Icon size={15} aria-hidden="true" />
                    <span>{item.tabLabel}</span>
                  </button>
                );
              })}
            </div>
          ))}
        </nav>

        <div className="rail-footer">
          <div className="rail-status">
            <span className={'status-dot ' + (!customer.demo && health.oracle ? 'live' : '')} />
            <span>{customer.demo ? 'Demo snapshot' : health.reportingBackend === 'postgres' ? (health.oracle ? 'PostgreSQL snapshot' : 'Snapshot unavailable') : health.oracle ? 'Oracle ADWHS' : 'Oracle offline'}</span>
          </div>
          <small className="mono" title="Application release">Build 2026.12.23.5</small>
          {!customer.demo && health.snapshotAt && <small title={health.snapshotAt}>Snapshot {health.snapshotAt.slice(0, 10)}</small>}

          <div className="profile-menu-wrap">
            <button
              type="button"
              className="profile-trigger"
              aria-expanded={profileMenuOpen}
              onClick={() => setProfileMenuOpen(v => !v)}
            >
              <span className="mini-avatar" aria-hidden="true">{analystInitials}</span>
              <span className="profile-trigger-text">
                <strong className="mono">CIF {customer.cif}</strong>
                <small>{customer.demo ? 'Demo' : 'Live session'}</small>
              </span>
            </button>

            {profileMenuOpen && (
              <div className="settings-panel reveal-card" role="menu">
                <div className="settings-group">
                  <span className="settings-label">Appearance</span>
                  <label className="checkbox">
                    <input type="checkbox" checked={dark} onChange={e => setDark(e.target.checked)} />
                    Dark wave mode
                  </label>
                </div>
                <div className="settings-group">
                  <span className="settings-label">Accessibility</span>
                  <label className="checkbox">
                    <input type="checkbox" checked={highContrast} onChange={e => setHighContrast(e.target.checked)} />
                    High contrast
                  </label>
                  <label className="checkbox">
                    <input type="checkbox" checked={largeText} onChange={e => setLargeText(e.target.checked)} />
                    Larger text
                  </label>
                  <label className="checkbox">
                    <input type="checkbox" checked={reducedMotion} onChange={e => setReducedMotion(e.target.checked)} />
                    Reduce motion
                  </label>
                </div>
                <div className="settings-actions">
                  <button type="button" onClick={switchCustomer}>Switch customer</button>
                  <div className="legal-links">
                    <button type="button" className="link-button" onClick={() => { setProfileMenuOpen(false); setLegalDoc('privacy'); }}>Privacy</button>
                    <button type="button" className="link-button" onClick={() => { setProfileMenuOpen(false); setLegalDoc('terms'); }}>Terms</button>
                    <button type="button" className="link-button" onClick={() => { setProfileMenuOpen(false); setLegalDoc('cookies'); }}>Cookies</button>
                  </div>
                  {session === 'signed-in' && (
                    <button
                      type="button"
                      onClick={() => {
                        void fetchJson('/auth/logout', { method: 'POST' })
                          .then(() => {
                            switchCustomer();
                            setSession('required');
                          })
                          .catch(err => setError(String(err)));
                      }}
                    >
                      Sign out
                    </button>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      </aside>

      <main id="workspace" className="workspace" tabIndex={-1} inert={Boolean(drawer)}>
        <header
          className={'slide-topbar ' + (bothCollapsed ? 'is-open' : '')}
          aria-hidden={!bothCollapsed}
          inert={!bothCollapsed}
        >
          {busy && <span className="busy-beam" aria-hidden="true" />}
          <div className="slide-topbar-left">
            <button
              type="button"
              ref={bothCollapsed ? navToggle : undefined}
              className="icon-button quiet"
              aria-expanded={navOpen}
              aria-label="Show dashboards"
              title="Show dashboards"
              onClick={() => {
                if (compact) setChatOpen(false);
                setNavOpen(true);
              }}
            >
              <PanelLeft size={16} aria-hidden="true" />
            </button>
            <img src={rumangoWordmark} alt="Rumango" className="brand-wordmark compact-wordmark topbar-wordmark" />
            <span className="brand-divider topbar-wordmark-sep" aria-hidden="true" />
            <h1>{dashboard.tabLabel}</h1>
          </div>

          <div className="slide-topbar-right">
            {hasDashWidgets && bothCollapsed && (
              <>
                <label className="visually-hidden" htmlFor="ledger-filter">Filter widgets</label>
                <input
                  id="ledger-filter"
                  type="search"
                  placeholder="Find a widget"
                  value={filter}
                  onChange={event => setFilter(event.target.value)}
                />
                {hasCustomColors && (
                  <button type="button" className="quiet" onClick={resetAllColors} title="Return charts to monochrome">
                    <RotateCcw size={13} aria-hidden="true" />
                    Mono
                  </button>
                )}
                <button type="button" className="quiet" onClick={clearBoard}>
                  Clear
                </button>
              </>
            )}
            <button
              type="button"
              className="icon-button quiet theme-toggle-btn"
              aria-label={dark ? 'Switch to light mode' : 'Switch to dark mode'}
              title={dark ? 'Switch to light mode' : 'Switch to dark mode'}
              onClick={() => setDark(v => !v)}
            >
              {dark ? <Sun size={15} aria-hidden="true" /> : <Moon size={15} aria-hidden="true" />}
            </button>
            <button
              type="button"
              ref={bothCollapsed ? dock : undefined}
              className="assistant-toggle topbar-assistant-btn"
              aria-expanded={chatOpen}
              onClick={openAssistant}
            >
              <MessageCircle size={14} aria-hidden="true" />
              <span>Assistant</span>
              {busy && <span className="assistant-pulse" aria-label="Working" />}
            </button>
          </div>
        </header>

        {!bothCollapsed && !navOpen && (
          <div className="floating-pill floating-left">
            <button
              type="button"
              ref={navToggle}
              className="icon-button quiet"
              aria-expanded={navOpen}
              aria-label="Show dashboards"
              title="Show dashboards"
              onClick={() => {
                if (compact) setChatOpen(false);
                setNavOpen(true);
              }}
            >
              <PanelLeft size={16} aria-hidden="true" />
            </button>
          </div>
        )}

        {!bothCollapsed && !chatOpen && (
          <div className="floating-pill floating-right">
            {hasDashWidgets && (
              <>
                <label className="visually-hidden" htmlFor="ledger-filter">Filter widgets</label>
                <input
                  id="ledger-filter"
                  type="search"
                  placeholder="Find a widget"
                  value={filter}
                  onChange={event => setFilter(event.target.value)}
                />
                {hasCustomColors && (
                  <button type="button" className="quiet" onClick={resetAllColors} title="Return charts to monochrome">
                    <RotateCcw size={13} aria-hidden="true" />
                    Mono
                  </button>
                )}
                <button type="button" className="quiet" onClick={clearBoard}>
                  Clear
                </button>
              </>
            )}
            <button
              type="button"
              className="icon-button quiet theme-toggle-btn"
              aria-label={dark ? 'Switch to light mode' : 'Switch to dark mode'}
              title={dark ? 'Switch to light mode' : 'Switch to dark mode'}
              onClick={() => setDark(v => !v)}
            >
              {dark ? <Sun size={15} aria-hidden="true" /> : <Moon size={15} aria-hidden="true" />}
            </button>
            <button
              type="button"
              ref={dock}
              className="assistant-toggle topbar-assistant-btn"
              aria-expanded={chatOpen}
              onClick={openAssistant}
            >
              <MessageCircle size={14} aria-hidden="true" />
              <span>Assistant</span>
              {busy && <span className="assistant-pulse" aria-label="Working" />}
            </button>
          </div>
        )}

        {(error || (!chatOpen && busy)) ? (
          <div className={'request-status floating-status ' + (error ? 'has-error' : '')} role="status">
            {error ? (
              <p className="status-error-text">{error}</p>
            ) : (
              <span className="thinking-row">
                <span>Analyzing reporting data</span>
                <span className="typing-dots" aria-hidden="true"><i /><i /><i /></span>
              </span>
            )}
            {!busy && !chatOpen && (
              <button type="button" className="quiet" onClick={openAssistant}>
                Open chat
              </button>
            )}
          </div>
        ) : (!chatOpen && lastReply?.actor === 'Assistant') ? (
          <button
            type="button"
            className="open-chat-pill floating-status"
            onClick={openAssistant}
          >
            <MessageCircle size={14} aria-hidden="true" />
            <span>Open chat</span>
          </button>
        ) : null}

        {filter.trim() && !displayed.length && entries.some(entry => entry.dashboardId === dashboardId) && (
          <p className="filter-empty floating-filter-empty" role="status">No widgets match this filter.</p>
        )}

        {!canvasActive && !entries.some(entry => entry.dashboardId === dashboardId) ? (
          <section className="blank-canvas" aria-label="Blank workspace">
            <div className="blank-canvas-card reveal-card glass-sheen">
              <div className="brand brand-gate">
                <img src={rumangoWordmark} alt="Rumango" className="brand-wordmark gate-wordmark" />
              </div>
              <p className="blank-canvas-copy">
                Choose a dashboard or ask the Assistant to bring banking insights onto this canvas.
              </p>
              <div className="blank-canvas-actions">
                <button
                  type="button"
                  className="primary"
                  onClick={() => {
                    if (compact) setChatOpen(false);
                    setNavOpen(true);
                  }}
                >
                  <PanelLeft size={14} aria-hidden="true" />
                  Dashboards
                </button>
                <button type="button" onClick={openAssistant}>
                  <MessageCircle size={14} aria-hidden="true" />
                  Ask Assistant
                </button>
              </div>
            </div>
          </section>
        ) : (
          <WidgetBoard
            key={dashboardId + ':' + customer.cif + ':' + customer.demo}
            sizes={sizes}
            positions={positions}
            account={
              dashboardId === 'customer-360' ? (
                <CustomerCard
                  key={customer.cif + customer.date}
                  customer={customer}
                  date={date}
                  masked={piiMasked}
                  onToggleMask={() => setPiiMasked(v => !v)}
                  onDateChange={setDate}
                  onDateApply={changeDate}
                  onSwitch={switchCustomer}
                />
              ) : (
                <DashboardContextCard
                  key={'ctx-' + dashboardId + '-' + customer.date}
                  dashboardId={dashboardId}
                  datasets={activeOverview?.datasets ?? {}}
                  asOfDate={customer.date}
                  date={date}
                  loading={Boolean(activeOverview?.loading)}
                  demo={customer.demo}
                  filters={scFilters}
                  onFiltersChange={patch => setScFilters(cur => ({ ...cur, ...patch }))}
                  onDateChange={setDate}
                  onApply={changeDate}
                  onRefresh={() => {
                    if (!overviewKey) return;
                    setOverviewCache(current => {
                      const next = { ...current };
                      delete next[overviewKey];
                      return next;
                    });
                    setOverviewNonce(n => n + 1);
                  }}
                />
              )
            }
            profileCard={
              dashboardId === 'customer-360' ? (
                <CustomerProfilePanel
                  key={'profile-' + customer.cif + customer.date}
                  customer={customer}
                  masked={piiMasked}
                />
              ) : (
                <DashboardScorecard
                  key={dashboardId + '-' + customer.date}
                  dashboardId={dashboardId}
                  datasets={activeOverview?.datasets ?? {}}
                  asOfDate={customer.date}
                  loading={Boolean(activeOverview?.loading)}
                  error={activeOverview?.error ?? ''}
                  demo={customer.demo}
                  filters={scFilters}
                  onFiltersChange={patch => setScFilters(cur => ({ ...cur, ...patch }))}
                />
              )
            }
            tiles={tiles}
            reveal={reveal}
            onResize={(id, size) => setSizes(current => ({ ...current, [id]: size }))}
            onMove={(id, pos) => setPositions(current => ({ ...current, [id]: pos }))}
          />
        )}
      </main>

      <aside
        id="assistant-panel"
        className="chat"
        data-open={chatOpen}
        aria-hidden={!chatOpen}
        inert={!chatOpen}
        role={compact && chatOpen ? 'dialog' : undefined}
        aria-modal={(compact && chatOpen) || undefined}
        aria-labelledby="chat-title"
        onKeyDown={event => {
          if (event.key === 'Escape' && chatOpen) minimize();
        }}
      >
        <header className="chat-head">
          {busy && <span className="busy-beam" aria-hidden="true" />}
          <div>
            <h2 id="chat-title">Assistant</h2>
            <p className="mono">{dashboard.tabLabel} · {customer.date}</p>
          </div>
          <button
            type="button"
            className="icon-button quiet"
            aria-label={dark ? 'Switch to light mode' : 'Switch to dark mode'}
            title={dark ? 'Switch to light mode' : 'Switch to dark mode'}
            onClick={() => setDark(v => !v)}
          >
            {dark ? <Sun size={15} aria-hidden="true" /> : <Moon size={15} aria-hidden="true" />}
          </button>
          <button
            type="button"
            ref={closeChat}
            className="icon-button quiet minimize"
            aria-label="Hide assistant"
            title="Hide assistant"
            onClick={minimize}
          >
            <PanelRightClose size={16} aria-hidden="true" />
          </button>
        </header>

          <div ref={log} className="conversation" role="log" aria-label="Conversation" aria-live="polite">
            {!turns.length && (
              <div className="intro">
                <h3>Ask anything</h3>
                <p>Query banking reports, request custom charts, ask analytical questions, or recolor any widget.</p>
              </div>
            )}

            {turns.map((turn, index) => (
              <article
                key={index}
                className={'turn ' + (turn.actor === 'You' ? 'analyst' : 'assistant-turn')}
              >
                <strong>{turn.actor}</strong>
                {turn.actor === 'Assistant' ? <AssistantAnswer text={turn.text} /> : <p>{turn.text}</p>}
              </article>
            ))}

            {busy && (
              <div className="thinking-bar" role="status" aria-label="Generating answer">
                <span className="shimmer-track" />
                <span className="thinking-row">
                  <span>Analyzing reporting records</span>
                  <span className="typing-dots" aria-hidden="true"><i /><i /><i /></span>
                </span>
              </div>
            )}

            {!!activity.length && (
              <details className="activity">
                <summary>Trace ({activity.length})</summary>
                <ul>
                  {activity.map((step, index) => (
                    <li key={index}>{step.detail}</li>
                  ))}
                </ul>
              </details>
            )}
          </div>

          <div className="chat-input">
            {!turns.length && (
              <div className="suggestions">
                {dashboard.defaultPrompts
                  .filter(item => !/(?:test safe|weather)/i.test(item))
                  .slice(0, 3)
                  .map(item => (
                    <button
                      key={item}
                      type="button"
                      className="quiet"
                      onClick={() => {
                        void ask(item);
                      }}
                    >
                      {item}
                    </button>
                  ))}
              </div>
            )}

            <form
              className="compose"
              onSubmit={event => {
                event.preventDefault();
                void ask();
              }}
            >
              <label className="visually-hidden" htmlFor="question">Ask a banking question</label>
              <textarea
                ref={question}
                id="question"
                value={prompt}
                maxLength={2000}
                rows={2}
                placeholder="Ask a metric, custom query, or 'show labels, sort desc, color red'…"
                onChange={event => setPrompt(event.target.value)}
                onKeyDown={event => {
                  if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                    event.preventDefault();
                    void ask();
                  }
                }}
              />
              <button
                type="submit"
                className={'primary submit-btn ' + (busy ? 'is-loading' : '')}
                disabled={busy || !prompt.trim()}
                aria-label="Send question"
              >
                {busy ? '…' : <ArrowUp size={15} aria-hidden="true" />}
              </button>
            </form>

            <details className="direct">
              <summary>Metric catalog</summary>
              <div className="catalog">
                <label className="visually-hidden" htmlFor="metric-choice">Approved metric</label>
                <select id="metric-choice" value={chosenMetric} onChange={event => setChosenMetric(event.target.value)}>
                  <option value="">Choose a metric</option>
                  {metrics.map(metric => (
                    <option key={metric.id} value={metric.id}>{metric.title}</option>
                  ))}
                </select>
                <button type="button" disabled={!chosenMetric || busy} onClick={() => void ask('', [chosenMetric])}>
                  Open
                </button>
                <button type="button" disabled={busy} onClick={() => void ask('show everything')}>
                  Open all
                </button>
              </div>
            </details>
          </div>
        </aside>

      {legalDoc && <LegalModal doc={legalDoc} onClose={() => setLegalDoc(null)} />}
    </div>
  );
}
