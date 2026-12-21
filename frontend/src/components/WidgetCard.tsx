import { useRef, useState } from 'react';
import { BarChart3, GripVertical, ShieldAlert, TrendingUp, Wallet, X } from 'lucide-react';
import { FallbackSuggestion, WidgetConfig, WidgetWidth } from '../types/dashboard';
import { EChartView } from './EChartView';

interface Props {
  widget: WidgetConfig;
  isDragOver?: boolean;
  onToggleView: (mode: 'chart' | 'table') => void;
  onChangePeriod: (p: string) => void;
  onChangeFilter: (f: string) => void;
  onEdit: () => void;
  onRefresh: () => void;
  onToggleWidth: () => void;
  onResizeWidth: (w: WidgetWidth) => void;
  onMove: (delta: -1 | 1) => void;
  onRemove: () => void;
  onRecoverError: () => void;
  onPickSuggestion: (s: FallbackSuggestion) => void;
  onInsertSnapshot: () => void;
  onDragStart: () => void;
  onDragOver: (e: React.DragEvent) => void;
  onDrop: () => void;
  onDragEnd: () => void;
}

export function WidgetCard({
  widget,
  isDragOver = false,
  onToggleView,
  onChangePeriod,
  onChangeFilter,
  onEdit,
  onRefresh,
  onToggleWidth,
  onResizeWidth,
  onMove,
  onRemove,
  onRecoverError,
  onPickSuggestion,
  onInsertSnapshot,
  onDragStart,
  onDragOver,
  onDrop,
  onDragEnd,
}: Props) {
  const [productTab, setProductTab] = useState<'all' | 'held' | 'gaps'>('all');
  const [resizing, setResizing] = useState(false);
  const [customHeight, setCustomHeight] = useState<number | null>(null);
  const startXRef = useRef(0);
  const startYRef = useRef(0);
  const startHeightRef = useRef(260);
  const startWidthRef = useRef<WidgetWidth>('half');
  const bodyRef = useRef<HTMLDivElement | null>(null);

  const startResize = (e: React.PointerEvent) => {
    e.preventDefault();
    e.stopPropagation();
    startXRef.current = e.clientX;
    startYRef.current = e.clientY;
    startHeightRef.current = bodyRef.current?.getBoundingClientRect().height ?? 260;
    startWidthRef.current = widget.width;
    setResizing(true);

    const onPointerMove = (moveEvent: PointerEvent) => {
      const dx = moveEvent.clientX - startXRef.current;
      const dy = moveEvent.clientY - startYRef.current;

      // Instant 1:1 clamped height tracking (min 210px, max 500px) — zero lag
      const nextHeight = Math.min(500, Math.max(210, Math.round(startHeightRef.current + dy)));
      setCustomHeight(nextHeight);

      // Clean width step resize (clamped third <-> half <-> full)
      const order: WidgetWidth[] = ['third', 'half', 'full'];
      const startIdx = order.indexOf(startWidthRef.current);
      if (dx > 180) {
        onResizeWidth(order[Math.min(2, startIdx + 2)]);
      } else if (dx > 75) {
        onResizeWidth(order[Math.min(2, startIdx + 1)]);
      } else if (dx < -180) {
        onResizeWidth(order[Math.max(0, startIdx - 2)]);
      } else if (dx < -75) {
        onResizeWidth(order[Math.max(0, startIdx - 1)]);
      }
    };

    const onPointerUp = () => {
      setResizing(false);
      window.removeEventListener('pointermove', onPointerMove);
      window.removeEventListener('pointerup', onPointerUp);
    };

    window.addEventListener('pointermove', onPointerMove);
    window.addEventListener('pointerup', onPointerUp);
  };

  const renderIcon = () => {
    switch (widget.iconKey) {
      case 'wallet': return <Wallet size={15} strokeWidth={1.35} />;
      case 'shield': return <ShieldAlert size={15} strokeWidth={1.35} />;
      case 'trend': return <TrendingUp size={15} strokeWidth={1.35} />;
      default: return <BarChart3 size={15} strokeWidth={1.35} />;
    }
  };

  const renderBody = () => {
    if (widget.isSimulatedError) {
      return (
        <div className="fallback-state error-state">
          <div className="fb-badge">SAFE FALLBACK ACTIVATED</div>
          <div className="fb-title">Data feed temporarily unavailable</div>
          <p className="fb-msg">{widget.errorMessage || 'Backend/Oracle timeout simulated. Your workspace stays safe and interactive.'}</p>
          <div className="fb-actions">
            <button type="button" className="fb-btn primary" onClick={onRecoverError}>Retry &amp; Restore</button>
            <button type="button" className="fb-btn" onClick={() => onToggleView('table')}>Open Table Fallback</button>
          </div>
        </div>
      );
    }

    if (widget.isFallback) {
      return (
        <div className="fallback-state">
          <div className="fb-badge">SAFE FALLBACK MODE</div>
          <div className="fb-title">{widget.fallbackTitle}</div>
          <p className="fb-msg">{widget.fallbackMessage}</p>
          <div className="fb-chip-wrap">
            {(widget.fallbackSuggestions ?? []).map((s) => (
              <button key={s.label} type="button" className="fb-chip" onClick={() => onPickSuggestion(s)}>
                + {s.label}
              </button>
            ))}
          </div>
          <div className="fb-actions">
            <button type="button" className="fb-btn primary" onClick={onInsertSnapshot}>Insert Account Snapshot KPI</button>
            <button type="button" className="fb-btn" onClick={onRemove}>Dismiss</button>
          </div>
        </div>
      );
    }

    if (widget.viewMode === 'table' || widget.chartType === 'table') {
      return (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>{widget.tableColumns.map((c) => <th key={c}>{c}</th>)}</tr>
            </thead>
            <tbody>
              {widget.tableRows.map((row, ri) => (
                <tr key={ri}>{row.map((cell, ci) => <td key={ci}>{cell}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    }

    if (widget.chartType === 'accounts') {
      const items = (widget.accountItems ?? []).filter((a) => widget.filterValue === 'All' || a.type === widget.filterValue);
      return (
        <div className="accounts-list">
          {items.map((acc) => (
            <div key={acc.accountNo} className="account-row">
              <div className="acc-avatar" style={{ background: acc.badgeColor }}>{acc.code}</div>
              <div className="acc-main">
                <div className="acc-title-row">
                  <span className="acc-name">{acc.name}</span>
                  <span className="acc-type-tag">{acc.type}</span>
                </div>
                <div className="acc-meta">{acc.accountNo} · {acc.opened}</div>
                <div className="acc-bar-track">
                  <div className="acc-bar-fill" style={{ width: `${acc.percent}%`, background: acc.badgeColor }} />
                </div>
                <div className="acc-bar-caption">{acc.percent}% of balances · {acc.availableLabel}</div>
              </div>
              <div className="acc-right">
                <div className="acc-bal">{acc.balanceLabel}</div>
                <div className="acc-status">{acc.status}</div>
              </div>
            </div>
          ))}
        </div>
      );
    }

    if (widget.chartType === 'loan-card' && widget.loanInfo) {
      const loan = widget.loanInfo;
      return (
        <div className="loan-box">
          <div className="loan-top">
            <div>
              <div className="loan-title">{loan.title}</div>
              <div className="loan-sub">{loan.accountNo} · {loan.branchAndDate}</div>
            </div>
            <span className="pill positive">{loan.status}</span>
          </div>
          <div className="loan-bar-track">
            <div className="loan-bar-principal" style={{ width: `${loan.principalPct}%` }} />
            <div className="loan-bar-interest" style={{ width: `${100 - loan.principalPct}%` }} />
          </div>
          <div className="loan-bar-labels">
            <span>principal {loan.principalPct}% · {loan.interestLabel}</span>
            <strong>{loan.totalLabel}</strong>
          </div>
          <div className="loan-stats">
            <div><div className="stat-label">PRINCIPAL O/S</div><div className="stat-val">{loan.principalOs}</div></div>
            <div><div className="stat-label">TOTAL O/S</div><div className="stat-val">{loan.totalOs}</div></div>
            <div><div className="stat-label">ARREARS</div><div className="stat-val positive">{loan.arrears}</div></div>
            <div><div className="stat-label">DAYS OVERDUE</div><div className="stat-val positive">{loan.daysOverdue}</div></div>
          </div>
        </div>
      );
    }

    if (widget.chartType === 'products') {
      const all = widget.productItems ?? [];
      const filtered = all.filter((p) => productTab === 'all' || (productTab === 'held' ? p.held : !p.held));
      return (
        <>
          <div className="products-tabs">
            <button type="button" className={productTab === 'all' ? 'active' : ''} onClick={() => setProductTab('all')}>All ({all.length})</button>
            <button type="button" className={productTab === 'held' ? 'active' : ''} onClick={() => setProductTab('held')}>Held ({all.filter((p) => p.held).length})</button>
            <button type="button" className={productTab === 'gaps' ? 'active' : ''} onClick={() => setProductTab('gaps')}>Gaps ({all.filter((p) => !p.held).length})</button>
          </div>
          <div className="products-grid">
            {filtered.map((p) => (
              <div key={p.name} className={`product-tile ${p.held ? '' : 'gap'}`}>
                <div className="prod-icon" style={{ background: p.held ? p.color : '#e2e8f0', color: p.held ? '#fff' : '#64748b' }}>
                  {p.held ? '✓' : '+'}
                </div>
                <div>
                  <div className="prod-name">{p.name}</div>
                  <div className="prod-sub">{p.sublabel}</div>
                </div>
              </div>
            ))}
          </div>
        </>
      );
    }

    if (widget.chartType === 'kpi-grid') {
      return (
        <div className="kpi-grid">
          {(widget.kpis ?? []).map((k) => (
            <div key={k.label} className="kpi-tile">
              <div className="kpi-label">{k.label}</div>
              <div className={`kpi-value ${k.tone || ''}`}>{k.value}</div>
              {k.sublabel && <div className="kpi-sub">{k.sublabel}</div>}
              {k.delta && <span className={`pill ${k.tone || 'info'}`}>{k.delta}</span>}
            </div>
          ))}
        </div>
      );
    }

    // All numeric visualizations use real Apache ECharts
    return <EChartView widget={widget} />;
  };

  return (
    <article
      className={`widget-card animate-in theme-${widget.theme} ${isDragOver ? 'drag-over' : ''} ${resizing ? 'resizing' : ''}`}
      draggable
      onDragStart={onDragStart}
      onDragOver={onDragOver}
      onDrop={onDrop}
      onDragEnd={onDragEnd}
    >
      <header className="widget-header">
        <div className="header-left">
          <span className="drag-handle" title="Hold and drag to move widget" aria-hidden="true">
            <GripVertical size={15} strokeWidth={1.3} />
          </span>
          <div className="header-icon">{renderIcon()}</div>
          <div className="header-titles">
            <h3>{widget.title}</h3>
            <p>{widget.subtitle}</p>
          </div>
        </div>
        <div className="header-right">
          {!widget.isFallback && (
            <div className="view-toggle">
              <button type="button" className={widget.viewMode === 'chart' ? 'active' : ''} onClick={() => onToggleView('chart')}>Chart</button>
              <button type="button" className={widget.viewMode === 'table' ? 'active' : ''} onClick={() => onToggleView('table')}>Table</button>
            </div>
          )}
          <button type="button" className="icon-btn" onClick={onRemove} title="Remove widget" aria-label={`Remove ${widget.title}`}><X size={14} strokeWidth={1.35} /></button>
        </div>
      </header>

      <div className="widget-toolbar">
        <div className="toolbar-controls">
          {widget.periodOptions.length > 1 ? (
            <div className="mini-pills">
              {widget.periodOptions.map((p) => (
                <button key={p} type="button" className={widget.period === p ? 'active' : ''} onClick={() => onChangePeriod(p)}>{p}</button>
              ))}
            </div>
          ) : (
            <span className="period-tag">{widget.period}</span>
          )}
          {widget.filterOptions.length > 1 && (
            <div className="mini-pills subtle">
              {widget.filterOptions.map((f) => (
                <button key={f} type="button" className={widget.filterValue === f ? 'active' : ''} onClick={() => onChangeFilter(f)}>{f}</button>
              ))}
            </div>
          )}
        </div>
        {widget.badgeText && <span className={`pill ${widget.badgeTone || 'info'}`}>{widget.badgeText}</span>}
      </div>

      <div
        ref={bodyRef}
        className="widget-body"
        style={customHeight ? { height: `${customHeight}px` } : undefined}
      >
        {renderBody()}
      </div>

      <footer className="widget-footer">
        <div className="footer-meta">
          {widget.generatedFromPrompt && <span className="ai-tag">AI</span>}
          <span className="sql-ref">{widget.sqlReference || `Updated ${widget.createdAt}`}</span>
        </div>
        <div className="footer-actions">
          <button type="button" onClick={onEdit}>Edit</button>
          <span className="sep">·</span>
          <button type="button" onClick={onRefresh}>Refresh</button>
          <span className="sep">·</span>
          <button type="button" onClick={onToggleWidth}>{widget.width === 'full' ? 'Half' : 'Wide'}</button>
          <span className="sep">·</span>
          <button type="button" onClick={() => onMove(-1)} aria-label="Move widget left">←</button>
          <button type="button" onClick={() => onMove(1)} aria-label="Move widget right">→</button>
          <span
            className="resize-handle"
            role="separator"
            aria-label="Drag to resize widget width"
            title="Hold and drag left/right to resize"
            onPointerDown={startResize}
          >
            ⤢
          </span>
        </div>
      </footer>
    </article>
  );
}
