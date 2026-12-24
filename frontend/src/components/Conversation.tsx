import { ReplyText, WelcomeQuestion } from './ReplyText';
import { memo, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import {
  ArrowUp,
  ChartColumn,
  ChevronDown,
  CircleHelp,
  LibraryBig,
  MessagesSquare,
  Minimize2,
  PanelRightClose,
  PencilLine,
  RefreshCw,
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
  draft: string;
  setDraft: (value: string) => void;
  submit: (question: Question, editing?: Turn) => void;
  choose: (choice: Choice) => void;
  stop: () => void;
  open: () => void;
  close: () => void;
  center: () => void;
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
      </div>
      <div className="answer-tools">
        <DecisionEvidence turn={turn} />
        {!turn.evidence?.length && !!turn.trace?.length && (
          <details className="review-trace">
            <summary>Review steps ({turn.trace.length})</summary>
            <ol>
              {turn.trace.map(({ node, detail, status }, i) => (
                <li key={node + i}>
                  <strong>{humanize(node)}</strong>
                  <small>{status === 'ok' ? 'Checked' : humanize(status)}</small>
                  <p>{detail}</p>
                </li>
              ))}
            </ol>
          </details>
        )}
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
  'customer-360': 'CIF DEMO-CIF-001',
  rm: 'RM ID DEMO-RM-01',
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
  draft: unsent,
  setDraft: setUnsent,
  submit,
  choose,
  stop,
  open,
  close,
  center,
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
              <p className="processing">
                <LoadingStatus label="Preparing reply…" />
              </p>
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
          {pill && pending && <LoadingStatus label="Preparing reply…" compact />}
          <textarea
            aria-label="Ask a question"
            placeholder={
              pill && pending
                ? 'Working…'
                : pill
                  ? 'Ask anything…'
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
              <button type="button" onClick={() => setCatalog(true)} aria-label="Report catalog">
                <LibraryBig size={16} />
                Reports
              </button>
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
