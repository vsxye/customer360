import { useId } from 'react';
import { Check } from 'lucide-react';
import { chartFields, humanize, type Dataset } from '../services/bankingWorkbenchApi';
import type { Entry } from '../services/workspace';
import type { ChartDisplayOptions, ChartType } from '../types/dashboard';

export type WidgetOptions = ChartDisplayOptions & {
  lastChart?: ChartType;
  tableSort?: { column: string; direction: 'ascending' | 'descending' };
};
type Editable = Pick<
  Entry,
  | 'title'
  | 'subtitle'
  | 'headerTheme'
  | 'forceFull'
  | 'width'
  | 'cardView'
  | 'hiddenColumns'
  | 'seriesColors'
  | 'monochrome'
  | 'colorOverride'
  | 'gradient'
  | 'gradientDirection'
  | 'gradientSpread'
  | 'chartTypeOverride'
  | 'rowFilters'
  | 'rowSearch'
>;
export type WidgetChange = { [K in keyof Editable]?: Editable[K] | null } & {
  displayOptions?: WidgetOptions | null;
};

function isUnit(column: string) {
  return /(?:^|_)(?:currency|unit|ccy|ccy_code)$/.test(column);
}

export function visibleFields(columns: string[], hidden: string[] = []) {
  const shown = columns.filter((column) => isUnit(column) || !hidden.includes(column));
  return shown.length ? shown : columns;
}

export function WidgetSettings({
  entry,
  columns,
  rows,
  chartType,
  change,
}: {
  entry: Entry;
  columns: string[];
  rows: Dataset['rows'];
  chartType?: ChartType;
  change: (patch: WidgetChange) => void;
}) {
  const id = useId();
  const visible = visibleFields(columns, entry.hiddenColumns);
  const fields =
    rows.length && rows.length <= 60 && (entry.metric_id || entry.id) !== 'c360-profile'
      ? chartFields({ ...entry, rows }, columns)
      : null;
  const options: WidgetOptions = entry.displayOptions ?? {};
  const canPlot =
    fields &&
    (fields.categories.length || rows.length === 1) &&
    fields.numbers.some((column) => !fields.blocked.includes(column));
  function selectField(name: 'category' | 'measure', value: string) {
    change({
      displayOptions: {
        ...options,
        [name]: value || undefined,
        onlySeries: undefined,
        excludeSeries: undefined,
      },
      seriesColors: null,
      chartTypeOverride: chartType ?? 'bar',
      cardView: false,
    });
  }
  return (
    <>
      <form
        className="widget-caption"
        onSubmit={(event) => {
          event.preventDefault();
          const fields = new FormData(event.currentTarget);
          const title = String(fields.get('title') ?? '').trim();
          const subtitle = String(fields.get('subtitle') ?? '').trim();
          if (title) change({ title, subtitle: subtitle || null });
        }}
      >
        <label htmlFor={id + '-title'}>Title</label>
        <input
          id={id + '-title'}
          key={'title:' + entry.title}
          name="title"
          defaultValue={entry.title}
          maxLength={120}
          required
        />
        <label htmlFor={id + '-subtitle'}>Subtitle</label>
        <input
          id={id + '-subtitle'}
          key={'subtitle:' + entry.subtitle}
          name="subtitle"
          defaultValue={entry.subtitle}
          maxLength={150}
          placeholder="Optional"
        />
        <button type="submit" aria-label="Save title" title="Save title and subtitle">
          <Check size={15} />
        </button>
      </form>
      <div className="customize-row field-controls">
        <label>
          Header theme
          <select
            aria-label="Header theme"
            value={entry.headerTheme ?? ''}
            onChange={(e) => change({ headerTheme: (e.target.value || null) as Entry['headerTheme'] | null })}
          >
            <option value="">Glass</option>
            <option value="navy">Executive navy</option>
            <option value="teal">Banking teal</option>
            <option value="slate-blue">Slate blue</option>
            <option value="charcoal">Charcoal</option>
          </select>
        </label>
        <label>
          Width
          <select
            aria-label="Widget width"
            value={entry.forceFull ? 'full' : (entry.width ?? '')}
            onChange={(e) =>
              change({
                forceFull: e.target.value === 'full',
                width: e.target.value === 'half' || e.target.value === 'third' ? e.target.value : null,
              })
            }
          >
            <option value="">Auto</option>
            <option value="third">Compact</option>
            <option value="half">Half</option>
            <option value="full">Full</option>
          </select>
        </label>
      </div>
      {canPlot && fields && (
        <div className="customize-row field-controls">
          {rows.length > 1 && fields.categories.length > 1 && (
            <label>
              Category axis
              <select
                aria-label="Category axis"
                value={options.category ?? ''}
                onChange={(e) => selectField('category', e.target.value)}
              >
                <option value="">Auto</option>
                {fields.categories.map((col) => (
                  <option key={col} value={col}>
                    {humanize(col)}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label>
            Chart measure
            <select
              aria-label="Chart measure"
              value={options.measure ?? ''}
              onChange={(e) => selectField('measure', e.target.value)}
            >
              <option value="">Auto</option>
              {fields.numbers.map((col) => (
                <option key={col} value={col} disabled={fields.blocked.includes(col)}>
                  {humanize(col)}
                  {fields.blocked.includes(col) ? ' · mixed units' : ''}
                </option>
              ))}
            </select>
          </label>
        </div>
      )}
      {columns.length > 1 && (
        <details className="field-visibility">
          <summary>
            Table and card fields · {visible.length} of {columns.length}
          </summary>
          <div className="customize-checks">
            {columns.map((col) => {
              const checked = visible.includes(col);
              return (
                <label
                  key={col}
                  className="checkbox"
                  title={isUnit(col) ? 'Currency and unit fields stay visible' : undefined}
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    disabled={isUnit(col) || (checked && visible.length === 1)}
                    onChange={() =>
                      change({
                        hiddenColumns: columns.filter((c) => (c === col ? checked : !visible.includes(c))),
                      })
                    }
                  />
                  {humanize(col)}
                </label>
              );
            })}
            <button type="button" className="quiet" onClick={() => change({ hiddenColumns: null })}>
              Show all
            </button>
          </div>
        </details>
      )}
    </>
  );
}
