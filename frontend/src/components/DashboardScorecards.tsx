import { useMemo } from 'react';
import {
  AlertTriangle,
  Banknote,
  BarChart3,
  Building2,
  CheckCircle2,
  Coins,
  CreditCard,
  Gauge,
  Landmark,
  Layers,
  Percent,
  RefreshCw,
  ShieldAlert,
  TrendingUp,
  UserCheck,
  Users,
  Wallet,
} from 'lucide-react';
import { formatCompact, humanize, type Dataset } from '../services/bankingWorkbenchApi';
import type { DashboardId } from '../types/dashboard';

type Row = Record<string, string | number | boolean | null>;

export type ScorecardFilters = {
  segment: string;
  rmBucket: 'all' | 'individual' | 'retail';
  rmName: string;
  branch: string;
  currency: string;
};

export const DEFAULT_SCORECARD_FILTERS: ScorecardFilters = {
  segment: 'ALL',
  rmBucket: 'all',
  rmName: '',
  branch: 'ALL',
  currency: '',
};

function numVal(v: unknown): number | null {
  if (typeof v === 'number' && Number.isFinite(v)) return v;
  if (typeof v === 'string' && v.trim() !== '') {
    const n = Number(v);
    if (Number.isFinite(n)) return n;
  }
  return null;
}

function strVal(v: unknown): string {
  return v === null || v === undefined ? '' : String(v).trim();
}

function rowsOf(datasets: Record<string, Dataset>, id: string): Row[] {
  return datasets[id]?.rows ?? [];
}

function sumCol(rows: Row[], col: string): number {
  let total = 0;
  for (const r of rows) total += numVal(r[col]) ?? 0;
  return total;
}

function branchLabel(row: Row): string {
  const name = strVal(row.branch_name);
  const code = strVal(row.branch_code);
  return name || (code ? `Branch ${code}` : 'Unmapped');
}

function shortLabel(text: string, max = 18): string {
  return text.length > max ? text.slice(0, max - 1).trimEnd() + '…' : text;
}

function pct(num: number, den: number): number | null {
  if (!Number.isFinite(num) || !Number.isFinite(den) || den === 0) return null;
  return (num / den) * 100;
}

function fmtPct(value: number | null, digits = 1): string {
  return value === null || !Number.isFinite(value) ? '—' : `${value.toFixed(digits)}%`;
}

function fmtInt(value: number | null | undefined): string {
  return value === null || value === undefined || !Number.isFinite(value)
    ? '—'
    : new Intl.NumberFormat('en-GB', { maximumFractionDigits: 0 }).format(value);
}

function initialsOf(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return 'RM';
  return parts.length === 1
    ? parts[0].slice(0, 2).toUpperCase()
    : (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

function RingGauge({
  value,
  max = 100,
  label,
  tone = 'emerald',
  display,
}: {
  value: number | null;
  max?: number;
  label: string;
  tone?: 'emerald' | 'amber' | 'rose';
  display?: string;
}) {
  const r = 28;
  const circ = 2 * Math.PI * r;
  const ratio = value === null ? 0 : Math.max(0, Math.min(1, Math.abs(value) / max));
  const stroke = tone === 'rose' ? '#fb7185' : tone === 'amber' ? '#fbbf24' : '#34d399';
  return (
    <div className="sc-ring-wrap">
      <svg viewBox="0 0 76 76" width="72" height="72" aria-hidden="true">
        <circle cx="38" cy="38" r={r} fill="none" stroke="rgba(255,255,255,0.22)" strokeWidth="7" />
        <circle
          cx="38"
          cy="38"
          r={r}
          fill="none"
          stroke={stroke}
          strokeWidth="7"
          strokeLinecap="round"
          strokeDasharray={`${circ * ratio} ${circ}`}
          transform="rotate(-90 38 38)"
        />
        <text
          x="38"
          y="42"
          textAnchor="middle"
          fill="#ffffff"
          fontSize="13"
          fontWeight="700"
          className="mono"
        >
          {display ?? (value === null ? '—' : `${Math.round(value)}%`)}
        </text>
      </svg>
      <span className="sc-ring-label">{label}</span>
    </div>
  );
}

function EmptyOverlay({ demo, loading, error }: { demo: boolean; loading: boolean; error: string }) {
  if (loading) {
    return (
      <div className="sc-state">
        <span className="typing-dots" aria-hidden="true"><i /><i /><i /></span>
        <span>Loading live Oracle executive snapshot…</span>
      </div>
    );
  }
  if (demo) {
    return (
      <div className="sc-state">
        <Landmark size={16} aria-hidden="true" />
        <span>Live Oracle session required to populate executive scorecards. Sign in with SSO or ask the Assistant for demo widgets.</span>
      </div>
    );
  }
  if (error) {
    return (
      <div className="sc-state sc-state-error">
        <AlertTriangle size={16} aria-hidden="true" />
        <span>{error}</span>
      </div>
    );
  }
  return null;
}

const CONTEXT_META: Record<string, { eyebrow: string; title: string; subtitle: string }> = {
  'head-of-business': {
    eyebrow: 'HEAD OF BUSINESS',
    title: 'Segment Filter',
    subtitle: 'Choose a segment and reporting date',
  },
  marketing: {
    eyebrow: 'MARKETING',
    title: 'Snapshot Controls',
    subtitle: 'Retail deposits, growth & dormancy',
  },
  rm: {
    eyebrow: 'RM PORTFOLIO',
    title: 'RM Search',
    subtitle: 'Select a relationship manager and date',
  },
  'agency-banking': {
    eyebrow: 'BRANCH INFLOWS',
    title: 'Network Filter',
    subtitle: 'Branches only · no agent mapping',
  },
  credit: {
    eyebrow: 'CREDIT RISK',
    title: 'Portfolio Filter',
    subtitle: 'Isolate loan book by currency',
  },
  cfo: {
    eyebrow: 'CFO OFFICE',
    title: 'Statement Controls',
    subtitle: 'GL summary & branch profitability',
  },
  ceo: {
    eyebrow: 'EXECUTIVE VIEW',
    title: 'Bank Snapshot',
    subtitle: 'Positioning, efficiency & NPL risk',
  },
};

/* ==========================================================================
   LEFT CARD (board-account slot): matches Customer 360's 2-card architecture
   ========================================================================== */
export function DashboardContextCard({
  dashboardId,
  datasets,
  asOfDate,
  date,
  loading,
  demo,
  filters,
  onFiltersChange,
  onDateChange,
  onApply,
  onRefresh,
}: {
  dashboardId: DashboardId;
  datasets: Record<string, Dataset>;
  asOfDate: string;
  date: string;
  loading: boolean;
  demo: boolean;
  filters: ScorecardFilters;
  onFiltersChange: (patch: Partial<ScorecardFilters>) => void;
  onDateChange: (val: string) => void;
  onApply: () => void;
  onRefresh: () => void;
}) {
  const meta = CONTEXT_META[dashboardId] ?? {
    eyebrow: 'DASHBOARD',
    title: 'Filters',
    subtitle: 'Select reporting date',
  };

  const segments = useMemo(
    () => [...new Set(rowsOf(datasets, 'hob-revenue-kpis').map(r => strVal(r.business_segment) || 'Unclassified'))],
    [datasets],
  );
  const rmRows = rowsOf(datasets, 'rm-all-performance');
  const filteredRms = useMemo(
    () => rmRows.filter(r => {
      const n = strVal(r.rm_name).toLowerCase();
      if (filters.rmBucket === 'retail') return n === 'retail';
      if (filters.rmBucket === 'individual') return n !== 'retail';
      return true;
    }),
    [rmRows, filters.rmBucket],
  );
  const inflowRows = rowsOf(datasets, 'agb-top-inflow');
  const creditCurrencies = useMemo(() => {
    const set = new Set<string>();
    for (const id of ['crd-npl-branch', 'crd-arrears-branch', 'crd-loans-branch']) {
      for (const r of rowsOf(datasets, id)) {
        const c = strVal(r.currency);
        if (c) set.add(c);
      }
    }
    return [...set].sort((a, b) => (a === 'MWK' ? -1 : b === 'MWK' ? 1 : a.localeCompare(b)));
  }, [datasets]);

  const activeRmVal = filteredRms.some(r => strVal(r.rm_name) === filters.rmName)
    ? filters.rmName
    : (filteredRms[0] ? strVal(filteredRms[0].rm_name) : '');
  const activeCcy = creditCurrencies.includes(filters.currency)
    ? filters.currency
    : (creditCurrencies[0] ?? 'MWK');

  const loadedFeeds = Object.values(datasets).filter(d => d.source === 'oracle-thin' || d.source === 'postgres-snapshot').length;
  const totalRows = Object.values(datasets).reduce((acc, d) => acc + (d.rows?.length ?? 0), 0);

  return (
    <section className="sc-ctx-card" aria-label={meta.title}>
      <div className="sc-ctx-head">
        <span className="sc-eyebrow">{meta.eyebrow}</span>
        <h2>{meta.title}</h2>
        <p>{meta.subtitle}</p>
      </div>

      <div className="sc-ctx-body">
        {dashboardId === 'head-of-business' && (
          <div className="field">
            <label htmlFor="ctx-segment">Business Segment</label>
            <select
              id="ctx-segment"
              value={filters.segment}
              onChange={e => onFiltersChange({ segment: e.target.value })}
            >
              <option value="ALL">All segments ({segments.length})</option>
              {segments.map(s => <option key={s} value={s}>{s}</option>)}
            </select>
          </div>
        )}

        {dashboardId === 'rm' && (
          <>
            <div className="field">
              <label htmlFor="ctx-rm-bucket">Portfolio Scope</label>
              <select
                id="ctx-rm-bucket"
                value={filters.rmBucket}
                onChange={e =>
                  onFiltersChange({
                    rmBucket: e.target.value as 'all' | 'individual' | 'retail',
                    rmName: '',
                  })
                }
              >
                <option value="all">All portfolios ({rmRows.length})</option>
                <option value="individual">Individual RMs</option>
                <option value="retail">Pooled Retail bucket</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="ctx-rm-select">Relationship Manager</label>
              <select
                id="ctx-rm-select"
                value={activeRmVal}
                onChange={e => onFiltersChange({ rmName: e.target.value })}
              >
                {filteredRms.map(r => {
                  const name = strVal(r.rm_name) || 'Unnamed RM';
                  return (
                    <option key={name} value={name}>
                      {name} · {fmtInt(numVal(r.customers))}
                    </option>
                  );
                })}
              </select>
            </div>
          </>
        )}

        {dashboardId === 'agency-banking' && (
          <div className="field">
            <label htmlFor="ctx-branch">Branch Focus</label>
            <select
              id="ctx-branch"
              value={filters.branch}
              onChange={e => onFiltersChange({ branch: e.target.value })}
            >
              <option value="ALL">All top {inflowRows.length} branches</option>
              {inflowRows.map(r => {
                const code = strVal(r.branch_code);
                return (
                  <option key={code} value={code}>
                    {branchLabel(r)}
                  </option>
                );
              })}
            </select>
          </div>
        )}

        {dashboardId === 'credit' && (
          <div className="field">
            <label htmlFor="ctx-ccy">Loan Currency</label>
            <select
              id="ctx-ccy"
              value={activeCcy}
              onChange={e => onFiltersChange({ currency: e.target.value })}
            >
              {(creditCurrencies.length ? creditCurrencies : ['MWK']).map(code => (
                <option key={code} value={code}>{code}</option>
              ))}
            </select>
          </div>
        )}

        {(dashboardId === 'marketing' || dashboardId === 'cfo' || dashboardId === 'ceo') && (
          <div className="sc-ctx-metrics">
            <div>
              <span>SOURCE</span>
              <strong className="mono">{demo ? 'Demo' : loading ? 'Loading…' : loadedFeeds ? 'Oracle' : '—'}</strong>
            </div>
            <div>
              <span>FEED ROWS</span>
              <strong className="mono">{demo ? '—' : fmtInt(totalRows)}</strong>
            </div>
          </div>
        )}

        <div className="field">
          <label htmlFor="ctx-date">Reporting Date</label>
          <input
            id="ctx-date"
            type="date"
            value={date}
            readOnly={demo}
            onChange={e => onDateChange(e.target.value)}
          />
        </div>

        <div className="sc-ctx-actions">
          <button type="button" className="primary sc-btn" disabled={demo || loading || !date} onClick={onApply}>
            Apply
          </button>
          <button
            type="button"
            className="sc-btn"
            disabled={demo || loading}
            onClick={() => {
              onDateChange(asOfDate);
              onRefresh();
            }}
            title="Refresh live Oracle snapshot"
          >
            <RefreshCw size={13} className={loading ? 'sc-spin' : undefined} aria-hidden="true" />
            Refresh
          </button>
        </div>

        <div className="sc-ctx-foot">
          <span className={'status-dot ' + (!demo && loadedFeeds ? 'live' : '')} />
          <span className="mono">{demo ? 'Demo mode' : `As of ${asOfDate}`}</span>
        </div>
      </div>
    </section>
  );
}

/* ==========================================================================
   RIGHT CARD (board-profile-card slot): Pure Executive Scorecard
   ========================================================================== */
type ScorecardInnerProps = {
  datasets: Record<string, Dataset>;
  asOfDate: string;
  loading: boolean;
  error: string;
  demo: boolean;
  filters: ScorecardFilters;
  onFiltersChange: (patch: Partial<ScorecardFilters>) => void;
};

/* 1. Head of Business — Segment Scorecard (Image 1) */
function HobScorecard({ datasets, asOfDate, loading, error, demo, filters }: ScorecardInnerProps) {
  const revRows = rowsOf(datasets, 'hob-revenue-kpis');
  const depRows = rowsOf(datasets, 'hob-deposit-trend');
  const loanRows = rowsOf(datasets, 'hob-active-loans');

  const segments = useMemo(
    () => [...new Set(revRows.map(r => strVal(r.business_segment) || 'Unclassified'))],
    [revRows],
  );
  const segment = filters.segment !== 'ALL' && segments.includes(filters.segment) ? filters.segment : 'ALL';
  const activeRows = segment === 'ALL'
    ? revRows
    : revRows.filter(r => (strVal(r.business_segment) || 'Unclassified') === segment);

  const creditInt = sumCol(activeRows, 'credit_interest');
  const debitInt = sumCol(activeRows, 'debit_interest');
  const netInt = sumCol(activeRows, 'net_interest');
  const marginPct = pct(netInt, creditInt);
  const debitRatio = pct(debitInt, creditInt);
  const latestHni = depRows.length ? numVal(depRows[depRows.length - 1].hni_balance_lcy) : null;

  const loansByCurrency = useMemo(() => {
    const map = new Map<string, number>();
    for (const r of loanRows) {
      const ccy = strVal(r.currency) || 'MWK';
      map.set(ccy, (map.get(ccy) ?? 0) + (numVal(r.amount_paid) ?? 0));
    }
    return [...map.entries()].sort((a, b) => b[1] - a[1]);
  }, [loanRows]);

  const rankedSegments = useMemo(
    () => [...revRows]
      .sort((a, b) => Math.abs(numVal(b.net_interest) ?? 0) - Math.abs(numVal(a.net_interest) ?? 0))
      .slice(0, 5),
    [revRows],
  );
  const maxSegVal = Math.max(1, ...rankedSegments.map(r => Math.abs(numVal(r.net_interest) ?? 0)));
  const wfMax = Math.max(1, Math.abs(creditInt), Math.abs(debitInt), Math.abs(netInt));

  return (
    <section className="sc-card sc-hob" aria-label="Head of Business segment scorecard">
      <div className="sc-hero sc-hero-hob">
        <div className="sc-hero-left">
          <span className="sc-eyebrow">SEGMENT SCORECARD</span>
          <h2>{segment === 'ALL' ? 'All Segments' : segment}</h2>
          <div className="sc-pill-row">
            <span className="sc-pill">As of {asOfDate}</span>
            <span className="sc-pill">{segments.length} segments</span>
            <span className="sc-pill">{loansByCurrency.length} loan ccys</span>
          </div>
        </div>

        <div className="sc-hero-kpis">
          <div>
            <span>NET INTEREST</span>
            <strong className="mono">{revRows.length ? formatCompact(netInt) : '—'}</strong>
            <small>Credit − debit</small>
          </div>
          <div>
            <span>CREDIT INT.</span>
            <strong className="mono">{revRows.length ? formatCompact(creditInt) : '—'}</strong>
            <small>Booked + accrued</small>
          </div>
          <div>
            <span>DEBIT INT.</span>
            <strong className="mono">{revRows.length ? formatCompact(debitInt) : '—'}</strong>
            <small>Expense side</small>
          </div>
          <div>
            <span>HNI DEPOSITS</span>
            <strong className="mono">{latestHni !== null ? formatCompact(latestHni) : '—'}</strong>
            <small>CASA snapshot</small>
          </div>
        </div>

        <RingGauge
          value={marginPct}
          max={100}
          label="NET MARGIN"
          tone={marginPct !== null && marginPct < 20 ? 'amber' : 'emerald'}
          display={marginPct === null ? '—' : `${Math.round(marginPct)}%`}
        />
      </div>

      <EmptyOverlay demo={demo} loading={loading} error={error} />

      <div className="sc-grid-3">
        <div className="sc-pane">
          <div className="sc-pane-head"><i className="sc-dot navy" /><h3>SEGMENT FRANCHISE</h3></div>
          <div className="sc-big-metric">
            <strong className="mono">{revRows.length ? segments.length : '—'}</strong>
            <span>active segments in feed</span>
          </div>
          <div className="sc-bar-list">
            {rankedSegments.length ? rankedSegments.map((row, idx) => {
              const name = strVal(row.business_segment) || 'Unclassified';
              const val = numVal(row.net_interest) ?? 0;
              return (
                <div className="sc-bar-row" key={name + idx}>
                  <div className="sc-bar-caption">
                    <strong>{name}</strong>
                    <span className="mono">{formatCompact(val)} · {netInt ? fmtPct((val / netInt) * 100, 1) : '—'}</span>
                  </div>
                  <div className="sc-bar-track-lg">
                    <div
                      className={'sc-bar-fill ' + (idx === 0 ? 'navy' : idx === 1 ? 'indigo' : 'coral')}
                      style={{ width: `${Math.max(4, (Math.abs(val) / maxSegVal) * 100)}%` }}
                    />
                  </div>
                </div>
              );
            }) : <p className="sc-muted">No segment rows returned for {asOfDate}.</p>}
          </div>
        </div>

        <div className="sc-pane">
          <div className="sc-pane-head"><i className="sc-dot coral" /><h3>BALANCE SHEET &amp; PAYMENTS</h3></div>
          <div className="sc-progress-group">
            <div className="sc-progress-item">
              <div className="sc-progress-label">
                <span>HNI CASA DEPOSITS</span>
                <strong className="mono">{latestHni !== null ? formatCompact(latestHni) : '—'}</strong>
              </div>
              <div className="sc-progress-track">
                <div className="sc-progress-fill navy" style={{ width: latestHni ? '76%' : '0%' }} />
              </div>
            </div>
            {loansByCurrency.slice(0, 2).map(([ccy, amt], idx) => (
              <div className="sc-progress-item" key={ccy}>
                <div className="sc-progress-label">
                  <span>ACTIVE LOAN PMTS ({ccy})</span>
                  <strong className="mono">{formatCompact(amt)}</strong>
                </div>
                <div className="sc-progress-track">
                  <div className={'sc-progress-fill ' + (idx === 0 ? 'coral' : 'teal')} style={{ width: '64%' }} />
                </div>
              </div>
            ))}
            <div className="sc-progress-item">
              <div className="sc-progress-label">
                <span>DEBIT / CREDIT RATIO</span>
                <strong className={'mono ' + (debitRatio !== null && debitRatio > 100 ? 'sc-bad' : 'sc-good')}>
                  {debitRatio !== null ? `${debitRatio.toFixed(1)}%` : '—'}
                </strong>
              </div>
              <div className="sc-threshold-track">
                <div className="sc-threshold-zones" />
                <span
                  className="sc-threshold-marker"
                  style={{ left: `${Math.max(4, Math.min(96, (debitRatio ?? 0) * 0.72))}%` }}
                />
              </div>
              <div className="sc-progress-hint">
                <span>0%</span>
                <span>Target &lt; 100%</span>
              </div>
            </div>
          </div>
        </div>

        <div className="sc-pane">
          <div className="sc-pane-head"><i className="sc-dot amber" /><h3>EARNINGS WATERFALL</h3></div>
          <div className="sc-waterfall">
            {[
              { label: 'Credit int.', val: creditInt, tone: 'emerald', signed: true },
              { label: 'Debit int.', val: -Math.abs(debitInt), tone: 'rose', signed: true },
              { label: 'Net int.', val: netInt, tone: 'navy', signed: false },
            ].map(step => {
              const h = Math.max(12, (Math.abs(step.val) / wfMax) * 108);
              return (
                <div className="sc-wf-col" key={step.label}>
                  <span className="sc-wf-val mono">
                    {revRows.length ? formatCompact(step.val, step.signed) : '—'}
                  </span>
                  <div className="sc-wf-slot">
                    <div className={'sc-wf-bar ' + step.tone} style={{ height: revRows.length ? h : 10 }} />
                  </div>
                  <span className="sc-wf-lbl">{step.label}</span>
                </div>
              );
            })}
          </div>
          <div className="sc-chip-row">
            <span className="sc-chip green">Margin {fmtPct(marginPct, 0)}</span>
            <span className="sc-chip amber">Expense {fmtPct(debitRatio, 0)}</span>
          </div>
        </div>
      </div>
    </section>
  );
}

/* 2. Marketing — Marketing Overview (Image 2) */
function MarketingScorecard({ datasets, asOfDate, loading, error, demo }: ScorecardInnerProps) {
  const growthRows = rowsOf(datasets, 'mkt-customer-growth');
  const mixRows = rowsOf(datasets, 'mkt-deposit-mix');
  const statusRows = rowsOf(datasets, 'mkt-retail-status');
  const depTrend = rowsOf(datasets, 'mkt-deposit-growth');
  const dormantRows = rowsOf(datasets, 'mkt-dormant-by-branch');

  const totalDeposits = sumCol(mixRows, 'balance_lcy');
  const newCustomers = sumCol(growthRows, 'new_customers');
  const totalAccounts = sumCol(statusRows, 'account_count');
  const activeAcc = sumCol(
    statusRows.filter(r => strVal(r.account_status).toLowerCase() === 'active'),
    'account_count',
  );
  const dormantAcc = sumCol(
    statusRows.filter(r => strVal(r.account_status).toLowerCase() === 'dormant'),
    'account_count',
  );
  const dormantShare = pct(dormantAcc, totalAccounts);
  const latestDep = depTrend.length ? depTrend[depTrend.length - 1] : null;
  const latestDepBal = latestDep ? numVal(latestDep.balance_lcy) : null;
  const latestDepChg = latestDep ? numVal(latestDep.change_lcy) : null;
  const topStatus = [...statusRows].sort((a, b) => (numVal(b.account_count) ?? 0) - (numVal(a.account_count) ?? 0))[0];
  const topProd = [...mixRows].sort((a, b) => (numVal(b.balance_lcy) ?? 0) - (numVal(a.balance_lcy) ?? 0))[0];
  const peakMonth = [...growthRows].sort((a, b) => (numVal(b.new_customers) ?? 0) - (numVal(a.new_customers) ?? 0))[0];
  const topDormant = [...dormantRows].sort((a, b) => (numVal(b.account_count) ?? 0) - (numVal(a.account_count) ?? 0))[0];

  const kpis = [
    { label: 'TOTAL DEPOSITS', value: mixRows.length ? formatCompact(totalDeposits) : '—', sub: `${mixRows.length} products`, icon: Wallet, accent: 'navy' },
    { label: 'NEW CUSTOMERS', value: growthRows.length ? formatCompact(newCustomers) : '—', sub: `${fmtInt(newCustomers)} YTD`, icon: Users, accent: 'coral' },
    { label: 'RETAIL ACCOUNTS', value: statusRows.length ? formatCompact(totalAccounts) : '—', sub: topStatus ? `${fmtInt(numVal(topStatus.account_count))} ${strVal(topStatus.account_status).toLowerCase()}` : `${fmtInt(activeAcc)} active`, icon: CreditCard, accent: 'indigo' },
    { label: 'DORMANT RATIO', value: fmtPct(dormantShare, 2), sub: `${fmtInt(dormantAcc)} dormant`, icon: AlertTriangle, accent: 'rose' },
    { label: 'LATEST DEP.', value: latestDepBal !== null ? formatCompact(latestDepBal) : '—', sub: latestDepChg !== null ? `Δ ${formatCompact(latestDepChg, true)}` : 'No delta', icon: Banknote, accent: 'emerald' },
    { label: 'LEAD SHARE', value: topProd ? fmtPct(numVal(topProd.share_pct), 1) : '—', sub: topProd ? strVal(topProd.product) : 'No mix feed', icon: Percent, accent: 'amber' },
  ];

  const insights = [
    topProd
      ? `${strVal(topProd.product)} leads retail deposits at ${formatCompact(numVal(topProd.balance_lcy))} (${fmtPct(numVal(topProd.share_pct), 0)} of book).`
      : 'No retail deposit mix rows returned for this date.',
    peakMonth
      ? `Peak acquisition month was ${strVal(peakMonth.month_start).slice(0, 7)} with ${fmtInt(numVal(peakMonth.new_customers))} new customers.`
      : 'No monthly customer acquisition series returned.',
    statusRows.length
      ? `Retail accounts stand at ${fmtInt(activeAcc)} active and ${fmtInt(dormantAcc)} dormant (${fmtPct(dormantShare, 1)} dormancy).`
      : 'No retail account status rows returned.',
    topDormant
      ? `Top dormant branch: ${branchLabel(topDormant)} (${fmtInt(numVal(topDormant.account_count))} accounts).`
      : 'No branch-level dormant rows returned for this snapshot.',
  ];

  return (
    <section className="sc-card sc-marketing" aria-label="Marketing overview">
      <div className="sc-banner-grad">
        <div className="sc-banner-head">
          <span className="sc-banner-icon"><BarChart3 size={17} aria-hidden="true" /></span>
          <div>
            <h2>Marketing Overview</h2>
            <p>Headline retail position for the selected date</p>
          </div>
        </div>
        <span className="sc-banner-badge mono">As of {asOfDate}</span>
      </div>

      <EmptyOverlay demo={demo} loading={loading} error={error} />

      <div className="sc-kpi-6">
        {kpis.map(k => {
          const Icon = k.icon;
          return (
            <div className={'sc-tile-card ' + k.accent} key={k.label}>
              <div className="sc-tile-top">
                <span>{k.label}</span>
                <span className="sc-tile-icon"><Icon size={13} aria-hidden="true" /></span>
              </div>
              <strong className="mono">{k.value}</strong>
              <small>{k.sub}</small>
            </div>
          );
        })}
      </div>

      <div className="sc-insights-4">
        {insights.map((text, idx) => (
          <div className="sc-insight-chip" key={idx}>
            <span className="sc-insight-num mono">{idx + 1}</span>
            <p>{text}</p>
          </div>
        ))}
      </div>
    </section>
  );
}

/* 3. RM — Relationship Manager Profile (Image 3 right card) */
function RmScorecard({ datasets, asOfDate, loading, error, demo, filters }: ScorecardInnerProps) {
  const rmRows = rowsOf(datasets, 'rm-all-performance');
  const filteredRms = useMemo(
    () => rmRows.filter(r => {
      const n = strVal(r.rm_name).toLowerCase();
      if (filters.rmBucket === 'retail') return n === 'retail';
      if (filters.rmBucket === 'individual') return n !== 'retail';
      return true;
    }),
    [rmRows, filters.rmBucket],
  );
  const activeRm = filteredRms.find(r => strVal(r.rm_name) === filters.rmName) ?? filteredRms[0] ?? null;

  const rmName = activeRm ? strVal(activeRm.rm_name) || 'Unnamed RM' : 'Select RM';
  const customers = activeRm ? numVal(activeRm.customers) : null;
  const depositBal = activeRm ? numVal(activeRm.deposit_balance_lcy) : null;
  const loanAcc = activeRm ? numVal(activeRm.loan_accounts) : null;
  const mwkLoans = activeRm ? numVal(activeRm.mwk_loan_outstanding) : null;
  const nplLoans = activeRm ? numVal(activeRm.npl_loans) : null;
  const isPooled = rmName.toLowerCase() === 'retail';

  return (
    <section className="sc-card sc-rm-profile" aria-label="Relationship manager profile">
      <div className="sc-rm-hero">
        <span className="sc-eyebrow">RELATIONSHIP MANAGER PROFILE</span>
        <div className="sc-rm-identity">
          <div className="sc-rm-avatar" aria-hidden="true">{initialsOf(rmName)}</div>
          <div>
            <h2>{rmName}</h2>
            <p>{isPooled ? 'Pooled Retail Book (non-individual bucket)' : 'Assigned Relationship Manager'}</p>
          </div>
        </div>
        <div className="sc-pill-row">
          <span className="sc-pill">{isPooled ? 'Pooled bucket' : 'Individual RM'}</span>
          <span className="sc-pill">As of {asOfDate}</span>
          <span className="sc-pill">{nplLoans ? `${fmtInt(nplLoans)} NPL (>90d)` : '0 NPL loans'}</span>
        </div>
        <p className="sc-rm-summary">
          Book <strong className="mono">{fmtInt(customers)}</strong> customers · Deposits{' '}
          <strong className="mono">{depositBal !== null ? formatCompact(depositBal) : '—'}</strong> LCY
        </p>
      </div>

      <div className="sc-rm-book">
        <EmptyOverlay demo={demo} loading={loading} error={error} />
        <span className="sc-eyebrow dark">BOOK OF BUSINESS</span>
        <div className="sc-rm-stat-stack">
          <div className="sc-rm-stat">
            <span className="sc-tile-icon navy"><Users size={15} aria-hidden="true" /></span>
            <div><span>CUSTOMERS</span><strong className="mono">{fmtInt(customers)}</strong></div>
          </div>
          <div className="sc-rm-stat">
            <span className="sc-tile-icon coral"><Wallet size={15} aria-hidden="true" /></span>
            <div><span>DEPOSIT BALANCE (LCY)</span><strong className="mono">{depositBal !== null ? formatCompact(depositBal) : '—'}</strong></div>
          </div>
          <div className="sc-rm-stat">
            <span className="sc-tile-icon amber"><Landmark size={15} aria-hidden="true" /></span>
            <div><span>LOAN ACCOUNTS</span><strong className="mono">{fmtInt(loanAcc)}</strong></div>
          </div>
          <div className="sc-rm-stat">
            <span className="sc-tile-icon rose"><ShieldAlert size={15} aria-hidden="true" /></span>
            <div><span>MWK LOAN OUTSTANDING</span><strong className="mono">{mwkLoans !== null ? formatCompact(mwkLoans) : '—'}</strong></div>
          </div>
        </div>
      </div>
    </section>
  );
}

/* 4. Agency Banking — Branch Inflow Network Map (Image 4) */
function AgencyScorecard({ datasets, loading, error, demo, filters, onFiltersChange }: ScorecardInnerProps) {
  const inflowRows = rowsOf(datasets, 'agb-top-inflow');
  const depRows = rowsOf(datasets, 'agb-branch-deposits');
  const ccyRows = rowsOf(datasets, 'agb-inflow-by-account-currency');
  const selectedBranch = filters.branch;

  const totalInflow = sumCol(inflowRows, 'credit_inflow_lcy');
  const totalTxns = sumCol(inflowRows, 'transactions');
  const totalDep = sumCol(depRows, 'deposit_balance_lcy');
  const topBranch = inflowRows[0];

  const ccyTotals = useMemo(() => {
    const map = new Map<string, number>();
    for (const r of ccyRows) {
      if (selectedBranch !== 'ALL' && strVal(r.branch_code) !== selectedBranch) continue;
      const ccy = strVal(r.currency) || 'MWK';
      map.set(ccy, (map.get(ccy) ?? 0) + (numVal(r.credit_inflow_lcy) ?? 0));
    }
    return [...map.entries()].sort((a, b) => b[1] - a[1]);
  }, [ccyRows, selectedBranch]);
  const ccyGrand = Math.max(1, ccyTotals.reduce((acc, [, v]) => acc + v, 0));
  const ccyColors = ['#0f766e', '#ea580c', '#eab308', '#4f46e5', '#64748b'];

  const visibleBranches = selectedBranch === 'ALL'
    ? inflowRows
    : inflowRows.filter(r => strVal(r.branch_code) === selectedBranch);
  const maxBranchInflow = Math.max(1, ...inflowRows.map(r => numVal(r.credit_inflow_lcy) ?? 0));

  const nodes = inflowRows.slice(0, 10).map((row, idx, arr) => {
    const angle = (idx / Math.max(1, arr.length)) * Math.PI * 2 - Math.PI / 2;
    const cx = 240 + Math.cos(angle) * 182;
    const cy = 148 + Math.sin(angle) * 106;
    const share = (numVal(row.credit_inflow_lcy) ?? 0) / maxBranchInflow;
    const radius = 14 + share * 11;
    const tone = share >= 0.45 ? '#10b981' : share >= 0.2 ? '#f59e0b' : '#dc2626';
    return {
      code: strVal(row.branch_code),
      label: shortLabel(branchLabel(row), 13),
      fullLabel: branchLabel(row),
      inflow: numVal(row.credit_inflow_lcy) ?? 0,
      txns: numVal(row.transactions) ?? 0,
      cx,
      cy,
      radius,
      tone,
    };
  });

  return (
    <section className="sc-card sc-agency" aria-label="Branch inflow network scorecard">
      <div className="sc-agency-head">
        <div>
          <div className="sc-agency-title-row">
            <span className="sc-live-pill"><i />LIVE</span>
            <span className="sc-eyebrow dark">BRANCH INFLOW MAP</span>
          </div>
          <h2>Branch inflow network</h2>
          <p className="sc-muted">Branches only · no individual agent mapping in Oracle</p>
        </div>
        <div className="sc-filter-pills">
          <button
            type="button"
            className={'sc-filter-pill ' + (selectedBranch === 'ALL' ? 'active' : '')}
            onClick={() => onFiltersChange({ branch: 'ALL' })}
          >
            All
          </button>
          {inflowRows.slice(0, 3).map(row => {
            const code = strVal(row.branch_code);
            return (
              <button
                type="button"
                key={code}
                className={'sc-filter-pill ' + (selectedBranch === code ? 'active' : '')}
                onClick={() => onFiltersChange({ branch: code })}
              >
                {shortLabel(branchLabel(row), 11)}
              </button>
            );
          })}
        </div>
      </div>

      <EmptyOverlay demo={demo} loading={loading} error={error} />

      <div className="sc-agency-body">
        <div className="sc-network-pane">
          <svg viewBox="0 0 480 296" className="sc-network-svg" role="img" aria-label="Radial hub-and-spoke branch inflow map">
            {nodes.map(n => {
              const active = selectedBranch === 'ALL' || selectedBranch === n.code;
              return (
                <path
                  key={'edge-' + n.code}
                  d={`M 240 148 Q ${(240 + n.cx) / 2} 148, ${n.cx} ${n.cy}`}
                  fill="none"
                  stroke={active ? n.tone : 'rgba(148,163,184,0.35)'}
                  strokeOpacity={active ? 0.55 : 0.25}
                  strokeWidth={active ? 2 : 1.2}
                />
              );
            })}
            <g>
              <circle cx="240" cy="148" r="42" fill="rgba(15,23,42,0.14)" />
              <circle cx="240" cy="148" r="33" fill="#0f172a" stroke="#f97316" strokeWidth="3" />
              <text x="240" y="145" textAnchor="middle" fill="#fff" fontSize="15" fontWeight="700" className="mono">
                {inflowRows.length}
              </text>
              <text x="240" y="159" textAnchor="middle" fill="rgba(255,255,255,0.78)" fontSize="8" fontWeight="600">
                BRANCHES
              </text>
            </g>
            {nodes.map(n => {
              const active = selectedBranch === 'ALL' || selectedBranch === n.code;
              return (
                <g
                  key={n.code}
                  className="sc-net-node"
                  opacity={active ? 1 : 0.32}
                  onClick={() => onFiltersChange({ branch: selectedBranch === n.code ? 'ALL' : n.code })}
                >
                  <title>{`${n.fullLabel}: ${formatCompact(n.inflow)} LCY (${fmtInt(n.txns)} txns)`}</title>
                  <circle cx={n.cx} cy={n.cy} r={n.radius + 5} fill="none" stroke={n.tone} strokeDasharray="2 4" strokeWidth="2.4" />
                  <circle cx={n.cx} cy={n.cy} r={n.radius} fill={n.tone} />
                  <text x={n.cx} y={n.cy + 4} textAnchor="middle" fill="#fff" fontSize="9" fontWeight="700" className="mono">
                    {formatCompact(n.inflow)}
                  </text>
                  <text x={n.cx} y={n.cy + n.radius + 13} textAnchor="middle" fill="currentColor" fontSize="9" fontWeight="600">
                    {n.label}
                  </text>
                </g>
              );
            })}
          </svg>
          <div className="sc-legend-row">
            <span><i style={{ background: '#10b981' }} />≥45% leader</span>
            <span><i style={{ background: '#f59e0b' }} />20–45%</span>
            <span><i style={{ background: '#dc2626' }} />&lt;20%</span>
          </div>
        </div>

        <div className="sc-agency-right">
          <div className="sc-agency-mini-4">
            <div className="sc-mini-kpi"><span>INFLOW</span><strong className="mono">{inflowRows.length ? formatCompact(totalInflow) : '—'}</strong></div>
            <div className="sc-mini-kpi coral"><span>TXNS</span><strong className="mono">{inflowRows.length ? formatCompact(totalTxns) : '—'}</strong></div>
            <div className="sc-mini-kpi amber"><span>DEPOSITS</span><strong className="mono">{depRows.length ? formatCompact(totalDep) : '—'}</strong></div>
            <div className="sc-mini-kpi indigo"><span>CCYS</span><strong className="mono">{ccyTotals.length || '—'}</strong></div>
          </div>
          <div className="sc-stacked-bar" aria-label="Inflow share by currency">
            {ccyTotals.slice(0, 5).map(([ccy, amt], idx) => (
              <div
                key={ccy}
                title={`${ccy}: ${formatCompact(amt)} LCY`}
                style={{ width: `${Math.max(3, (amt / ccyGrand) * 100)}%`, background: ccyColors[idx % ccyColors.length] }}
              />
            ))}
          </div>
          <div className="sc-ccy-legend">
            {ccyTotals.slice(0, 5).map(([ccy, amt], idx) => (
              <span key={ccy}><i style={{ background: ccyColors[idx % ccyColors.length] }} />{ccy} {formatCompact(amt)}</span>
            ))}
          </div>
          <div className="sc-branch-rows">
            {visibleBranches.slice(0, 6).map(row => {
              const inflow = numVal(row.credit_inflow_lcy) ?? 0;
              return (
                <div className="sc-branch-row" key={strVal(row.branch_code)}>
                  <div className="sc-branch-row-label">
                    <strong>{branchLabel(row)}</strong>
                    <small className="mono">{fmtInt(numVal(row.transactions))} txns</small>
                  </div>
                  <div className="sc-branch-bar-bg">
                    <div className="sc-branch-bar-fill" style={{ width: `${Math.max(6, (inflow / maxBranchInflow) * 100)}%` }} />
                  </div>
                  <strong className="sc-branch-val mono">{formatCompact(inflow)}</strong>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      <div className="sc-ribbon">
        <div><span>BRANCHES</span><strong className="mono">{inflowRows.length || '—'}</strong><small>Top inflow feed</small></div>
        <div><span>TOTAL INFLOW</span><strong className="mono">{inflowRows.length ? formatCompact(totalInflow) : '—'}</strong><small>LCY volume</small></div>
        <div><span>TRANSACTIONS</span><strong className="mono">{inflowRows.length ? formatCompact(totalTxns) : '—'}</strong><small>Top 10 sum</small></div>
        <div><span>DEPOSIT BOOK</span><strong className="mono">{depRows.length ? formatCompact(totalDep) : '—'}</strong><small>Top 10 rank</small></div>
        <div className="accent">
          <span>LEADER</span>
          <strong>{topBranch ? shortLabel(branchLabel(topBranch), 14) : '—'}</strong>
          <small>{topBranch ? formatCompact(numVal(topBranch.credit_inflow_lcy)) : '—'}</small>
        </div>
        <div><span>AVG / TXN</span><strong className="mono">{totalTxns ? formatCompact(totalInflow / totalTxns) : '—'}</strong><small>Weighted</small></div>
      </div>
    </section>
  );
}

/* 5. Credit — Credit Risk Scorecard (Image 5) */
function CreditScorecard({ datasets, asOfDate, loading, error, demo, filters, onFiltersChange }: ScorecardInnerProps) {
  const nplRows = rowsOf(datasets, 'crd-npl-branch');
  const arrRows = rowsOf(datasets, 'crd-arrears-branch');
  const finRows = rowsOf(datasets, 'crd-loans-branch');

  const currencies = useMemo(() => {
    const set = new Set<string>();
    for (const r of [...nplRows, ...arrRows, ...finRows]) {
      const c = strVal(r.currency);
      if (c) set.add(c);
    }
    return [...set].sort((a, b) => (a === 'MWK' ? -1 : b === 'MWK' ? 1 : a.localeCompare(b)));
  }, [nplRows, arrRows, finRows]);
  const activeCcy = currencies.includes(filters.currency) ? filters.currency : (currencies[0] ?? 'MWK');

  const nplCcy = nplRows.filter(r => strVal(r.currency) === activeCcy);
  const arrCcy = arrRows.filter(r => strVal(r.currency) === activeCcy);
  const finCcy = finRows.filter(r => strVal(r.currency) === activeCcy);

  const disbursed = sumCol(nplCcy, 'disbursed_amount');
  const nonPerforming = sumCol(nplCcy, 'nonperforming_amount');
  const loanAccounts = sumCol(nplCcy, 'loan_accounts');
  const nplPct = pct(nonPerforming, disbursed);

  const principalArr = sumCol(arrCcy, 'principal_arrears');
  const interestArr = sumCol(arrCcy, 'interest_arrears');
  const penaltyArr = sumCol(arrCcy, 'penalty_arrears');
  const otherArr = sumCol(arrCcy, 'other_arrears');
  const totalArr = sumCol(arrCcy, 'total_arrears');
  const arrDen = Math.max(1, principalArr + interestArr + penaltyArr + otherArr);

  const loansFinanced = sumCol(finCcy, 'loans_financed');
  const financedAmt = sumCol(finCcy, 'financed_amount');

  const topQuality = [...nplCcy].sort((a, b) => (numVal(b.npl_pct) ?? 0) - (numVal(a.npl_pct) ?? 0)).slice(0, 5);
  const topNonPerf = [...nplCcy].sort((a, b) => (numVal(b.nonperforming_amount) ?? 0) - (numVal(a.nonperforming_amount) ?? 0)).slice(0, 4);
  const maxNp = Math.max(1, ...topNonPerf.map(r => numVal(r.nonperforming_amount) ?? 0));

  const arrParts = [
    { label: 'Principal', value: principalArr, color: '#059669' },
    { label: 'Interest', value: interestArr, color: '#eab308' },
    { label: 'Penalty', value: penaltyArr, color: '#ea580c' },
    { label: 'Other', value: otherArr, color: '#991b1b' },
  ];

  return (
    <section className="sc-card sc-credit" aria-label="Credit risk scorecard">
      <div className="sc-hero sc-hero-credit">
        <div className="sc-hero-left">
          <span className="sc-eyebrow">CREDIT RISK SCORECARD</span>
          <h2>Loan Portfolio · {activeCcy}</h2>
          <div className="sc-pill-row">
            {currencies.slice(0, 4).map(code => (
              <button
                key={code}
                type="button"
                className={'sc-pill-btn ' + (code === activeCcy ? 'active' : '')}
                onClick={() => onFiltersChange({ currency: code })}
              >
                {code}
              </button>
            ))}
            <span className="sc-pill">{asOfDate}</span>
          </div>
        </div>

        <div className="sc-hero-kpis">
          <div><span>GROSS BOOK</span><strong className="mono">{nplCcy.length ? formatCompact(disbursed) : '—'}</strong><small>{fmtInt(loanAccounts)} loans</small></div>
          <div><span>NPL RATIO</span><strong className="mono">{fmtPct(nplPct, 2)}</strong><small>{formatCompact(nonPerforming)} NP</small></div>
          <div><span>ARREARS</span><strong className="mono">{arrCcy.length ? formatCompact(totalArr) : '—'}</strong><small>{activeCcy} overdue</small></div>
          <div><span>FINANCED</span><strong className="mono">{finCcy.length ? formatCompact(financedAmt) : '—'}</strong><small>{fmtInt(loansFinanced)} loans</small></div>
        </div>

        <RingGauge
          value={nplPct}
          max={15}
          label="NPL VS 5% APPETITE"
          tone={nplPct !== null && nplPct > 5 ? 'rose' : 'emerald'}
          display={nplPct === null ? '—' : `${nplPct.toFixed(1)}%`}
        />
      </div>

      <EmptyOverlay demo={demo} loading={loading} error={error} />

      <div className="sc-grid-3">
        <div className="sc-pane">
          <div className="sc-pane-head"><i className="sc-dot navy" /><h3>ARREARS MIX ({activeCcy})</h3></div>
          <div className="sc-stacked-bar">
            {arrParts.map(p => (
              <div
                key={p.label}
                title={`${p.label}: ${formatCompact(p.value)}`}
                style={{ width: `${Math.max(p.value > 0 ? 3 : 0, (p.value / arrDen) * 100)}%`, background: p.color }}
              />
            ))}
          </div>
          <div className="sc-class-list">
            {arrParts.map(p => (
              <div className="sc-class-row" key={p.label}>
                <span className="sc-class-name"><i style={{ background: p.color }} />{p.label}</span>
                <strong className="mono">{arrCcy.length ? formatCompact(p.value) : '—'}</strong>
                <span className="mono sc-muted">{arrCcy.length ? fmtPct(pct(p.value, arrDen), 1) : '—'}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="sc-pane">
          <div className="sc-pane-head">
            <i className="sc-dot coral" />
            <h3>NPL VS APPETITE</h3>
            <span className="sc-appetite-pill">5% limit</span>
          </div>
          <div className="sc-appetite-list">
            {topQuality.length ? topQuality.map(r => {
              const v = numVal(r.npl_pct) ?? 0;
              return (
                <div className="sc-appetite-row" key={strVal(r.branch_code) + activeCcy}>
                  <span className="sc-appetite-name">{shortLabel(branchLabel(r), 13)}</span>
                  <div className="sc-appetite-track">
                    <span className="sc-appetite-line" style={{ left: '20%' }} />
                    <div className={'sc-appetite-fill ' + (v > 5 ? 'rose' : 'emerald')} style={{ width: `${Math.max(v > 0 ? 3 : 0, Math.min(100, (v / 25) * 100))}%` }} />
                  </div>
                  <strong className="mono">{v.toFixed(1)}%</strong>
                </div>
              );
            }) : <p className="sc-muted">No branch NPL rows in {activeCcy}.</p>}
          </div>
        </div>

        <div className="sc-pane">
          <div className="sc-pane-head"><i className="sc-dot amber" /><h3>NON-PERFORMING TOP 4</h3></div>
          <div className="sc-waterfall">
            {topNonPerf.length ? topNonPerf.map(r => {
              const v = numVal(r.nonperforming_amount) ?? 0;
              return (
                <div className="sc-wf-col" key={strVal(r.branch_code)}>
                  <span className="sc-wf-val mono">{formatCompact(v)}</span>
                  <div className="sc-wf-slot">
                    <div className="sc-wf-bar burgundy" style={{ height: Math.max(8, (v / maxNp) * 106) }} />
                  </div>
                  <span className="sc-wf-lbl">{shortLabel(branchLabel(r), 9)}</span>
                </div>
              );
            }) : <p className="sc-muted">No non-performing loans in {activeCcy}.</p>}
          </div>
        </div>
      </div>

      <div className="sc-strip-6">
        <div><span>FINANCED</span><strong className="mono">{fmtInt(loansFinanced)}</strong><small>Loans originated</small></div>
        <div><span>AMOUNT</span><strong className="mono">{formatCompact(financedAmt)}</strong><small>{activeCcy} total</small></div>
        <div><span>ACCOUNTS</span><strong className="mono">{fmtInt(loanAccounts)}</strong><small>{nplCcy.length} branches</small></div>
        <div><span>&gt;5% NPL</span><strong className="mono">{nplCcy.filter(r => (numVal(r.npl_pct) ?? 0) > 5).length}</strong><small>Above appetite</small></div>
        <div><span>TOP NPL</span><strong className="mono">{topQuality[0] ? `${(numVal(topQuality[0].npl_pct) ?? 0).toFixed(1)}%` : '—'}</strong><small>{topQuality[0] ? shortLabel(branchLabel(topQuality[0]), 14) : '—'}</small></div>
        <div><span>PRINCIPAL</span><strong className="mono">{formatCompact(principalArr)}</strong><small>Arrears due</small></div>
      </div>
    </section>
  );
}

/* 6. CFO — Statement of Financial Health (Image 6) */
function CfoScorecard({ datasets, loading, error, demo }: ScorecardInnerProps) {
  const mtdRows = rowsOf(datasets, 'cfo-mtd-pnl');
  const mixRows = rowsOf(datasets, 'cfo-income-mix');
  const branchRows = rowsOf(datasets, 'cfo-branch-profit');
  const glRows = rowsOf(datasets, 'cfo-gl-summary');

  const branchIncome = sumCol(branchRows, 'income_lcy');
  const branchExpense = sumCol(branchRows, 'expense_lcy');
  const branchNet = sumCol(branchRows, 'net_result_lcy');
  const cirPct = pct(Math.abs(branchExpense), Math.abs(branchIncome));
  const profitableCount = branchRows.filter(r => (numVal(r.net_result_lcy) ?? 0) > 0).length;
  const lossCount = branchRows.filter(r => (numVal(r.net_result_lcy) ?? 0) < 0).length;
  const mtdMovement = sumCol(mtdRows, 'movement_lcy');

  const mixMax = Math.max(1, ...mixRows.map(r => Math.abs(numVal(r.amount_lcy) ?? 0)));
  const maxBlock = Math.max(1, Math.abs(branchIncome), Math.abs(branchExpense));
  const topRatioBranches = [...branchRows]
    .filter(r => (numVal(r.income_lcy) ?? 0) > 0)
    .map(r => ({
      name: branchLabel(r),
      code: strVal(r.branch_code),
      ratio: (Math.abs(numVal(r.expense_lcy) ?? 0) / Math.abs(numVal(r.income_lcy) ?? 1)) * 100,
    }))
    .sort((a, b) => b.ratio - a.ratio)
    .slice(0, 6);

  return (
    <section className="sc-card sc-cfo" aria-label="CFO statement of financial health">
      <div className="sc-cfo-head">
        <div>
          <span className="sc-eyebrow dark">CFO STATEMENT · LCY</span>
          <h2>Statement of financial health</h2>
        </div>
        <div className="sc-net-badge">
          <div>
            <span>NET RESULT</span>
            <strong className="mono">{branchRows.length ? `LCY ${formatCompact(branchNet, true)}` : '—'}</strong>
          </div>
          <small>{profitableCount} profit · {lossCount} loss</small>
        </div>
      </div>

      <EmptyOverlay demo={demo} loading={loading} error={error} />

      <div className="sc-grid-3">
        <div className="sc-pane">
          <div className="sc-pane-head"><strong className="sc-sec-num">01</strong><h3>INCOME VS EXPENSE</h3></div>
          <div className="sc-bs-compare">
            <div className="sc-bs-col">
              <div className="sc-bs-block navy" style={{ height: Math.max(58, (Math.abs(branchIncome) / maxBlock) * 120) }}>
                <span>Income</span>
                <strong className="mono">{branchRows.length ? formatCompact(branchIncome) : '—'}</strong>
              </div>
              <small className="mono">{branchRows.length} br.</small>
            </div>
            <div className="sc-bs-check"><CheckCircle2 size={18} aria-hidden="true" /></div>
            <div className="sc-bs-col">
              <div className="sc-bs-block coral" style={{ height: Math.max(58, (Math.abs(branchExpense) / maxBlock) * 120) }}>
                <span>Expense</span>
                <strong className="mono">{branchRows.length ? formatCompact(branchExpense) : '—'}</strong>
              </div>
              <small className="mono">CIR {fmtPct(cirPct, 1)}</small>
            </div>
          </div>
        </div>

        <div className="sc-pane">
          <div className="sc-pane-head"><strong className="sc-sec-num">02</strong><h3>INCOME MIX &amp; GL</h3></div>
          <div className="sc-class-list">
            {mixRows.map(r => {
              const val = numVal(r.amount_lcy) ?? 0;
              return (
                <div className="sc-cfo-mix-row" key={strVal(r.category)}>
                  <span>{humanize(strVal(r.category))}</span>
                  <div className="sc-cfo-bar-track">
                    <div className="sc-cfo-bar-fill teal" style={{ width: `${Math.max(5, (Math.abs(val) / mixMax) * 100)}%` }} />
                  </div>
                  <strong className="mono">{formatCompact(val)}</strong>
                </div>
              );
            })}
            {glRows.length > 0 && <div className="sc-sub-divider">GL SUMMARY</div>}
            {glRows.slice(0, 4).map(r => {
              const val = numVal(r.metric_value);
              const unit = strVal(r.unit);
              return (
                <div className="sc-cfo-mix-row subtle" key={strVal(r.metric)}>
                  <span>{shortLabel(humanize(strVal(r.metric)), 18)}</span>
                  <span className="sc-muted">{unit || 'LCY'}</span>
                  <strong className="mono">{unit === '%' ? fmtPct(val, 2) : formatCompact(val)}</strong>
                </div>
              );
            })}
          </div>
        </div>

        <div className="sc-pane">
          <div className="sc-pane-head"><strong className="sc-sec-num">03</strong><h3>EXPENSE / INCOME</h3></div>
          <div className="sc-appetite-list">
            {topRatioBranches.length ? topRatioBranches.map(b => {
              const onTarget = b.ratio <= 60;
              return (
                <div className="sc-appetite-row" key={b.code}>
                  <span className="sc-appetite-name">{shortLabel(b.name, 13)}</span>
                  <div className="sc-appetite-track">
                    <span className="sc-diamond-mark" style={{ left: '50%' }} title="60% target" />
                    <div className={'sc-appetite-fill ' + (onTarget ? 'emerald' : 'rose')} style={{ width: `${Math.max(4, Math.min(100, (b.ratio / 120) * 100))}%` }} />
                  </div>
                  <strong className="mono">{b.ratio.toFixed(1)}%</strong>
                </div>
              );
            }) : <p className="sc-muted">No branch ratios returned.</p>}
          </div>
          <p className="sc-muted sc-tiny">Diamond marks 60% target.</p>
        </div>
      </div>

      <div className="sc-ribbon cols-8">
        <div><span>INCOME</span><strong className="mono">{branchRows.length ? formatCompact(branchIncome) : '—'}</strong><small>LCY</small></div>
        <div><span>EXPENSE</span><strong className="mono">{branchRows.length ? formatCompact(branchExpense) : '—'}</strong><small>LCY</small></div>
        <div><span>NET</span><strong className="mono">{branchRows.length ? formatCompact(branchNet, true) : '—'}</strong><small>Result</small></div>
        <div><span>PROFIT</span><strong className="mono">{profitableCount}</strong><small>Branches</small></div>
        <div><span>LOSS</span><strong className="mono">{lossCount}</strong><small>Branches</small></div>
        <div><span>GL</span><strong className="mono">{glRows.length}</strong><small>Items</small></div>
        <div><span>MTD</span><strong className="mono">{mtdRows.length ? formatCompact(mtdMovement, true) : '—'}</strong><small>Move</small></div>
        <div><span>CIR</span><strong className="mono">{fmtPct(cirPct, 1)}</strong><small>Ratio</small></div>
      </div>
    </section>
  );
}

/* 7. CEO — Bank Positioning (Image 7) */
function CeoScorecard({ datasets, asOfDate, loading, error, demo }: ScorecardInnerProps) {
  const yoyRows = rowsOf(datasets, 'ceo-yoy-pnl');
  const cirRows = rowsOf(datasets, 'ceo-cost-income');
  const topBranches = rowsOf(datasets, 'ceo-top-branches');
  const bottomBranches = rowsOf(datasets, 'ceo-bottom-branches');
  const nplSegRows = rowsOf(datasets, 'ceo-npl-segment');
  const exposureRows = rowsOf(datasets, 'ceo-large-exposure');

  const totalIncome = sumCol(cirRows, 'income_lcy');
  const totalCost = sumCol(cirRows, 'cost_lcy');
  const aggCir = pct(Math.abs(totalCost), Math.abs(totalIncome));
  const worstSeg = [...nplSegRows].sort((a, b) => (numVal(b.npl_pct) ?? 0) - (numVal(a.npl_pct) ?? 0))[0];
  const topFee = topBranches[0];

  const tiles = [
    { label: 'INCOME', value: cirRows.length ? formatCompact(totalIncome) : '—', sub: `${cirRows.length} branches`, pct: cirRows.length ? 85 : 0, icon: Landmark, tone: 'navy' },
    { label: 'COST', value: cirRows.length ? formatCompact(totalCost) : '—', sub: `${fmtPct(aggCir, 1)} of inc.`, pct: Math.min(100, aggCir ?? 0), icon: Coins, tone: 'coral' },
    { label: 'COST / INC', value: fmtPct(aggCir, 1), sub: aggCir !== null && aggCir > 60 ? 'Above 60%' : 'On target', pct: Math.min(100, aggCir ?? 0), icon: Gauge, tone: aggCir !== null && aggCir > 60 ? 'rose' : 'emerald' },
    { label: 'MAX SEG NPL', value: worstSeg ? fmtPct(numVal(worstSeg.npl_pct), 2) : '—', sub: worstSeg ? `${strVal(worstSeg.business_segment)} · ${strVal(worstSeg.currency)}` : 'No rows', pct: Math.min(100, (numVal(worstSeg?.npl_pct) ?? 0) * 4), icon: AlertTriangle, tone: (numVal(worstSeg?.npl_pct) ?? 0) > 5 ? 'rose' : 'emerald' },
    { label: 'TOP FEES', value: topFee ? formatCompact(numVal(topFee.net_fees_and_commission_lcy)) : '—', sub: topFee ? shortLabel(branchLabel(topFee), 16) : 'No rows', pct: topFee ? 90 : 0, icon: TrendingUp, tone: 'indigo' },
    { label: 'EXPOSURES', value: exposureRows.length ? fmtInt(exposureRows.length) : '—', sub: exposureRows.length ? 'Records' : '0 in feed', pct: exposureRows.length ? 40 : 0, icon: Building2, tone: 'amber' },
  ];

  return (
    <section className="sc-card sc-ceo" aria-label="CEO bank positioning scorecard">
      <div className="sc-banner-grad">
        <div className="sc-banner-head">
          <span className="sc-banner-icon"><Layers size={17} aria-hidden="true" /></span>
          <div>
            <h2>Bank Positioning</h2>
            <p>Headline efficiency, asset quality and branch performance</p>
          </div>
        </div>
        <span className="sc-banner-badge mono">Snapshot · {asOfDate}</span>
      </div>

      <EmptyOverlay demo={demo} loading={loading} error={error} />

      <div className="sc-kpi-6 ceo">
        {tiles.map(t => {
          const Icon = t.icon;
          return (
            <div className={'sc-tile-card with-bar ' + t.tone} key={t.label}>
              <div className="sc-tile-top">
                <span>{t.label}</span>
                <span className="sc-tile-icon"><Icon size={13} aria-hidden="true" /></span>
              </div>
              <strong className="mono">{t.value}</strong>
              <small>{t.sub}</small>
              <div className="sc-mini-progress"><div style={{ width: `${t.pct}%` }} /></div>
            </div>
          );
        })}
      </div>

      <div className="sc-grid-3 ceo-lists">
        <div className="sc-pane">
          <div className="sc-pane-head"><i className="sc-dot navy" /><h3>YOY P&amp;L</h3></div>
          <div className="sc-class-list">
            {yoyRows.length ? yoyRows.map((r, i) => (
              <div className="sc-class-row" key={strVal(r.category) + i}>
                <span>{shortLabel(humanize(strVal(r.category)), 18)}</span>
                <strong className="mono">{formatCompact(numVal(r.amount_lcy), true)}</strong>
              </div>
            )) : <p className="sc-muted">No YoY P&amp;L rows.</p>}
          </div>
        </div>
        <div className="sc-pane">
          <div className="sc-pane-head"><i className="sc-dot emerald" /><h3>TOP 5 FEES</h3></div>
          <div className="sc-class-list">
            {topBranches.length ? topBranches.map(r => (
              <div className="sc-class-row" key={strVal(r.branch_code)}>
                <span>{shortLabel(branchLabel(r), 18)}</span>
                <strong className="mono">{formatCompact(numVal(r.net_fees_and_commission_lcy))}</strong>
              </div>
            )) : <p className="sc-muted">No top fee branches.</p>}
          </div>
        </div>
        <div className="sc-pane">
          <div className="sc-pane-head"><i className="sc-dot rose" /><h3>WATCHLIST 5</h3></div>
          <div className="sc-class-list">
            {bottomBranches.length ? bottomBranches.map(r => (
              <div className="sc-class-row" key={strVal(r.branch_code)}>
                <span>{shortLabel(branchLabel(r), 18)}</span>
                <strong className="mono">{formatCompact(numVal(r.net_fees_and_commission_lcy), true)}</strong>
              </div>
            )) : <p className="sc-muted">No watchlist rows.</p>}
          </div>
        </div>
      </div>

      <p className="sc-muted sc-tiny">
        <UserCheck size={12} aria-hidden="true" /> LCR &amp; investment balances are not mapped in approved Oracle queries.
      </p>
    </section>
  );
}

export function DashboardScorecard(props: ScorecardInnerProps & { dashboardId: DashboardId }) {
  switch (props.dashboardId) {
    case 'head-of-business':
      return <HobScorecard {...props} />;
    case 'marketing':
      return <MarketingScorecard {...props} />;
    case 'rm':
      return <RmScorecard {...props} />;
    case 'agency-banking':
      return <AgencyScorecard {...props} />;
    case 'credit':
      return <CreditScorecard {...props} />;
    case 'cfo':
      return <CfoScorecard {...props} />;
    case 'ceo':
      return <CeoScorecard {...props} />;
    default:
      return null;
  }
}
