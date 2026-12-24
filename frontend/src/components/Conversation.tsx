import { ReplyText, WelcomeQuestion } from './ReplyText';
import { BankingTools } from './BankingTools';
import { memo, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import {
  ArrowUp,
  CalendarDays,
  ChartColumn,
  ChevronDown,
  CircleHelp,
  LibraryBig,
  MessagesSquare,
  Minimize2,
  PanelRightClose,
  PencilLine,
  RefreshCw,
  Sparkles,
  Square,
  UserRoundSearch,
  X,
} from 'lucide-react';
import {
  formatCell,
  humanize,
  reportColumns,
  type Choice,
  type Dataset,
  type Metric,
  type StreamStage,
} from '../services/bankingWorkbenchApi';
import {
  dashboards,
  questionToRefine,
  sources,
  type Question,
  type Turn,
  type Workspace,
} from '../services/workspace';
import type { DashboardId } from '../types/dashboard';
import { CreditCapacityWidget } from './CreditCapacityWidget';
import { EmailCard } from './EmailCard';
import { AccountOptions } from './ScopeDetails';
import { Dialog } from './Dialog';
import { ReportChoices } from './ReportChoices';
import { LoadingStatus } from './LoadingStatus';
import { PagedRows } from './PagedRows';
import { DecisionEvidence } from './DecisionEvidence';
import { emptyReportMessage } from '../services/evidence';

type Props = {
  mode: 'center' | 'side' | 'pill';
  state: Workspace;
  accountTurn?: Turn;
  dashboard: DashboardId;
  metrics: Metric[];
  catalogLoading: boolean;
  pending: Question | null;
  liveStages?: StreamStage[];
  liveText?: string;
  draft: string;
  setDraft: (value: string) => void;
  submit: (question: Question, editing?: Turn) => void;
  choose: (choice: Choice) => void;
  stop: () => void;
  open: () => void;
  close: () => void;
  center: () => void;
  dark?: boolean;
  onOpenDate?: () => void;
};

const InlineData = memo(function InlineData({ data }: { data: Dataset }) {
  const columns = reportColumns(data.rows);
  const numeric = columns.filter((col) => typeof data.rows[0]?.[col] === 'number');
  const single =
    data.rows.length === 1 &&
    numeric.length === 1 &&
    columns.every(
      (col) => col === numeric[0] || ['unit', 'currency', 'as_of_date', 'metric', 'scope'].includes(col),
    );
  const measure = numeric[0];
  const row = data.rows[0];
  const rendered = single
    ? [
        {
          metric: row.metric ?? humanize(measure),
          value: row[measure],
          unit:
            row.unit ??
            (measure.endsWith('_lcy') ? 'LCY' : /_pct$/.test(measure) ? '%' : (row.currency ?? null)),
          scope: row.scope ?? data.scope ?? null,
          reporting_date: data.as_of_date,
        },
      ]
    : data.rows;
  const headers = single ? Object.keys(rendered[0]) : columns;
  return (
    <details open={numeric.length > 0 || data.rows.length <= 5} className="inline-data">
      <summary>
        {data.title} · {data.rows.length} {data.rows.length === 1 ? 'row' : 'rows'}
        {data.row_limit === data.rows.length && ' · limit reached'}
      </summary>
      <small>
        {sources[data.source]} · {data.as_of_date}
        {data.snapshot_at && ' · snapshot ' + data.snapshot_at}
        {data.imported_at && ' · imported ' + data.imported_at}
      </small>
      {data.message && <p>{data.message}</p>}
      {rendered.length > 0 ? (
        <PagedRows rows={rendered} title={data.title}>
          {(items, start) => (
            <div className="table-scroll" key={start} tabIndex={0} aria-label={data.title + ' data'}>
              <table>
                <thead>
                  <tr>
                    {headers.map((key) => (
                      <th key={key} scope="col">
                        {humanize(key)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {items.map((record, i) => (
                    <tr key={i}>
                      {headers.map((key) => (
                        <td key={key} className={typeof record[key] === 'number' ? 'numeric' : ''}>
                          {formatCell(key, record[key])}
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
        !data.message && <p>{emptyReportMessage(data)}</p>
      )}
    </details>
  );
});

function LiveThinkingPanel({
  stages,
  typing,
}: {
  stages: StreamStage[];
  typing: boolean;
}) {
  const [expanded, setExpanded] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  useEffect(() => {
    const start = Date.now();
    setElapsed(0);
    const timer = window.setInterval(() => {
      setElapsed(Math.max(1, Math.floor((Date.now() - start) / 1000)));
    }, 1000);
    return () => window.clearInterval(timer);
  }, []);
  const latest = stages.at(-1);
  const heading = typing
    ? `Thought process (${stages.length} steps)`
    : latest
      ? `${latest.label}…`
      : 'Thinking…';
  return (
    <div className={'thinking-panel ' + (typing ? 'is-done' : 'is-active')}>
      <button
        type="button"
        className="thinking-toggle"
        aria-expanded={expanded}
        onClick={() => setExpanded((v) => !v)}
      >
        <span className="thinking-icon" aria-hidden="true">
          <Sparkles size={14} />
        </span>
        <span className="thinking-title">{heading}</span>
        {!typing && elapsed > 0 && <span className="thinking-timer">{elapsed}s</span>}
        {!expanded && latest && !typing && (
          <span className="thinking-preview">{latest.detail}</span>
        )}
        <ChevronDown
          size={15}
          className={'thinking-chevron ' + (expanded ? 'is-open' : '')}
          aria-hidden="true"
        />
      </button>
      {!expanded && !typing && stages.length === 0 && (
        <p className="thinking-sub">Preparing live Oracle &amp; MCP pipeline…</p>
      )}
      {expanded && (
        <div className="thinking-body">
          {stages.length === 0 ? (
            <p className="thinking-sub">Connecting through mcp-gateway to load skill context…</p>
          ) : (
            <ol className="thinking-steps">
              {stages.map((s, idx) => {
                const active = idx === stages.length - 1 && !typing;
                return (
                  <li key={idx} className={'thinking-step ' + (active ? 'is-active' : 'is-done')}>
                    <span className="thinking-dot" aria-hidden="true" />
                    <div>
                      <strong>{s.label}</strong>
                      <p>{s.detail}</p>
                    </div>
                  </li>
                );
              })}
            </ol>
          )}
        </div>
      )}
    </div>
  );
}

function TraceThinkingPanel({ trace }: { trace: NonNullable<Turn['trace']> }) {
  const [expanded, setExpanded] = useState(false);
  return (
    <div className="thinking-panel is-done">
      <button
        type="button"
        className="thinking-toggle"
        aria-expanded={expanded}
        onClick={() => setExpanded((v) => !v)}
      >
        <span className="thinking-icon" aria-hidden="true">
          <Sparkles size={14} />
        </span>
        <span className="thinking-title">Show thinking</span>
        <span className="thinking-count">{trace.length} steps</span>
        <ChevronDown
          size={15}
          className={'thinking-chevron ' + (expanded ? 'is-open' : '')}
          aria-hidden="true"
        />
      </button>
      {expanded && (
        <div className="thinking-body">
          <ol className="thinking-steps">
            {trace.map(({ node, detail, status }, i) => (
              <li
                key={node + i}
                className={
                  'thinking-step ' + (status === 'ok' ? 'is-done' : status === 'skipped' ? 'is-skipped' : 'is-warn')
                }
              >
                <span className="thinking-dot" aria-hidden="true" />
                <div>
                  <strong>
                    {humanize(node)}
                    <small>{status === 'ok' ? 'Checked' : humanize(status)}</small>
                  </strong>
                  <p>{detail}</p>
                </div>
              </li>
            ))}
          </ol>
        </div>
      )}
    </div>
  );
}

function Answer({
  turn,
  picker,
  latest,
  busy,
  choose,
  submit,
  refine,
}: {
  turn: Turn;
  picker?: ReactNode;
  latest: boolean;
  busy: boolean;
  choose: Props['choose'];
  submit: Props['submit'];
  refine: (turn: Turn, value: string) => void;
}) {
  const editable = latest ? questionToRefine(turn) : null;
  const timestamp = useMemo(() => {
    const at = new Date(turn.at);
    return {
      title: at.toLocaleString(),
      time: at.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    };
  }, [turn.at]);
  return (
    <article className="exchange">
      <p className="question">{turn.question.label || turn.question.prompt}</p>
      <div className="byline">
        <img src="/rumango-logo.png" alt="" />
        {turn.agent?.name || 'Assistant'}
        {turn.agent && (
          <details>
            <summary>
              Details <ChevronDown size={12} />
            </summary>
            <small>
              {turn.agent.model} · {humanize(turn.agent.status)}
            </small>
          </details>
        )}
        <time title={timestamp.title} dateTime={turn.at}>
          {timestamp.time}
        </time>
      </div>
      {turn.agent?.squad && (
        <div className="squad-badges" aria-label="Deployed agents">
          <span className="squad-tier">{turn.agent.squad.complexity}</span>
          {turn.agent.squad.primary_agents.map((name) => (
            <span className="squad-chip is-primary" key={'p-' + name}>
              {name}
            </span>
          ))}
          {turn.agent.squad.backing_agents.length > 0 && (
            <span className="squad-sep">backed by</span>
          )}
          {turn.agent.squad.backing_agents.map((name) => (
            <span className="squad-chip is-backing" key={'b-' + name}>
              {name}
            </span>
          ))}
        </div>
      )}
      {!!turn.trace?.length && <TraceThinkingPanel trace={turn.trace} />}
      <div className={turn.error ? 'error' : 'answer'}>
        <ReplyText turn={turn} latest={latest} />
        {picker}
        {turn.datasets?.map((data, i) => (
          <InlineData key={i} data={data} />
        ))}
        {turn.credit && (
          <CreditCapacityWidget
            assessment={turn.credit}
            busy={busy || !latest}
            onSimulate={(prompt) => submit({ prompt })}
          />
        )}
        {turn.emailDraft && <EmailCard draft={turn.emailDraft} autoOpen={latest} />}
      </div>
      <div className="answer-tools">
        <DecisionEvidence turn={turn} />
      </div>
      {latest && (
        <div className="choices">
          {turn.choices
            ?.filter((choice) => typeof choice.account_id !== 'string')
            .map((choice, index) => (
              <button key={index} disabled={busy} onClick={() => choose(choice)}>
                {choice.label}
              </button>
            ))}
          {turn.needsIdentifier && <small>Enter the account number again to retry.</small>}
          {editable !== null ? (
            <button disabled={busy} onClick={() => refine(turn, editable)}>
              <PencilLine size={14} />
              {editable ? 'Refine question' : 'Ask another question'}
            </button>
          ) : (
            !picker && !turn.error && !turn.appliedActions && !!turn.datasets?.length && (
              <button disabled={busy} onClick={() => submit(turn.question)}>
                <RefreshCw size={13} />
                Refresh
              </button>
            )
          )}
        </div>
      )}
    </article>
  );
}

const demoExamples: Partial<Record<DashboardId, string>> = {
  'all-scope': 'Tell me about Andrew Zainga, Lilongwe branches, and active loans',
  'customer-360': 'CIF 2193247 loan affordability',
  rm: 'Tell me about andrew',
  credit: 'Show NPL by branch',
  'agency-banking': 'Show top 3 deposit inflows',
};
export function Conversation({
  mode,
  accountTurn,
  state,
  dashboard,
  metrics,
  catalogLoading,
  pending,
  liveStages = [],
  liveText = '',
  draft: unsent,
  setDraft: setUnsent,
  submit,
  choose,
  stop,
  open,
  close,
  center,
  dark = false,
  onOpenDate,
}: Props) {
  const [catalog, setCatalog] = useState(false);
  const textarea = useRef<HTMLTextAreaElement>(null);
  const log = useRef<HTMLDivElement>(null);
  const openButton = useRef<HTMLButtonElement>(null);
  const focusAfterToggle = useRef(false);
  useLayoutEffect(() => {
    if (!focusAfterToggle.current) return;
    focusAfterToggle.current = false;
    // The control used to change views unmounts. Preserve keyboard focus
    // without bringing up the phone keyboard or scrolling the reports.
    (mode === 'pill' ? openButton : log).current?.focus({ preventScroll: true });
  }, [mode]);
  // An edit is local to this conversation. Keep any unsent draft intact, and
  // discard the edit when another answer or a different thread becomes active.
  const [edit, setEdit] = useState<{ turn: Turn; value: string } | null>(null);
  const editing = edit && edit.turn === state.turns.at(-1) ? edit : null;
  const draft = editing ? editing.value : unsent;
  const setDraft = (value: string) => (editing ? setEdit({ ...editing, value }) : setUnsent(value));
  const refine = (turn: Turn, value: string) => {
    setEdit({ turn, value });
    requestAnimationFrame(() => {
      textarea.current?.focus();
      textarea.current?.setSelectionRange(value.length, value.length);
    });
  };
  const pill = mode === 'pill';
  const conversation = useRef<HTMLElement>(null);
  // The minimized composer overlays the reports. Only the scroll end needs
  // extra room, including when a draft wraps or account choices expand.
  useLayoutEffect(() => {
    const node = conversation.current;
    const area = node?.parentElement;
    if (!pill || !area || !node) return;
    const observer = new ResizeObserver(([entry]) => {
      const height = entry.borderBoxSize?.[0]?.blockSize ?? node.offsetHeight;
      area.style.setProperty('--composer-height', Math.ceil(height) + 'px');
    });
    observer.observe(node);
    return () => {
      observer.disconnect();
      area.style.removeProperty('--composer-height');
    };
  }, [pill]);
  const picker = accountTurn && !pending && !editing && (!pill || accountTurn.account_selection) && (
    <div className="choices account-prompt">
      {state.context.cif ? (
        <AccountOptions
          key={JSON.stringify([state.context.cif, state.as_of_date, accountTurn.at])}
          context={state.context}
          date={state.as_of_date}
          choose={choose}
          active={accountTurn}
        />
      ) : (
        <button
          onClick={() => {
            setDraft('CIF ');
            textarea.current?.focus();
          }}
        >
          Enter a CIF
        </button>
      )}
    </div>
  );
  const empty = !state.turns.length && !pending;
  const welcome = mode === 'center' && empty;
  const recommendation = __C360_TEST_FIXTURE__ && demoExamples[dashboard];
  const example =
    recommendation ||
    (dashboard === 'customer-360' ? 'Find a customer' : dashboard === 'rm' ? 'Find a manager' : null);
  const featured = metrics.find((m) => m.id === 'c360-accounts') || metrics[0];
  const send = (question: Question) => {
    if (pending) return;
    submit(question);
  };
  useLayoutEffect(() => {
    const box = textarea.current;
    if (box) {
      box.style.height = 'auto';
      // Empty composers already have a one-row minimum. Measuring here would
      // force the browser to lay out the entire incoming dashboard.
      if (draft) box.style.height = box.scrollHeight + 'px';
    }
  }, [draft, mode]);
  useEffect(() => {
    const box = log.current;
    const last = box?.lastElementChild;
    if (!box || !last) return;
    // Start at the latest question when the answer fills several screens.
    box.scrollTop += last.getBoundingClientRect().top - box.getBoundingClientRect().top - 16;
  }, [state.turns, pending, mode]);

  return (
    <section
      ref={conversation}
      className={'conversation ' + mode + (welcome ? ' welcome-chat' : '')}
      aria-label="Conversation"
      onKeyDown={(event) => {
        if (
          mode === 'side' &&
          event.key === 'Escape' &&
          !event.nativeEvent.isComposing &&
          !(event.target as Element).closest('dialog')
        ) {
          event.stopPropagation();
          focusAfterToggle.current = true;
          close();
        }
      }}
    >
      {mode === 'side' && (
        <header className="conversation-head">
          <MessagesSquare size={18} />
          <h2>Conversation</h2>
          <button onClick={center} title="Center conversation" aria-label="Center conversation">
            <Minimize2 size={17} />
          </button>
          <button
            onClick={() => {
              focusAfterToggle.current = true;
              close();
            }}
            title="Close conversation"
            aria-label="Close conversation"
          >
            <PanelRightClose size={18} />
          </button>
        </header>
      )}
      {welcome && (
        <div className="intro">
          <WelcomeQuestion />
        </div>
      )}
      {!pill && !welcome && (
        <div className="log" role="log" ref={log} tabIndex={0} aria-label="Conversation messages">
          {empty && <p className="muted">No messages yet.</p>}
          {state.turns.map((turn, i) => (
            <Answer
              key={turn.at + i}
              turn={turn}
              latest={turn === state.turns.at(-1)}
              picker={turn === state.turns.at(-1) ? picker : null}
              busy={!!pending || !!editing}
              refine={refine}
              choose={choose}
              submit={send}
            />
          ))}
          {pending && (
            <div className="exchange">
              <p className="question">{pending.label || pending.prompt}</p>
              <div className="live-flow" role="status" aria-live="polite">
                <LiveThinkingPanel stages={liveStages} typing={!!liveText} />
                {liveText && (
                  <div className="answer live-stream">
                    <p>
                      {liveText}
                      <span className="live-cursor" aria-hidden="true" />
                    </p>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      )}
      {pill && picker}
      <div className="composer-wrap">
        <form
          className="composer"
          onSubmit={(event) => {
            event.preventDefault();
            if (pending || !draft.trim()) return;
            submit({ prompt: draft.trim() }, editing?.turn);
            setEdit(null);
          }}
        >
          {pill && pending && (
            <LoadingStatus
              label={liveStages.at(-1)?.label ? `${liveStages.at(-1)!.label}…` : 'Thinking…'}
              compact
            />
          )}
          <textarea
            aria-label="Ask a question"
            placeholder={
              pill && pending
                ? 'Working…'
                : pill
                  ? 'Ask anything…'
                  : dashboard === 'all-scope'
                    ? 'Ask anything across all desks, RMs, branches, loans, P&L, or a CIF…'
                    : dashboard === 'customer-360'
                      ? 'Ask a question or enter a CIF or account number…'
                      : 'Ask a question or describe a report…'
            }
            maxLength={2000}
            ref={textarea}
            value={draft}
            rows={1}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Escape' && editing && !event.nativeEvent.isComposing) {
                event.preventDefault();
                event.stopPropagation();
                setEdit(null);
              }
              if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                event.preventDefault();
                event.currentTarget.form?.requestSubmit();
              }
            }}
          />
          <div className="composer-actions">
            {editing ? (
              <button type="button" onClick={() => setEdit(null)} aria-label="Cancel edit">
                <X size={16} />
                Cancel edit
              </button>
            ) : (
              <>
                <button type="button" onClick={() => setCatalog(true)} aria-label="Report catalog">
                  <LibraryBig size={16} />
                  <span>Reports</span>
                </button>
                {onOpenDate && (
                  <button
                    type="button"
                    className="composer-date"
                    title="Change reporting date"
                    aria-label={'Reporting date ' + state.as_of_date}
                    onClick={onOpenDate}
                  >
                    <CalendarDays size={15} />
                    <span>{state.as_of_date}</span>
                  </button>
                )}
                <BankingTools dark={dark} hasExistingWidgets={state.entries.length > 0} />
              </>
            )}
            {pill && (
              <button
                ref={openButton}
                type="button"
                onClick={() => {
                  focusAfterToggle.current = true;
                  open();
                }}
                aria-label="Open conversation"
                title="Open conversation"
              >
                <MessagesSquare size={16} />
              </button>
            )}
            {pending ? (
              <button type="button" className="send waiting" aria-label="Stop" title="Stop" onClick={stop}>
                <Square size={14} />
              </button>
            ) : (
              <button className="send" type="submit" aria-label="Send" title="Send" disabled={!draft.trim()}>
                <ArrowUp size={20} />
              </button>
            )}
          </div>
        </form>
        {welcome && (
          <div className="suggestions">
            <button onClick={() => send({ prompt: 'What can I ask?' })}>
              <CircleHelp />
              <span>What can I ask?</span>
            </button>
            {example && (
              <button
                onClick={() => {
                  if (recommendation) send({ prompt: recommendation });
                  else {
                    setDraft(dashboard === 'customer-360' ? 'CIF ' : 'RM ID ');
                    textarea.current?.focus();
                  }
                }}
              >
                <UserRoundSearch />
                <span>{example}</span>
              </button>
            )}
            {featured && (
              <button onClick={() => send({ prompt: 'Show ' + featured.title, ids: [featured.id] })}>
                <ChartColumn />
                <span>{featured.title}</span>
              </button>
            )}
          </div>
        )}
      </div>
      {catalog && (
        <Dialog title={dashboards[dashboard] + ' reports'} close={() => setCatalog(false)}>
          {catalogLoading ? (
            <LoadingStatus label="Loading reports…" />
          ) : !metrics.length ? (
            <p>No reports available for this scope.</p>
          ) : (
            <ReportChoices
              metrics={metrics}
              busy={!!pending}
              choose={(metric) => {
                setCatalog(false);
                send({ prompt: 'Show ' + metric.title, ids: [metric.id] });
              }}
            />
          )}
        </Dialog>
      )}
    </section>
  );
}
