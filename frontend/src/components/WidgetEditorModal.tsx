import { useEffect, useState } from 'react';
import { X } from 'lucide-react';
import { ChartType, WidgetConfig, WidgetTheme, WidgetWidth } from '../types/dashboard';

interface Props {
  widget: WidgetConfig;
  onClose: () => void;
  onSave: (patch: Partial<WidgetConfig>) => void;
}

export function WidgetEditorModal({ widget, onClose, onSave }: Props) {
  const [title, setTitle] = useState(widget.title);
  const [subtitle, setSubtitle] = useState(widget.subtitle);
  const [chartType, setChartType] = useState<ChartType>(widget.chartType);
  const [theme, setTheme] = useState<WidgetTheme>(widget.theme);
  const [width, setWidth] = useState<WidgetWidth>(widget.width);
  const [viewMode, setViewMode] = useState<'chart' | 'table'>(widget.viewMode);
  const [simulateError, setSimulateError] = useState(Boolean(widget.isSimulatedError));

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="editor-title" onClick={onClose}>
      <div className="modal-card animate-in" onClick={(e) => e.stopPropagation()}>
        <header className="modal-header">
          <div>
            <span className="eyebrow" style={{ color: '#7dd3fc' }}>CUSTOMIZE WIDGET</span>
            <h3 id="editor-title">Edit Widget Settings</h3>
          </div>
          <button type="button" className="icon-btn" aria-label="Close widget editor" onClick={onClose}><X size={15} /></button>
        </header>

        <div className="modal-body">
          <div className="field">
            <label>Title</label>
            <input value={title} onChange={(e) => setTitle(e.target.value)} />
          </div>
          <div className="field">
            <label>Subtitle</label>
            <input value={subtitle} onChange={(e) => setSubtitle(e.target.value)} />
          </div>
          <div className="field-grid">
            <div className="field">
              <label>ECharts Type</label>
              <select value={chartType} onChange={(e) => setChartType(e.target.value as ChartType)}>
                <option value="bar">Bar Chart</option>
                <option value="horizontal-bar">Horizontal Bar</option>
                <option value="line">Line Chart</option>
                <option value="stacked-bar">Stacked Bar</option>
                <option value="combo">Combo (Bar + Line)</option>
                <option value="donut">Donut Chart</option>
                <option value="table">Data Table</option>
                <option value="accounts">Accounts List</option>
                <option value="loan-card">Loan Position Card</option>
                <option value="products">Products Grid</option>
                <option value="kpi-grid">KPI Grid</option>
              </select>
            </div>
            <div className="field">
              <label>Header Theme</label>
              <select value={theme} onChange={(e) => setTheme(e.target.value as WidgetTheme)}>
                <option value="navy">Executive Navy</option>
                <option value="teal">Banking Teal</option>
                <option value="amber">Slate Blue</option>
                <option value="slate">Charcoal</option>
              </select>
            </div>
          </div>
          <div className="field-grid">
            <div className="field">
              <label>Width</label>
              <select value={width} onChange={(e) => setWidth(e.target.value as WidgetWidth)}>
                <option value="half">Half (2 / row)</option>
                <option value="third">Compact (3 / row)</option>
                <option value="full">Full (1 / row)</option>
              </select>
            </div>
            <div className="field">
              <label>Default View</label>
              <select value={viewMode} onChange={(e) => setViewMode(e.target.value as 'chart' | 'table')}>
                <option value="chart">Chart</option>
                <option value="table">Table</option>
              </select>
            </div>
          </div>
          <div className="fallback-toggle-box">
            <div>
              <strong>Safe Fallback Resilience Test</strong>
              <div>Preview graceful error recovery on this widget.</div>
            </div>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontWeight: 700, cursor: 'pointer' }}>
              <input type="checkbox" checked={simulateError} onChange={(e) => setSimulateError(e.target.checked)} />
              Simulate Error
            </label>
          </div>
        </div>

        <footer className="modal-footer">
          <button type="button" className="btn-secondary" onClick={onClose}>Cancel</button>
          <button
            type="button"
            className="btn-primary"
            onClick={() =>
              onSave({
                title: title.trim() || widget.title,
                subtitle: subtitle.trim(),
                chartType,
                theme,
                width,
                viewMode,
                isSimulatedError: simulateError,
                errorMessage: simulateError ? 'Simulated Oracle/API timeout — safe fallback active.' : undefined,
              })
            }
          >
            Apply Changes
          </button>
        </footer>
      </div>
    </div>
  );
}
