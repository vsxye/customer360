import { memo, useState } from 'react';
import type { WidgetConfig } from '../types/dashboard';

const ticks = new Intl.NumberFormat('en-GB', { notation: 'compact', maximumSignificantDigits: 3 });
const detail = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 6 });

// Bounded overview charts use one SVG path per series. The full chart editor,
// expanded plots and nonstandard series are rendered by ECharts.
export const OverviewPlot = memo(function OverviewPlot({ chart }: { chart: WidgetConfig }) {
  const [selected, setSelected] = useState<number | null>(null);
  const { labels, series, valueUnit } = chart;
  const line = chart.chartType === 'line';
  const values = series.flatMap((s) => s.data);
  const low = Math.min(...values, 0);
  const high = Math.max(...values, 0);
  const ideal = (high - low || 1) / 4;
  const ten = 10 ** Math.floor(Math.log10(ideal));
  const step = ten * ([1, 2, 2.5, 5, 10].find((n) => n * ten >= ideal) ?? 10);
  const floor = Math.floor(low / step);
  const ceil = Math.ceil(high / step) || (low === 0 ? 4 : 0);
  const y = (value: number) => (100 * (ceil - value / step)) / (ceil - floor);
  const slot = 400 / labels.length;
  const x = (i: number) => (i + 0.5) * slot;
  const width = Math.min(36, (0.74 * slot) / series.length);
  const stride = Math.ceil(labels.length / 6);
  const index = selected === null ? null : Math.min(labels.length - 1, selected);
  const describe = (i: number) =>
    [labels[i], ...series.map((s) => s.name + ' ' + detail.format(s.data[i]) + ' ' + (valueUnit || ''))].join(
      ' · ',
    );
  const inspect = (el: HTMLElement, clientX: number) => {
    const bounds = el.getBoundingClientRect();
    setSelected(
      Math.max(
        0,
        Math.min(labels.length - 1, Math.floor(((clientX - bounds.left) * labels.length) / bounds.width)),
      ),
    );
  };
  return (
    <div className="overview-plot">
      <div
        className="plot-area"
        role="slider"
        aria-label={chart.title + ' chart. Use arrow keys to inspect values.'}
        aria-readonly="true"
        aria-valuemin={1}
        aria-valuemax={labels.length}
        aria-valuenow={(index ?? 0) + 1}
        aria-valuetext={describe(index ?? 0)}
        tabIndex={0}
        onPointerMove={(e) => inspect(e.currentTarget, e.clientX)}
        onPointerDown={(e) => inspect(e.currentTarget, e.clientX)}
        onPointerLeave={(e) => {
          if (e.pointerType !== 'touch') setSelected(null);
        }}
        onFocus={() => setSelected((v) => v ?? 0)}
        onBlur={() => setSelected(null)}
        onKeyDown={(e) => {
          const next =
            e.key === 'ArrowLeft'
              ? (index ?? 0) - 1
              : e.key === 'ArrowRight'
                ? (index ?? 0) + 1
                : e.key === 'Home'
                  ? 0
                  : e.key === 'End'
                    ? labels.length - 1
                    : null;
          if (next !== null) {
            e.preventDefault();
            setSelected(Math.max(0, Math.min(labels.length - 1, next)));
          }
        }}
      >
        {Array.from({ length: ceil - floor + 1 }, (_, i) => (
          <span className="plot-tick" style={{ top: (i * 100) / (ceil - floor) + '%' }} key={i}>
            <span>{ticks.format((ceil - i) * step)}</span>
          </span>
        ))}
        <svg viewBox="0 0 400 100" preserveAspectRatio="none" aria-hidden="true">
          {series.map(({ data, color, name }, n) => {
            if (line) {
              const d = data.map((v, i) => (i ? 'L' : 'M') + x(i) + ' ' + y(v)).join('');
              return (
                <g key={name}>
                  <path d={d + 'V' + y(0) + 'H' + x(0) + 'Z'} fill={color} opacity=".07" />
                  <path
                    d={d}
                    stroke={color}
                    fill="none"
                    strokeWidth="2.4"
                    vectorEffect="non-scaling-stroke"
                    strokeLinejoin="round"
                  />
                  <path
                    d={data.map((v, i) => 'M' + x(i) + ' ' + y(v) + 'h.01').join('')}
                    stroke={color}
                    strokeLinecap="round"
                    strokeWidth="4.4"
                    vectorEffect="non-scaling-stroke"
                  />
                </g>
              );
            }
            return (
              <path
                key={name}
                fill={color}
                d={data
                  .map(
                    (v, i) =>
                      'M' +
                      (x(i) + width * (n - series.length / 2)) +
                      ' ' +
                      y(0) +
                      'V' +
                      y(v) +
                      'h' +
                      0.91 * width +
                      'V' +
                      y(0) +
                      'Z',
                  )
                  .join('')}
              />
            );
          })}
        </svg>
        {labels.map(
          (label, i) =>
            i % stride === 0 && (
              <span
                key={i}
                className="plot-category"
                style={{
                  left: x(i) / 4 + '%',
                  width: (100 * Math.min(stride, i * 2 + 1, (labels.length - i) * 2 - 1)) / labels.length + '%',
                }}
              >
                {label}
              </span>
            ),
        )}
        {index !== null && (
          <>
            <i className="plot-marker" style={{ left: x(index) / 4 + '%' }} />
            <div className="plot-tip" style={index < labels.length / 2 ? { right: 0 } : { left: 0 }}>
              <strong>{labels[index]}</strong>
              {series.map((s) => (
                <div key={s.name}>
                  {s.name} · {detail.format(s.data[index])} {valueUnit}
                </div>
              ))}
            </div>
          </>
        )}
      </div>
      <div className="plot-key">
        {series.map((s) => (
          <span key={s.name} title={s.name}>
            <i style={{ background: s.color }} />
            {s.name}
          </span>
        ))}
      </div>
    </div>
  );
});
