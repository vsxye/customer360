import { useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import {
  ArrowLeft,
  ArrowRight,
  ChevronsDownUp,
  ChevronsUpDown,
  GripVertical,
  LayoutGrid,
  Maximize2,
  Minimize2,
  MoveHorizontal,
  MoveVertical,
  RefreshCw,
  RotateCcw,
  X,
} from 'lucide-react';
import type { Question, Workspace } from '../services/workspace';
import { moveEntry, sources } from '../services/workspace';
import { CreditCapacityWidget } from './CreditCapacityWidget';
import { Result } from './Report';

type Props = {
  state: Workspace;
  header?: (controls: ReactNode, reveal: (id: string) => void) => ReactNode;
  update: (state: Workspace) => void;
  dark: boolean;
  busy: boolean;
  skeleton: number;
  refreshing?: string;
  submit: (question: Question) => void;
};

export function Canvas({ state, header, update, dark, busy, refreshing, skeleton, submit }: Props) {
  const { entries, credit, background } = state;
  const drag = useRef<number | null>(null);
  const grid = useRef<HTMLDivElement>(null);
  const creditTile = useRef<HTMLDivElement>(null);
  const previous = useRef({ count: entries.length, credit });
  const [focused, focus] = useState<string | null>(null);
  const active = entries.find((entry) => entry.tile === focused);
  const allCollapsed = entries.every((entry) => entry.collapsed);
  const tileIds = entries.map((entry) => entry.tile).join('|');
  useLayoutEffect(() => {
    // Give each widget just enough grid rows for its contents. Subsequent
    // widgets can fill the gap under a short table or a collapsed chart.
    const container = grid.current!;
    const tiles = Array.from(container.children) as HTMLElement[];
    const observer = new ResizeObserver((changes) => {
      // Read from the observer's layout snapshot. Interleaving geometry reads
      // and grid writes would force a complete layout for every single tile.
      const spans = changes.map(({ target, borderBoxSize }) => {
        const height = borderBoxSize?.[0]?.blockSize ?? target.getBoundingClientRect().height;
        return [target as HTMLElement, 'span ' + Math.ceil((height + 12) / 4)] as const;
      });
      for (const [tile, span] of spans) {
        if (tile.style.gridRowEnd !== span) tile.style.gridRowEnd = span;
      }
      container.dataset.packed = 'true';
    });
    for (const tile of tiles) observer.observe(tile, { box: 'border-box' });
    return () => observer.disconnect();
  }, [tileIds, !!credit, skeleton, active?.tile]);
  useEffect(() => {
    const { count, credit: priorCredit } = previous.current;
    previous.current = { count: entries.length, credit };
    const newAssessment = credit && credit !== priorCredit;
    if (!newAssessment && (!count || entries.length <= count)) return;
    // A credit or risk review replaces a separate, scrollable card. Restore
    // the grid first so that the requested result is visible before scrolling.
    focus(null);
    const frame = requestAnimationFrame(() => {
      if (newAssessment) {
        const tile = creditTile.current;
        if (!tile) return;
        tile.scrollTop = 0;
        tile.scrollIntoView({ block: 'start' });
      } else {
        grid.current?.children[count + Number(!!credit)]?.scrollIntoView({ block: 'nearest' });
      }
    });
    return () => cancelAnimationFrame(frame);
  }, [entries.length, credit]);
  const reset = () => {
    focus(null);
    update({
      ...state,
      entries: entries
        .map((e) => ({ ...e, forceFull: false, width: undefined, collapsed: false, tall: false }))
        .sort((a, b) => a.order - b.order),
    });
  };

  const reveal = (id: string) => {
    const match =
      entries.find((entry) => entry.id === id && entry.as_of_date === state.as_of_date) ??
      entries.find((entry) => entry.id === id);
    if (!match) return;
    focus(null);
    if (match.collapsed)
      update({
        ...state,
        entries: entries.map((entry) => (entry === match ? { ...entry, collapsed: false } : entry)),
      });
    requestAnimationFrame(() => {
      const target = grid.current?.children[entries.indexOf(match) + Number(!!credit)];
      target?.querySelector<HTMLButtonElement>('.entry-title')?.focus({ preventScroll: true });
      target?.scrollIntoView({ block: 'start' });
    });
  };
  const controls = active ? (
    <button onClick={() => focus(null)}>
      <Minimize2 size={14} />
      Show all widgets
    </button>
  ) : (
    entries.length > 0 && (
      <div className="layout-actions">
        {entries.length > 1 && (
          <button
            aria-label={allCollapsed ? 'Expand all' : 'Collapse all'}
            title={allCollapsed ? 'Expand all' : 'Collapse all'}
            onClick={() =>
              update({
                ...state,
                entries: entries.map((entry) => ({ ...entry, collapsed: !allCollapsed })),
              })
            }
          >
            {allCollapsed ? <ChevronsUpDown size={15} /> : <ChevronsDownUp size={15} />}
            <span>{allCollapsed ? 'Expand all' : 'Collapse all'}</span>
          </button>
        )}
        <button onClick={reset}>
          <RotateCcw size={14} />
          Reset layout
        </button>
      </div>
    )
  );

  // Typing, fetching the catalog and updating history should not redraw
  // reports. Keep actions current even when their rendered tiles are reused.
  const actions = useRef({ update, submit });
  useLayoutEffect(() => {
    actions.current = { update, submit };
  }, [update, submit]);
  const tiles = useMemo(() => {
    const { entries } = state;
    const move = (from: number, to: number) =>
      actions.current.update({ ...state, entries: moveEntry(entries, from, to) });
    return entries.map((entry, i) => {
      const patch = (next: Partial<typeof entry>) =>
        actions.current.update({
          ...state,
          entries: entries.map((e) => (e === entry ? { ...entry, ...next } : e)),
        });
      return (
        <div
          key={entry.tile}
          aria-busy={refreshing === entry.tile}
          className={
            'tile' +
            (active === entry ? ' focused' : '') +
            (entry.forceFull
              ? ' wide'
              : entry.width === 'third'
                ? ' width-third'
                : entry.width === 'half'
                  ? ' width-half'
                  : '') +
            (entry.tall ? ' tall' : '') +
            (entry.collapsed ? ' collapsed' : '')
          }
          onDragOver={(event) => {
            if (drag.current !== null) event.preventDefault();
          }}
          onDrop={(event) => {
            event.preventDefault();
            if (drag.current !== null) move(drag.current, i);
            drag.current = null;
          }}
        >
          <div className="tile-bar" role="group" aria-label={entry.title + ' layout'}>
            <span
              draggable
              title="Drag to rearrange"
              onDragStart={(event) => {
                event.dataTransfer.setData('text/plain', String(i));
                event.dataTransfer.effectAllowed = 'move';
                drag.current = i;
              }}
              onDragEnd={() => {
                drag.current = null;
              }}
            >
              <GripVertical size={16} />
              <span
                title={sources[entry.source]}
                className={
                  'source ' +
                  (entry.source === 'oracle-thin' || entry.source === 'postgres-snapshot' ? 'live' : '')
                }
              >
                {__C360_TEST_FIXTURE__ && (entry.source === 'demo' || entry.source === 'demo-reporting')
                  ? 'Demo'
                  : sources[entry.source]}
              </span>
            </span>
            {!active && entries.length > 1 && (
              <>
                <button
                  aria-label="Move earlier"
                  title="Move earlier"
                  disabled={i === 0}
                  onClick={() => move(i, i - 1)}
                >
                  <ArrowLeft />
                </button>
                <button
                  aria-label="Move later"
                  title="Move later"
                  disabled={i === entries.length - 1}
                  onClick={() => move(i, i + 1)}
                >
                  <ArrowRight />
                </button>
              </>
            )}
            {!active && (
              <>
                <button
                  aria-label="Full width"
                  title="Full width"
                  aria-pressed={!!entry.forceFull}
                  onClick={() => patch({ forceFull: !entry.forceFull })}
                >
                  <MoveHorizontal />
                </button>
                <button
                  aria-label="Taller card"
                  title="Taller card"
                  aria-pressed={!!entry.tall}
                  onClick={() => patch({ tall: !entry.tall })}
                >
                  <MoveVertical />
                </button>
              </>
            )}
            <button
              aria-label={(active ? 'Restore ' : 'Maximize ') + entry.title}
              title={active ? 'Show all widgets' : 'Maximize widget'}
              onClick={() => {
                if (!active && entry.collapsed) patch({ collapsed: false });
                focus(active ? null : entry.tile);
                requestAnimationFrame(() => grid.current?.scrollIntoView({ block: 'start' }));
              }}
            >
              {active ? <Minimize2 /> : <Maximize2 />}
            </button>
            <button
              disabled={busy}
              aria-busy={refreshing === entry.tile}
              title="Refresh report"
              aria-label={'Refresh ' + entry.title}
              onClick={() =>
                actions.current.submit({
                  ...entry.question,
                  label: 'Refresh ' + entry.title,
                  refresh: { tile: entry.tile, date: entry.as_of_date },
                })
              }
            >
              <RefreshCw className={refreshing === entry.tile ? 'progress-ring' : undefined} />
            </button>
          </div>
          <Result
            entry={entry}
            expanded={active === entry}
            dark={dark}
            open={!entry.collapsed}
            onToggle={() => patch({ collapsed: !entry.collapsed })}
            onRemove={() =>
              actions.current.update({ ...state, entries: entries.filter((item) => item !== entry) })
            }
            onCustomize={(change) =>
              patch({
                ...Object.fromEntries(Object.entries(change).map(([k, v]) => [k, v ?? undefined])),
                ...('gradient' in change && change.gradient
                  ? { colorOverride: undefined, seriesColors: undefined }
                  : {}),
                ...('colorOverride' in change ? { gradient: undefined, seriesColors: undefined } : {}),
              })
            }
          />
        </div>
      );
    });
  }, [state, active, dark, busy, refreshing]);

  return (
    <section
      aria-label="Report canvas"
      className="canvas"
      style={{ backgroundColor: background }}
      onKeyDown={(event) => {
        if (active && event.key === 'Escape') {
          event.stopPropagation();
          focus(null);
        }
      }}
    >
      {header ? (
        header(controls, reveal)
      ) : (
        <div className="board-head">
          <h2>
            <LayoutGrid size={17} /> Widgets <span>{entries.length + Number(!!credit)}</span>
          </h2>
          {controls}
        </div>
      )}
      <div className={'report-grid' + (active ? ' focus-grid' : '')} ref={grid}>
        {credit && (
          <div className="tile credit-tile" ref={creditTile}>
            <div className="tile-bar">
              <button
                aria-label="Remove credit assessment"
                onClick={() => update({ ...state, credit: null })}
              >
                <X />
              </button>
            </div>
            <CreditCapacityWidget
              key={JSON.stringify(credit.inputs)}
              assessment={credit}
              busy={busy}
              onSimulate={(prompt) => submit({ prompt: prompt + ' Show a credit assessment widget.' })}
            />
          </div>
        )}
        {tiles}
        {Array.from({ length: Math.min(4, skeleton) }, (_, index) => (
          <div className="tile loading" aria-hidden={index !== 0} key={index}>
            <span className="visually-hidden" role="status">Loading reports…</span>
            <i />
            <i />
            <i />
          </div>
        ))}
      </div>
      {!header && !entries.length && !skeleton && !credit && (
        <p className="canvas-empty">Ask for a chart or report to add it here.</p>
      )}
    </section>
  );
}
