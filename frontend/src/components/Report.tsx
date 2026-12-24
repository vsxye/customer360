import { OverviewPlot } from './OverviewPlot';
import { CheckReport } from "./CheckReport";
import { WidgetSettings, visibleFields, type WidgetOptions, type WidgetChange } from './WidgetSettings';
import { PagedRows } from './PagedRows';
import { lazy, Suspense, useId, useMemo, useState, type CSSProperties } from 'react';
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronDown, X } from 'lucide-react';
import type { ChartDisplayOptions, ChartType } from '../types/dashboard';
import { formatCell, humanize, makeChart } from '../services/bankingWorkbenchApi';
import { displayColumns, reportDisplay } from '../services/reportDisplay';
import { emptyReportMessage } from '../services/evidence';
import { applyRowFilters, FILTER_OP_LABELS, type RowFilterOp } from '../services/filters';
import type { Entry } from '../services/workspace';

const EChartView = lazy(() => import('./EChartView').then((module) => ({ default: module.EChartView })));

const GRADIENT_PRESETS_UI: { id: string; label: string; stops: string[] }[] = [
  { id: 'sunset', label: 'Sunset', stops: ['#1e1b4b', '#be123c', '#f97316', '#facc15'] },
  { id: 'sunrise', label: 'Sunrise', stops: ['#7c2d12', '#ea580c', '#fbbf24', '#fef3c7'] },
  { id: 'ocean', label: 'Ocean', stops: ['#0f172a', '#1d4ed8', '#0891b2', '#5eead4'] },
  { id: 'aurora', label: 'Aurora', stops: ['#0f766e', '#10b981', '#38bdf8', '#8b5cf6'] },
  { id: 'forest', label: 'Forest', stops: ['#052e16', '#166534', '#10b981', '#a3e635'] },
  { id: 'fire', label: 'Fire', stops: ['#450a0a', '#dc2626', '#f97316', '#fde047'] },
  { id: 'ember', label: 'Ember', stops: ['#450a0a', '#b91c1c', '#ea580c', '#fbbf24'] },
  { id: 'plasma', label: 'Plasma', stops: ['#0d0887', '#7e03a8', '#cc4778', '#f89540', '#f0f921'] },
  { id: 'viridis', label: 'Viridis', stops: ['#440154', '#3b528b', '#21918c', '#5ec962', '#fde725'] },
  {
    id: 'rainbow',
    label: 'Rainbow',
    stops: ['#dc2626', '#ea580c', '#eab308', '#16a34a', '#2563eb', '#7c3aed'],
  },
  {
    id: 'spectrum',
    label: 'Spectrum',
    stops: ['#ef4444', '#f97316', '#facc15', '#22c55e', '#06b6d4', '#6366f1', '#a855f7'],
  },
  {
    id: 'pastel',
    label: 'Pastel',
    stops: ['#fca5a5', '#fdba74', '#fde68a', '#86efac', '#93c5fd', '#c4b5fd'],
  },
  { id: 'ice', label: 'Ice', stops: ['#1e3a8a', '#0284c7', '#38bdf8', '#e0f2fe'] },
  { id: 'twilight', label: 'Twilight', stops: ['#0f172a', '#312e81', '#6d28d9', '#db2777'] },
  { id: 'tropical', label: 'Tropical', stops: ['#0f766e', '#06b6d4', '#84cc16', '#facc15', '#f97316'] },
  { id: 'berry', label: 'Berry', stops: ['#4c0519', '#9f1239', '#db2777', '#c084fc'] },
  { id: 'copper', label: 'Copper', stops: ['#451a03', '#92400e', '#d97706', '#fcd34d'] },
  { id: 'corporate', label: 'Corporate', stops: ['#0f172a', '#1e3a8a', '#0284c7', '#64748b'] },
  { id: 'slate', label: 'Slate', stops: ['#09090b', '#334155', '#64748b', '#cbd5e1'] },
  { id: 'midnight', label: 'Midnight', stops: ['#020617', '#1e1b4b', '#3730a3', '#818cf8'] },
];
const QUICK_COLORS = [
  { label: 'Mono', value: '' },
  { label: 'Red', value: '#dc2626' },
  { label: 'Blue', value: '#2563eb' },
  { label: 'Emerald', value: '#059669' },
  { label: 'Amber', value: '#d97706' },
  { label: 'Purple', value: '#7c3aed' },
];

const chartTypes: [ChartType, string][] = [
  ['bar', 'Bar'],
  ['horizontal-bar', 'Horizontal bar'],
  ['line', 'Line'],
  ['stacked-bar', 'Stacked bar'],
  ['combo', 'Bar and line'],
  ['donut', 'Donut'],
];
const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: 'base' });

export function Result({
  entry,
  expanded,
  open,
  dark,
  onToggle,
  onRemove,
  onCustomize,
}: {
  entry: Entry;
  expanded?:boolean;
  open: boolean;
  dark: boolean;
  onToggle: () => void;
  onRemove: () => void;
  onCustomize: (patch: WidgetChange) => void;
}) {
  const bodyId = useId();
  const [customOpen, setCustomOpen] = useState(false);
  const [simulate, setSimulate] = useState(false);
  const [filterOpen, setFilterOpen] = useState(false);
  const metric = entry.metric_id || entry.id;
  const columns = useMemo(() => displayColumns(entry), [entry.rows, metric]);
  const shown = visibleFields(columns, entry.hiddenColumns);
  const simulated = __C360_TEST_FIXTURE__ && customOpen && simulate && (entry.source === 'demo' || entry.source === 'demo-reporting');
  const cardName =
    metric === 'c360-accounts'
      ? 'Accounts list'
      : metric === 'c360-loan-position'
        ? 'Loan cards'
        : metric === 'c360-products'
          ? 'Products grid'
          : 'KPI grid';
  const gradient =
    entry.gradient?.length && entry.gradient.every((stop) => /^#[a-f0-9]{6}$/i.test(stop))
      ? `linear-gradient(${entry.gradientDirection === 'vertical' ? '180deg' : entry.gradientDirection === 'diagonal' ? '135deg' : '90deg'}, ${entry.gradient.join(', ')})`
      : undefined;
  const accent = {
    borderTop: gradient
      ? '3px solid transparent'
      : entry.colorOverride
        ? '3px solid ' + entry.colorOverride
        : undefined,
    borderImage: gradient ? gradient + ' 1' : undefined,
  };
  const rowFilters = useMemo(() => entry.rowFilters ?? [], [entry.rowFilters]);
  const rowSearch = entry.rowSearch ?? '';
  const activeFilterCount =
    rowFilters.filter((f) => f.column && f.value.trim() !== '').length + (rowSearch.trim() ? 1 : 0);
  const filteredRows = useMemo(
    () => applyRowFilters(entry.rows, rowFilters, rowSearch),
    [entry.rows, rowFilters, rowSearch],
  );
  const { chart, selectedType, tableByDefault, view } = useMemo(
    () => reportDisplay(entry, columns, filteredRows, dark),
    [entry, columns, filteredRows, dark],
  );
  const fallbackChart = useMemo(
    () =>
      chart ||
      makeChart(entry.id, { ...entry, rows: filteredRows }, columns, { dark, chartTypeOverride: 'bar' }),
    [chart, entry, filteredRows, columns, dark],
  );
  const opts: WidgetOptions = entry.displayOptions ?? {};
  const sort = opts.tableSort;
  const orderedRows = useMemo(() => {
    if (!sort) return filteredRows;
    return [...filteredRows].sort((a, b) => {
      const x = a[sort.column],
        y = b[sort.column];
      if (x == null || y == null) return Number(x == null) - Number(y == null);
      const diff =
        typeof x === 'number' && typeof y === 'number' ? x - y : collator.compare(String(x), String(y));
      return sort.direction === 'ascending' ? diff : -diff;
    });
  }, [filteredRows, sort]);
  function sortTable(column: string) {
    const direction = sort?.column === column ? sort.direction : undefined;
    const tableSort =
      direction === 'descending'
        ? undefined
        : { column, direction: direction === 'ascending' ? ('descending' as const) : ('ascending' as const) };
    onCustomize({ displayOptions: { ...opts, tableSort } });
  }
  const columnSamples = useMemo(() => {
    const map: Record<string, string[]> = {};
    if (!filterOpen) return map;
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
  }, [entry.rows, columns, filterOpen]);
  const localCurrency = ['c360-net-position', 'c360-txn-volume'].includes(metric);
  const hasAnyChart = Boolean(fallbackChart);
  const invalidDonut = !chart && selectedType === 'donut';
  const canUseDonut =
    !!fallbackChart &&
    !invalidDonut &&
    fallbackChart.series[0].data.every((n) => n >= 0) &&
    fallbackChart.series[0].data.some((n) => n > 0);
  const rowCount =
    activeFilterCount > 0
      ? `${filteredRows.length} of ${entry.rows.length} rows · filtered`
      : `${entry.rows.length} ${entry.rows.length === 1 ? 'row' : 'rows'}`;

  return (
    <article
      className="entry"
      data-report={entry.id}
      data-view={view}
      data-accent={entry.colorOverride || undefined}
      style={entry.colorOverride ? ({ '--report-accent': entry.colorOverride } as CSSProperties) : undefined}
    >
      <button
        type="button"
        className="entry-title"
        data-header={entry.headerTheme}
        aria-expanded={open}
        aria-controls={open ? bodyId : undefined}
        onClick={onToggle}
      >
        <span className="entry-title-text">
          <strong>{entry.title}</strong>
          {entry.subtitle && <small className="widget-subtitle">{entry.subtitle}</small>}
          <small className="mono">
            As of {entry.as_of_date}
            {localCurrency && ' · LCY'} · {rowCount}
            {entry.row_limit && entry.rows.length >= entry.row_limit ? ' · cap reached' : ''}
            {entry.scope ? ' · ' + humanize(entry.scope) : ''}
          </small>
        </span>
        <span className="entry-end">
          {(entry.colorOverride || entry.gradient?.length) && (
            <span
              className="custom-color-swatch"
              style={{
                backgroundImage: gradient,
                backgroundColor: entry.colorOverride,
              }}
              title={
                entry.gradient?.length
                  ? `${entry.gradient.length}-color gradient`
                  : `Custom color ${entry.colorOverride}`
              }
              aria-label={
                entry.gradient?.length
                  ? `${entry.gradient.length}-color gradient`
                  : `Custom color ${entry.colorOverride}`
              }
            />
          )}
          {entry.is_custom && <span className="source">Custom</span>}
          <ChevronDown aria-hidden="true" className="entry-arrow" size={14} />
        </span>
      </button>

      {open && (
        <div className="entry-body" id={bodyId}>
          <div className="entry-actions">
            {entry.rows.length > 0 && (
              <div className="view-toggle" role="group" aria-label="Result view">
                <button
                  type="button"
                  aria-pressed={view === 'table'}
                  onClick={() =>
                    onCustomize({
                      cardView: false,
                      chartTypeOverride: 'table',
                      displayOptions: view === 'chart' ? { ...opts, lastChart: chart?.chartType } : opts,
                    })
                  }
                >
                  Table
                </button>
                {hasAnyChart && (
                  <button
                    type="button"
                    aria-pressed={view === 'chart'}
                    onClick={() =>
                      onCustomize({
                        cardView: false,
                        chartTypeOverride:
                          view === 'table' && opts.lastChart && (opts.lastChart !== 'donut' || canUseDonut)
                            ? opts.lastChart
                            : (fallbackChart?.chartType ?? 'bar'),
                      })
                    }
                  >
                    Chart
                  </button>
                )}
                <button
                  type="button"
                  aria-pressed={view === 'cards'}
                  title={cardName}
                  onClick={() => onCustomize({ cardView: true })}
                >
                  Cards
                </button>
                {view === 'chart' && chart && (
                  <select
                    aria-label="Chart type"
                    title="Chart type"
                    value={chart.chartType}
                    onChange={(event) => onCustomize({ chartTypeOverride: event.target.value as ChartType })}
                  >
                    {chartTypes.map(([type, label]) => (
                      <option value={type} key={type} disabled={type === 'donut' && !canUseDonut}>
                        {label}
                      </option>
                    ))}
                  </select>
                )}
                {hasAnyChart && entry.rows.length === 1 && !entry.view && !tableByDefault && (
                  <button
                    type="button"
                    aria-pressed={view === 'summary'}
                    onClick={() => onCustomize({ cardView: false, chartTypeOverride: null })}
                  >
                    Summary
                  </button>
                )}
              </div>
            )}
            {entry.rows.length > 0 && <CheckReport key={entry.id} rows={orderedRows} columns={shown} entry={entry} partial={activeFilterCount>0} />}
            {columns.length > 0 && entry.rows.length > 0 && (
              <button
                type="button"
                className={'quiet ' + (activeFilterCount > 0 ? 'filter-btn-active' : '')}
                aria-expanded={filterOpen}
                onClick={() => setFilterOpen((v) => !v)}
              >
                {activeFilterCount > 0 ? `Filter (${activeFilterCount})` : 'Filter'}
              </button>
            )}
            <button
              type="button"
              className="quiet"
              aria-expanded={customOpen}
              onClick={() => {
                setSimulate(false);
                setCustomOpen((v) => !v);
              }}
            >
              Customize
            </button>
            <button
              type="button"
              className="quiet remove-entry"
              title="Remove widget"
              onClick={onRemove}
              aria-label={'Remove ' + entry.title}
            >
              <X size={14} />
            </button>
          </div>

          {!filterOpen && activeFilterCount > 0 && (
            <div className="active-filter-chips" aria-label="Active filters">
              {rowSearch.trim() && (
                <span className="filter-chip">
                  <span>Search: {rowSearch.trim()}</span>
                  <button
                    type="button"
                    aria-label="Clear search filter"
                    onClick={() => onCustomize({ rowSearch: null })}
                  >
                    ×
                  </button>
                </span>
              )}
              {rowFilters
                .filter((f) => f.column && f.value.trim() !== '')
                .map((f) => (
                  <span className="filter-chip" key={f.id}>
                    <span>
                      {humanize(f.column)} {FILTER_OP_LABELS[f.op]} {f.value}
                    </span>
                    <button
                      type="button"
                      aria-label={`Remove filter ${humanize(f.column)}`}
                      onClick={() => onCustomize({ rowFilters: rowFilters.filter((x) => x.id !== f.id) })}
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
                  onChange={(e) => onCustomize({ rowSearch: e.target.value || null })}
                />
              </div>
              {rowFilters.map((f) => {
                const listId = `vals-${entry.tile}-${f.id}`;
                return (
                  <div className="filter-rule-row" key={f.id}>
                    <select
                      aria-label="Filter column"
                      value={f.column}
                      onChange={(e) =>
                        onCustomize({
                          rowFilters: rowFilters.map((x) =>
                            x.id === f.id ? { ...x, column: e.target.value } : x,
                          ),
                        })
                      }
                    >
                      {columns.map((col) => (
                        <option key={col} value={col}>
                          {humanize(col)}
                        </option>
                      ))}
                    </select>
                    <select
                      aria-label="Filter operator"
                      value={f.op}
                      onChange={(e) =>
                        onCustomize({
                          rowFilters: rowFilters.map((x) =>
                            x.id === f.id ? { ...x, op: e.target.value as RowFilterOp } : x,
                          ),
                        })
                      }
                    >
                      {(Object.keys(FILTER_OP_LABELS) as RowFilterOp[]).map((op) => (
                        <option key={op} value={op}>
                          {FILTER_OP_LABELS[op]}
                        </option>
                      ))}
                    </select>
                    <input
                      type="text"
                      list={listId}
                      aria-label="Filter value"
                      placeholder="Value…"
                      value={f.value}
                      onChange={(e) =>
                        onCustomize({
                          rowFilters: rowFilters.map((x) =>
                            x.id === f.id ? { ...x, value: e.target.value } : x,
                          ),
                        })
                      }
                    />
                    <datalist id={listId}>
                      {(columnSamples[f.column] ?? []).map((sample) => (
                        <option key={sample} value={sample} />
                      ))}
                    </datalist>
                    <button
                      type="button"
                      className="quiet mini-btn"
                      aria-label="Remove filter rule"
                      onClick={() => onCustomize({ rowFilters: rowFilters.filter((x) => x.id !== f.id) })}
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
                  onClick={() =>
                    onCustomize({
                      rowFilters: [
                        ...rowFilters,
                        {
                          id: `${Date.now()}-${rowFilters.length}`,
                          column: columns[0] ?? '',
                          op: 'contains',
                          value: '',
                        },
                      ],
                    })
                  }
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

          {customOpen && (
            <div className="customize-panel reveal-card" role="region" aria-label="Widget customization">
              <WidgetSettings
                entry={entry}
                columns={columns}
                rows={filteredRows}
                chartType={chart?.chartType}
                change={onCustomize}
              />
              <div className="customize-row">
                <span>Color</span>
                <div className="swatch-row">
                  {QUICK_COLORS.map((sw) => (
                    <button
                      key={sw.label}
                      type="button"
                      className={
                        'swatch-btn ' +
                        ((sw.value ? entry.colorOverride === sw.value : entry.monochrome) ? 'active' : '')
                      }
                      style={sw.value ? { backgroundColor: sw.value } : undefined}
                      title={sw.label}
                      aria-label={`Color ${sw.label}`}
                      onClick={() => onCustomize({ colorOverride: sw.value || null, monochrome: !sw.value })}
                    />
                  ))}
                  <input
                    type="color"
                    className="color-picker"
                    value={entry.colorOverride || '#18181b'}
                    aria-label="Pick custom hex color"
                    onChange={(e) => onCustomize({ colorOverride: e.target.value })}
                  />
                </div>
              </div>
              {chart && chart.series.length > 1 && (
                <div className="customize-row series-colors">
                  {chart.series.map((series, index) => (
                    <label key={series.name}>
                      <input
                        type="color"
                        value={series.color}
                        className="color-picker"
                        aria-label={'Color for ' + series.name}
                        onChange={(event) =>
                          onCustomize({
                            seriesColors: { ...entry.seriesColors, [index]: event.target.value },
                          })
                        }
                      />
                      {series.name}
                    </label>
                  ))}
                </div>
              )}
              <div className="customize-row">
                <span>Gradient</span>
                <div className="gradient-preset-row" role="group" aria-label="Gradient presets">
                  {GRADIENT_PRESETS_UI.map((preset) => {
                    const active =
                      entry.gradient?.join(',').toLowerCase() === preset.stops.join(',').toLowerCase();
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
                        onChange={(e) => {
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
                        onClick={() =>
                          onCustomize({
                            gradient: [...(entry.gradient ?? []), entry.gradient?.at(-1) ?? '#2563eb'],
                          })
                        }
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
                      onClick={() =>
                        onCustomize({ gradient: null, gradientDirection: null, gradientSpread: null })
                      }
                    >
                      Clear
                    </button>
                  </div>
                  <select
                    aria-label="Gradient direction"
                    value={entry.gradientDirection ?? ''}
                    onChange={(e) =>
                      onCustomize({
                        gradientDirection: (e.target.value || null) as
                          'horizontal' | 'vertical' | 'diagonal' | null,
                      })
                    }
                  >
                    <option value="">Auto dir</option>
                    <option value="vertical">Vertical</option>
                    <option value="horizontal">Horizontal</option>
                    <option value="diagonal">Diagonal</option>
                  </select>
                  <select
                    aria-label="Gradient spread"
                    value={entry.gradientSpread ?? ''}
                    onChange={(e) =>
                      onCustomize({
                        gradientSpread: (e.target.value || null) as 'inside' | 'across' | null,
                      })
                    }
                  >
                    <option value="">Auto spread</option>
                    <option value="inside">Inside bar</option>
                    <option value="across">Across bars</option>
                  </select>
                </div>
              )}
              {hasAnyChart && (
                <>
                  <div className="customize-row">
                    <label htmlFor={`sort-${entry.tile}`}>Sort</label>
                    <select
                      id={`sort-${entry.tile}`}
                      value={opts.sortOrder ?? 'none'}
                      onChange={(e) =>
                        onCustomize({
                          displayOptions: {
                            ...opts,
                            sortOrder: e.target.value as ChartDisplayOptions['sortOrder'],
                          },
                        })
                      }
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
                      onChange={(e) =>
                        onCustomize({
                          displayOptions: {
                            ...opts,
                            topN: e.target.value
                              ? Math.max(1, Math.min(50, Number(e.target.value)))
                              : undefined,
                          },
                        })
                      }
                    />
                  </div>
                  <div className="customize-checks">
                    <label className="checkbox">
                      <input
                        type="checkbox"
                        checked={
                          opts.showLabels ??
                          (chart?.chartType === 'horizontal-bar' && chart.series.length === 1)
                        }
                        onChange={(e) =>
                          onCustomize({ displayOptions: { ...opts, showLabels: e.target.checked } })
                        }
                      />
                      Labels
                    </label>
                    <label className="checkbox">
                      <input
                        type="checkbox"
                        checked={opts.showLegend ?? true}
                        onChange={(e) =>
                          onCustomize({ displayOptions: { ...opts, showLegend: e.target.checked } })
                        }
                      />
                      Legend
                    </label>
                    <label className="checkbox">
                      <input
                        type="checkbox"
                        checked={opts.showGrid ?? true}
                        onChange={(e) =>
                          onCustomize({ displayOptions: { ...opts, showGrid: e.target.checked } })
                        }
                      />
                      Grid
                    </label>
                    <label className="checkbox">
                      <input
                        type="checkbox"
                        checked={opts.smoothLine ?? true}
                        onChange={(e) =>
                          onCustomize({ displayOptions: { ...opts, smoothLine: e.target.checked } })
                        }
                      />
                      Smooth
                    </label>
                    {chart?.chartType === 'line' && (
                      <label className="checkbox">
                        <input
                          type="checkbox"
                          checked={opts.areaFill ?? true}
                          onChange={(event) =>
                            onCustomize({ displayOptions: { ...opts, areaFill: event.target.checked } })
                          }
                        />
                        Area
                      </label>
                    )}
                  </div>
                </>
              )}
              <div className="customize-checks">
                {__C360_TEST_FIXTURE__ && (entry.source === 'demo' || entry.source === 'demo-reporting') && (
                  <label className="checkbox">
                    <input
                      type="checkbox"
                      checked={simulated}
                      onChange={(event) => setSimulate(event.target.checked)}
                    />
                    Preview timeout
                  </label>
                )}
                <button
                  type="button"
                  className="quiet"
                  onClick={() => {
                    setSimulate(false);
                    onCustomize({
                      subtitle: null,
                      headerTheme: null,
                      width: null,
                      forceFull: false,
                      cardView: false,
                      hiddenColumns: null,
                      monochrome: false,
                      colorOverride: null,
                      gradient: null,
                      gradientDirection: null,
                      gradientSpread: null,
                      chartTypeOverride: null,
                      displayOptions: null,
                    });
                  }}
                >
                  Reset
                </button>
              </div>
            </div>
          )}

          {view === 'table' && entry.chartTypeOverride === 'donut' && filteredRows.length > 0 && (
            <p className="empty">
              Showing a table. A donut needs non-negative values in one unit with a positive total.
            </p>
          )}
          {entry.message && <p className="empty">{entry.message}</p>}

          {simulated ? (
            <div className="empty-filter-state" role="status">
              <p className="empty">Demo preview · The report timed out. Your saved data is unchanged.</p>
              <button type="button" className="quiet" onClick={() => setSimulate(false)}>
                Restore data
              </button>
            </div>
          ) : activeFilterCount > 0 && filteredRows.length === 0 ? (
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
          ) : view === 'cards' && orderedRows.length ? (
            <PagedRows rows={orderedRows} title={entry.title}>
              {(items, start) => (
                <div className="record-cards" aria-label={cardName} key={start} tabIndex={0}>
                  {items.map((row, index) => (
                    <dl key={index} className="metric-summary" style={accent}>
                      {shown.map((column) => (
                        <div key={column} className={typeof row[column] === 'number' ? 'measure' : ''}>
                          <dt>{humanize(column)}</dt>
                          <dd>{formatCell(column, row[column])}</dd>
                        </div>
                      ))}
                    </dl>
                  ))}
                </div>
              )}
            </PagedRows>
          ) : view === 'summary' && chart ? (
            <dl className="metric-summary" style={accent}>
              {shown.map((column) => {
                const value = filteredRows[0][column];
                return (
                  <div key={column} className={typeof value === 'number' ? 'measure' : ''}>
                    <dt>{humanize(column)}</dt>
                    <dd>{formatCell(column, value)}</dd>
                  </div>
                );
              })}
            </dl>
          ) : view === 'chart' && chart ? (
            <div className="widget-chart">
              {entry.question.prompt === 'Show dashboard' &&
              !expanded &&
              !customOpen &&
              !entry.chartTypeOverride &&
              !entry.displayOptions &&
              !entry.gradient &&
              !entry.seriesColors &&
              (chart.chartType === 'bar' || chart.chartType === 'line') &&
              chart.labels.length > 1 &&
              chart.series.every((series) => series.data.every(Number.isFinite)) ? (
                <OverviewPlot chart={chart} />
              ) : (
                <Suspense
                  fallback={<div className="chart-skeleton" role="status" aria-label="Loading chart" />}
                >
                  <EChartView widget={chart} minHeight={180} dark={dark} />
                </Suspense>
              )}
            </div>
          ) : filteredRows.length > 0 ? (
            <PagedRows rows={orderedRows} title={entry.title}>
              {(items, start) => (
                <div className="table-scroll" key={start} tabIndex={0} aria-label={entry.title + ' table'}>
                  <table style={accent}>
                    <thead>
                      <tr>
                        {shown.map((column) => (
                          <th
                            key={column}
                            scope="col"
                            aria-sort={sort?.column === column ? sort.direction : 'none'}
                          >
                            <button onClick={() => sortTable(column)} title={'Sort by ' + humanize(column)}>
                              {humanize(column)}
                              {sort?.column === column ? (
                                sort.direction === 'ascending' ? (
                                  <ArrowUp />
                                ) : (
                                  <ArrowDown />
                                )
                              ) : (
                                <ArrowUpDown />
                              )}
                            </button>
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {items.map((row, i) => (
                        <tr key={i}>
                          {shown.map((column) => (
                            <td
                              key={column}
                              className={typeof row[column] === 'number' ? 'numeric mono' : undefined}
                            >
                              {formatCell(column, row[column])}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </PagedRows>
          ) : (
            !entry.message && <p className="empty">{emptyReportMessage(entry)}</p>
          )}
          {(entry.scope_note ||
            entry.tool ||
            entry.snapshot_at ||
            entry.imported_at ||
            entry.description) && (
            <details className="definition">
              <summary>Report details</summary>
              {entry.description && <p>{entry.description}</p>}
              {entry.scope_note && <p>{entry.scope_note}</p>}
              {entry.tool && <p>Source · {entry.tool}</p>}
              {entry.snapshot_at && <p>Source snapshot · {entry.snapshot_at.replace('T', ' ')}</p>}
              {entry.imported_at && <p>Imported · {entry.imported_at.replace('T', ' ')}</p>}
            </details>
          )}
        </div>
      )}
    </article>
  );
}
