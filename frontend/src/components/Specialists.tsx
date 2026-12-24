import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent } from 'react';
import { Activity, ArrowUpRight, Bot, ChevronRight, LoaderCircle, RotateCw } from 'lucide-react';
import { fetchJson, humanize, type Agent } from '../services/bankingWorkbenchApi';
import { serviceCheck, type CheckAccess, type ServiceCheck } from '../services/serviceCheck';
import { reason } from '../services/history';
import { dashboards } from '../services/workspace';
import type { DashboardId } from '../types/dashboard';
import { Dialog } from './Dialog';
import '../specialists.css';

function CheckServices({ access, date }: { access: CheckAccess; date: string }) {
  const task = useRef<AbortController | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<ServiceCheck | null>(null);
  useEffect(() => () => task.current?.abort(), []);

  async function check() {
    if (task.current) {
      task.current.abort();
      task.current = null;
      setBusy(false);
      return;
    }
    const ctrl = new AbortController();
    task.current = ctrl;
    setBusy(true);
    setResult(null);
    try {
      const signal = AbortSignal.any([ctrl.signal, AbortSignal.timeout(24000)]);
      const read = (path: string) =>
        fetchJson<unknown>(path, {
          signal,
          mode: 'same-origin',
          credentials: 'same-origin',
          redirect: 'error',
        }).catch(() => null);
      const [health, reporting, model] = await Promise.all([
        read('/health'),
        read('/reporting/status'),
        access === 'admin' ? read('/health/model') : null,
      ]);
      if (!ctrl.signal.aborted) setResult(serviceCheck(health, reporting, model, access, date));
    } finally {
      if (task.current === ctrl) {
        task.current = null;
        setBusy(false);
      }
    }
  }

  return (
    <div className="service-check">
      <button type="button" onClick={() => void check()}>
        {busy ? <LoaderCircle className="progress-ring" size={16} /> : <Activity size={16} />}
        {busy ? 'Cancel check' : result ? 'Check again' : 'Check services'}
      </button>
      <div role="status" aria-live="polite">
        {busy && <small>Checking services…</small>}
        {!!result?.rows.length && (
          <dl>
            {result.rows.map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
        )}
        {result?.notice && <small>{result.notice}</small>}
      </div>
    </div>
  );
}

type Specialist = Agent & {
  dashboard_id: DashboardId;
  training_count?: number;
  intent_training_count?: number;
  model_profile?: string;
  router_base?: string | null;
  answer_model?: string | null;
  embedding_model?: string | null;
};

const descriptions: Record<DashboardId, string> = {
  'all-scope': 'Ask across every authorized desk — deploys 1–2 primary and 0–2 backing agents via mcp-gateway.',
  'customer-360': 'Review accounts, loans, repayments and a customer’s financial position.',
  rm: 'Compare relationship portfolios, deposit rankings and loan performance.',
  ceo: 'Track profitability, operating efficiency and concentration risk across the bank.',
  cfo: 'Review income, fees, general ledger balances and branch profitability.',
  'head-of-business': 'Compare business segments, deposit trends and active loan repayments.',
  marketing: 'Explore onboarding, the deposit mix and dormant accounts by branch.',
  credit: 'Review arrears, non-performing loans and large credit exposures.',
  'agency-banking': 'Compare branch balances and inflows in local and account currencies.',
};

// Each specialist has a distinct outline, even with high contrast or no colour.
const silhouettes = {
  'all-scope': (
    <>
      <circle cx="18" cy="18" r="5" />
      <path d="M18 7v4m0 14v4M7 18h4m14 0h4m-18-8 3 3m10 10 3 3m0-16-3 3M14 23l-3 3" />
    </>
  ),
  'customer-360': (
    <>
      <path d="M18 10V7M7 19H4v5h3m22-5h3v5h-3" />
      <circle cx="18" cy="5" r="2" />
    </>
  ),
  rm: <path d="M5 22v-4a13 13 0 0 1 26 0v6c0 5-3 7-9 7h-3M5 19H3v5h2m26-5h2v5h-2" />,
  ceo: <path d="m10 10-1-6 5 3 4-5 4 5 5-3-1 6M7 21H4m25 0h3" />,
  cfo: (
    <>
      <path d="M10 10V7m16 3V7M7 21H4m25 0h3M17 20h2" />
      <circle cx="13.5" cy="20" r="3.5" />
      <circle cx="22.5" cy="20" r="3.5" />
    </>
  ),
  'head-of-business': <path d="M11 10 8 5m17 5 3-5M7 17 3 15v8l4 2m22-8 4-2v8l-4 2" />,
  marketing: <path d="M18 10V8m-4-2q4-4 8 0m-11-3q7-6 14 0M7 19l-3-2v8l3-2m22-4 3-2v8l-3-2" />,
  credit: <path d="m8 12 10-8 10 8M7 20H4v4l3 2m22-6h3v4l-3 2M14 16l2 1m6-1-2 1" />,
  'agency-banking': <path d="M9 11V7h18v4M7 18H4v5h3m22-5h3v5h-3M14 7V4h8v3" />,
};

function Portrait({ board }: { board: DashboardId }) {
  return (
    <span className="specialist-portrait" data-role={board} aria-hidden="true">
      <svg
        viewBox="0 0 36 36"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.9"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <rect x="7" y="10" width="22" height="18" rx={board === 'rm' || board === 'marketing' ? 9 : 6} />
        {silhouettes[board]}
        <path d="M13.5 19v2m9-2v2" strokeWidth="2.3" />
        {board !== 'cfo' && board !== 'credit' && <path d="M16 24q2 1.5 4 0" strokeWidth="1.4" />}
      </svg>
    </span>
  );
}

function reportCount(agent: Agent) {
  const n = agent.tools?.length ?? 0;
  return n + (n === 1 ? ' report' : ' reports');
}

// The directory describes configured specialists. Service availability is
// established separately by the explicit checks above.
function profileStatus(agent: Agent) {
  if (__C360_TEST_FIXTURE__) return humanize(agent.status);
  return agent.status === 'ready' ? 'Configured' : 'Unverified';
}

function Profile({ agent, current, open }: { agent: Specialist; current: boolean; open: () => void }) {
  const board = agent.dashboard_id;
  const models = [
    ['Retrieval model', agent.model],
    ['Configured language model', agent.language_model],
    ['Router', agent.router_base],
    ['Explanations', agent.answer_model],
    ['Embeddings', agent.embedding_model],
    ['Classifier examples', agent.intent_training_count?.toLocaleString('en-US')],
    ['Lexical examples', agent.training_count?.toLocaleString('en-US')],
  ];
  return (
    <>
      <div className="specialist-summary">
        <Portrait board={board} />
        <div>
          <strong>
            {profileStatus(agent)} · {reportCount(agent)}
          </strong>
          <p>{descriptions[board]}</p>
        </div>
      </div>
      <dl className="specialist-models">
        {models.map(
          ([label, value]) =>
            value && (
              <div key={String(label)}>
                <dt>{label}</dt>
                <dd>{value}</dd>
              </div>
            ),
        )}
      </dl>
      <footer>
        <small>{!__C360_TEST_FIXTURE__ && agent.model_profile ? humanize(agent.model_profile) + ' profile' : null}</small>
        <button type="button" className="primary" onClick={open}>
          {current ? 'Return to dashboard' : 'Open dashboard'} <ArrowUpRight size={16} aria-hidden="true" />
        </button>
      </footer>
    </>
  );
}

function navigateCards(event: KeyboardEvent<HTMLDivElement>) {
  if (event.altKey || event.ctrlKey || event.metaKey) return;
  const cards = Array.from(event.currentTarget.querySelectorAll('button'));
  const i = cards.indexOf(event.target as HTMLButtonElement);
  if (i < 0 || cards.length < 2) return;
  const stride = cards[1].offsetTop === cards[0].offsetTop ? 2 : 1;
  const targets: Record<string, number> = {
    ArrowRight: i + 1,
    ArrowLeft: i - 1,
    ArrowUp: i - stride,
    ArrowDown: i + stride,
    Home: 0,
    End: cards.length - 1,
  };
  if (!Object.hasOwn(targets, event.key)) return;
  event.preventDefault();
  cards[targets[event.key]]?.focus();
}

export function AgentDetails({
  access,
  date,
  available,
  dashboard,
  close,
  latest,
  openDashboard,
}: {
  dashboard: DashboardId;
  available: DashboardId[];
  access: CheckAccess | null;
  date: string;
  close: () => void;
  latest?: Agent;
  openDashboard: (dashboard: DashboardId) => void;
}) {
  const [agents, setAgents] = useState<Specialist[]>([]);
  const [message, setMessage] = useState('');
  const [attempt, setAttempt] = useState(0);
  const [selected, setSelected] = useState<DashboardId>();
  const [showProfile, setShowProfile] = useState(false);
  const origin = useRef<HTMLButtonElement | null>(null);
  const profile = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const ctrl = new AbortController();
    fetchJson<{ agents: Specialist[] }>('/agents', { signal: ctrl.signal })
      .then((data) => {
        if (!data.agents?.length) throw new Error('No specialists reported.');
        if (!ctrl.signal.aborted) setAgents(data.agents);
      })
      .catch((error) => {
        if (!ctrl.signal.aborted) setMessage(reason(error));
      });
    return () => ctrl.abort();
  }, [attempt]);

  // Restrict both panels to the intersection of session grants and the current API response.
  const allowed = agents.filter((agent) => available.includes(agent.dashboard_id));
  const agent = allowed.find((item) => item.dashboard_id === selected);
  const detail = !!agent && showProfile;
  const last = allowed.find((item) => item.dashboard_id === latest?.dashboard_id);
  useLayoutEffect(() => {
    if (detail) {
      if (profile.current) profile.current.scrollTop = 0;
    } else if (origin.current) {
      origin.current.focus({ preventScroll: true });
      origin.current = null;
    }
  }, [detail]);

  return (
    <Dialog
      title={detail ? agent.name : 'Dashboard specialists'}
      close={close}
      back={detail ? () => setShowProfile(false) : undefined}
    >
      <div className="specialist-deck">
        <div className="specialist-list" inert={detail}>
          {message ? (
            <div className="specialist-notice" role="alert">
              {message}
              <button
                type="button"
                onClick={() => {
                  setMessage('');
                  setAttempt((n) => n + 1);
                }}
              >
                <RotateCw size={16} /> Retry
              </button>
            </div>
          ) : !agents.length ? (
            <div className="specialist-notice" role="status">
              <LoaderCircle className="progress-ring" size={18} /> Loading specialists…
            </div>
          ) : !allowed.length ? (
            <p role="status">No specialists available for your dashboards.</p>
          ) : (
            <div
              className="specialist-grid"
              role="group"
              aria-label="Choose a specialist"
              onKeyDown={navigateCards}
            >
              {allowed.map((item) => (
                <button
                  key={item.dashboard_id}
                  type="button"
                  aria-current={item.dashboard_id === dashboard ? 'true' : undefined}
                  onClick={(event) => {
                    origin.current = event.currentTarget;
                    setSelected(item.dashboard_id);
                    setShowProfile(true);
                  }}
                >
                  <Portrait board={item.dashboard_id} />
                  <span className="specialist-label">
                    <strong>{item.name.replace(/ specialist$/i, '')}</strong>
                    <small>
                      {reportCount(item)}
                      {item.dashboard_id === dashboard && ' · Current'}
                    </small>
                  </span>
                  <ChevronRight size={16} aria-hidden="true" />
                </button>
              ))}
            </div>
          )}
          {!!allowed.length && (
            <small className="specialist-status">
              <Bot size={16} aria-hidden="true" />
              {last && latest
                ? 'Last response from ' + dashboards[last.dashboard_id] + ' · ' + humanize(latest.status)
                : allowed.every((item) => item.status === allowed[0].status)
                  ? profileStatus(allowed[0])
                  : 'Select a specialist for its status'}
            </small>
          )}
          {access && <CheckServices key={date + access} access={access} date={date} />}
        </div>
        <div className="specialist-profile" ref={profile} inert={!detail}>
          {agent && (
            <Profile
              agent={agent}
              current={dashboard === agent.dashboard_id}
              open={() => {
                close();
                if (dashboard !== agent.dashboard_id) openDashboard(agent.dashboard_id);
              }}
            />
          )}
        </div>
      </div>
    </Dialog>
  );
}
