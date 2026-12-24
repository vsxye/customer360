import { useState, useLayoutEffect, useMemo, useRef, type ReactNode, type CSSProperties } from 'react';
import {
  Activity,
  ArrowUpRight,
  BookOpenCheck,
  ChevronLeft,
  ChevronRight,
  ChartNoAxesCombined,
  FileCheck2,
  LayoutGrid,
  LayoutPanelTop,
  Plus,
  Search,
  ShieldCheck,
  SquareDashed,
  WalletCards,
} from 'lucide-react';
import { dashboards, navigationIndex, type Question, type Workspace } from '../services/workspace';
import { overviewIds, scores } from '../services/scorecards';
import type { DashboardId } from '../types/dashboard';
import type { Metric } from '../services/bankingWorkbenchApi';
import { Dialog } from './Dialog';
import { DecisionEvidence } from './DecisionEvidence';
import '../overview.css';

const highlights = [WalletCards, BookOpenCheck, ChartNoAxesCombined, Activity];

// One controlled active ID covers direct navigation, saved conversations,
// assistant actions and specialist handoffs. The moving surface is decorative.
export function DashboardNav({
  active,
  select,
  available,
}: {
  active: DashboardId;
  select: (target: DashboardId) => void;
  available: DashboardId[];
}) {
  const rail = useRef<HTMLDivElement>(null);
  const strip = useRef<HTMLDivElement>(null);
  const [edges, setEdges] = useState({ before: false, after: false });

  function checkEdges() {
    const node = rail.current;
    if (!node) return;
    const before = node.scrollLeft > 1;
    const after = node.scrollWidth - node.clientWidth - node.scrollLeft > 1;
    setEdges((old) => (old.before === before && old.after === after ? old : { before, after }));
  }

  const geometry = useRef<{
    railWidth: number;
    scrollable: boolean;
    buttons: Map<string, { left: number; width: number }>;
  } | null>(null);
  const place = () => {
    const parent = rail.current;
    const track = strip.current;
    const button = track?.querySelector<HTMLButtonElement>('[aria-current="page"]');
    const bounds = geometry.current;
    const activeButton = bounds?.buttons.get(button?.dataset.dashboard ?? '');
    if (!bounds || !activeButton || !track || !parent) return;
    const { left, width } = activeButton;
    const pill = track.firstElementChild as HTMLElement;
    pill.style.setProperty('--pill-left', left + 'px');
    pill.style.setProperty('--pill-scale', String(width / 100));
    if (bounds.scrollable) parent.scrollTo({ left: Math.max(0, left + (width - bounds.railWidth) / 2) });
  };
  useLayoutEffect(() => {
    const parent = rail.current!;
    const track = strip.current!;
    const items = track.querySelectorAll('button');
    // Remeasure for font, zoom or rail changes only. A normal selection
    // reuses these bounds without forcing layout of the incoming dashboard.
    const observer = new ResizeObserver(() => {
      geometry.current = {
        railWidth: parent.clientWidth,
        scrollable: parent.scrollWidth > parent.clientWidth,
        buttons: new Map(
          Array.from(items, (item) => [
            item.dataset.dashboard!,
            { left: item.offsetLeft, width: item.offsetWidth },
          ]),
        ),
      };
      checkEdges();
      place();
    });
    observer.observe(parent);
    items.forEach((item) => observer.observe(item));
    return () => observer.disconnect();
  }, [available]);
  useLayoutEffect(place, [active]);

  function shift(direction: number) {
    const node = rail.current!;
    node.scrollBy({ left: direction * Math.max(100, node.clientWidth * 0.7) });
  }

  return (
    <nav className="dashboard-nav" aria-label="Dashboards">
      <button
        className="nav-scroll previous"
        hidden={!edges.before}
        onClick={() => shift(-1)}
        aria-label="Scroll dashboards left"
      >
        <ChevronLeft size={16} />
      </button>
      <div className="dashboard-rail" ref={rail} onScroll={checkEdges}>
        <div className="dashboard-strip" ref={strip}>
          <span className="dashboard-pill" aria-hidden="true" />
          {available.map((id, index) => (
            <button
              key={id}
              data-dashboard={id}
              aria-current={active === id ? 'page' : undefined}
              tabIndex={active === id ? 0 : -1}
              onClick={() => select(id)}
              onKeyDown={(event) => {
                if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
                const next = navigationIndex(event.key, index, available.length, 'horizontal');
                if (next == null) return;
                event.preventDefault();
                strip.current?.querySelectorAll('button')[next]?.focus({ preventScroll: true });
                select(available[next]);
              }}
            >
              {dashboards[id]}
            </button>
          ))}
        </div>
      </div>
      <button
        className="nav-scroll next"
        hidden={!edges.after}
        onClick={() => shift(1)}
        aria-label="Scroll dashboards right"
      >
        <ChevronRight size={16} />
      </button>
    </nav>
  );
}

function Trend({ values }: { values: number[] }) {
  const floor = Math.min(...values);
  const span = Math.max(...values) - floor;
  const points = values.map((value, i) =>
    [2 + (60 * i) / (values.length - 1), span === 0 ? 13 : 23 - ((value - floor) * 20) / span].join(','),
  );
  return (
    <svg aria-hidden="true" viewBox="0 0 64 26" className="score-trend">
      <polyline
        points={points.join(' ')}
        fill="none"
        stroke="currentColor"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

type Props = {
  dashboard: DashboardId;
  state: Workspace;
  metrics: Metric[];
  controls: ReactNode;
  busy: boolean;
  blank: () => void;
  reveal: (id: string) => void;
  add: (question: Question) => void;
  assess: (prompt: string) => void;
};

export function BoardHeader({
  dashboard,
  state,
  metrics,
  controls,
  busy,
  blank,
  reveal,
  add,
  assess,
}: Props) {
  const [picker, setPicker] = useState(false);
  const current = new Set(state.entries.filter((x) => x.as_of_date === state.as_of_date).map((x) => x.id));
  const missing = metrics.filter((x) => !current.has(x.id)).map((x) => x.id);
  const overview = overviewIds[dashboard].filter((id) => missing.includes(id));
  const cards = useMemo(
    () => scores(dashboard, state.entries, state.as_of_date),
    [dashboard, state.entries, state.as_of_date],
  );
  const canAssess = dashboard === 'customer-360' || dashboard === 'credit';
  const empty = !state.entries.length && !state.credit;
  const load = (ids: string[], label: string) => {
    if (!ids.length || busy) return;
    setPicker(false);
    add({ prompt: 'Show dashboard', ids, label });
  };
  return (
    <>
      <div className="dashboard-heading">
        <h1>{dashboards[dashboard]}</h1>
        <div className="overview-tools">
          {!empty && (
            <button disabled={busy} onClick={blank} title="Start a new canvas with the same context">
              <SquareDashed />
              Blank canvas
            </button>
          )}
          {missing.length > 0 && (
            <button
              disabled={busy}
              onClick={() => load(missing, 'Show all ' + dashboards[dashboard] + ' widgets')}
            >
              <LayoutGrid />
              Show all {metrics.length}
            </button>
          )}
          <button className="primary" disabled={!missing.length || busy} onClick={() => setPicker(true)}>
            <Plus />
            {missing.length || !metrics.length ? 'Add widgets' : 'All widgets added'}
          </button>
        </div>
      </div>
      {cards.length > 0 && (
        <div className="scorecards" aria-label="Key figures">
          {cards.map(({ id, label, value, detail, trend }, idx) => {
            const Icon = highlights[idx % highlights.length];
            const entry = state.entries.find((item) => item.id === id && item.as_of_date === state.as_of_date);
            return (
              <button
                className="score-card"
                key={id + label}
                onClick={() => reveal(id)}
                title={'View ' + (entry?.title || label)}
                style={entry?.colorOverride ? ({ '--tint': entry.colorOverride } as CSSProperties) : undefined}
              >
                <span className="score-label">
                  <Icon size={16} />
                  {label}
                  <ArrowUpRight size={14} />
                </span>
                <span className="score-value">
                  <strong>{value}</strong>
                  {trend && <Trend values={trend} />}
                </span>
                <small>{detail}</small>
              </button>
            );
          })}
        </div>
      )}
      <div className="board-head dashboard-actions">
        <div className="review-buttons">
          {!empty && (
            <DecisionEvidence turn={[...state.turns].reverse().find((turn) => turn.evidence?.length)} />
          )}
          {canAssess && (
            <>
              <button disabled={busy} onClick={() => assess('Show credit assessment widget')}>
                <FileCheck2 size={15} />
                Credit assessment
              </button>
              <button disabled={busy} onClick={() => assess('Show repayment risk assessment widget')}>
                <ShieldCheck size={15} />
                Risk assessment
              </button>
            </>
          )}
        </div>
        {controls}
      </div>
      {empty && !busy && (
        <div className="empty-dashboard">
          <LayoutPanelTop size={30} />
          <h2>{missing.length ? 'No widgets yet' : 'No reports available for this scope'}</h2>
          {!!missing.length && (
            <button
              className="primary"
              onClick={() => overview.length ? load(overview, dashboards[dashboard] + ' overview') : setPicker(true)}
            >
              {overview.length ? 'Open overview' : 'Choose a report'}
            </button>
          )}
        </div>
      )}
      {picker && (
        <WidgetPicker
          metrics={metrics}
          current={current}
          close={() => setPicker(false)}
          add={(ids) =>
            load(
              ids,
              metrics
                .filter((m) => ids.includes(m.id))
                .map((m) => m.title)
                .join(' · '),
            )
          }
        />
      )}
    </>
  );
}

function WidgetPicker({
  metrics,
  current,
  add,
  close,
}: {
  metrics: Metric[];
  current: Set<string>;
  add: (ids: string[]) => void;
  close: () => void;
}) {
  const [filter, setFilter] = useState('');
  const [selected, setSelected] = useState<string[]>([]);
  const visible = metrics.filter((m) =>
    (m.title + ' ' + (m.description || '')).toLowerCase().includes(filter.trim().toLowerCase()),
  );
  const available = visible.filter((m) => !current.has(m.id)).map((m) => m.id);
  const all = available.every((id) => selected.includes(id));
  return (
    <Dialog title="Add widgets" close={close} large>
      <label className="search">
        <Search size={16} />
        <input
          type="search"
          autoFocus
          placeholder="Search widgets"
          aria-label="Search widgets"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        />
      </label>
      <div className="widget-options">
        {visible.map((m) => (
          <label key={m.id} className={current.has(m.id) ? 'included' : ''}>
            <input
              type="checkbox"
              disabled={current.has(m.id)}
              checked={current.has(m.id) || selected.includes(m.id)}
              onChange={(e) =>
                setSelected(e.target.checked ? [...selected, m.id] : selected.filter((id) => id !== m.id))
              }
            />
            <span>
              {m.title}
              <small>{current.has(m.id) ? 'On this canvas' : m.description}</small>
            </span>
          </label>
        ))}
        {!visible.length && <p>No matching widgets.</p>}
      </div>
      <footer>
        <button
          disabled={!available.length}
          onClick={() =>
            setSelected(
              all
                ? selected.filter((id) => !available.includes(id))
                : [...new Set([...selected, ...available])],
            )
          }
        >
          {all && available.length ? 'Deselect visible' : 'Select visible'}
        </button>
        <button className="primary" disabled={!selected.length} onClick={() => add(selected)}>
          Add selected ({selected.length})
        </button>
      </footer>
    </Dialog>
  );
}
