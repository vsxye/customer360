import { useEffect, useMemo, useState } from 'react';
import {
  ArrowRightLeft,
  CheckCircle2,
  ChevronDown,
  Eye,
  EyeOff,
  X,
} from 'lucide-react';
import {
  fetchJson,
  formatCompact,
  type CustomerSummaryResponse,
} from '../services/bankingWorkbenchApi';
import { SAMPLE_CUSTOMERS } from '../data/mockBankingData';

export type Customer = {
  cif: string;
  name: string;
  date: string;
  branch?: string;
  segment?: string;
  accountHint?: string;
  demo: boolean;
};

function maskPhone(val: string | null | undefined): string {
  if (!val) return '—';
  const clean = String(val).trim();
  return clean.length <= 4 ? clean : `${'•'.repeat(Math.max(3, clean.length - 4))}${clean.slice(-4)}`;
}

function maskEmail(val: string | null | undefined): string {
  if (!val) return '—';
  const [user, domain] = String(val).trim().split('@');
  return domain ? `${user.slice(0, 2)}${'•'.repeat(Math.max(2, user.length - 2))}@${domain}` : maskPhone(val);
}

function maskId(val: string | null | undefined): string {
  if (!val) return '—';
  const clean = String(val).trim();
  return clean.length <= 4 ? clean : `${'•'.repeat(Math.min(8, clean.length - 4))}${clean.slice(-4)}`;
}

function formatDateLabel(raw: string | null | undefined): string {
  if (!raw) return '—';
  const d = new Date(String(raw).slice(0, 10) + 'T00:00:00');
  return Number.isNaN(d.getTime())
    ? String(raw).slice(0, 10)
    : d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
}

export function CustomerCard({
  customer,
  date,
  masked,
  onToggleMask,
  onDateChange,
  onDateApply,
  onSwitch,
}: {
  customer: Customer;
  date: string;
  masked: boolean;
  onToggleMask: () => void;
  onDateChange: (date: string) => void;
  onDateApply: () => void;
  onSwitch: () => void;
}) {
  const [summary, setSummary] = useState<CustomerSummaryResponse | null>(null);
  const [loading, setLoading] = useState(!customer.demo);
  const [profileOpen, setProfileOpen] = useState(false);

  useEffect(() => {
    if (customer.demo) {
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    setLoading(true);
    const path =
      '/customers/' +
      encodeURIComponent(customer.cif) +
      '/summary?as_of_date=' +
      encodeURIComponent(customer.date);
    void fetchJson<CustomerSummaryResponse>(path, {
      signal: AbortSignal.any([controller.signal, AbortSignal.timeout(20000)]),
    })
      .then(result => {
        if (!controller.signal.aborted) {
          setSummary(result);
          setLoading(false);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [customer.cif, customer.date, customer.demo]);

  const demo = SAMPLE_CUSTOMERS[0];
  const profile = summary?.profile ?? null;
  const metrics = summary?.metrics;

  const displayName = customer.demo ? demo.customerName : String(profile?.cust_name || customer.name);
  const segment = customer.demo ? demo.segment : String(profile?.business_segment || customer.segment || 'Retail');
  const branchCode = customer.demo ? '' : String(profile?.cif_branch || customer.branch || '');
  const branchName = customer.demo
    ? demo.branch
    : profile?.branch_name
      ? `${branchCode ? branchCode + '-' : ''}${profile.branch_name}`
      : branchCode || '—';
  const kycRaw = customer.demo ? 'V' : String(profile?.kyc_details || '').toUpperCase();
  const kycVerified = kycRaw === 'V' || kycRaw === 'VERIFIED';

  const accounts = useMemo(() => {
    if (customer.demo) {
      return [
        { tail: '1001', product: 'Current account' },
        { tail: '1002', product: 'Savings account' },
      ];
    }
    const seen = new Map<string, { tail: string; product: string }>();
    (summary?.accounts ?? []).forEach(row => {
      const no = String(row.account_no ?? '').trim();
      if (no) seen.set(no, { tail: no.slice(-4), product: String(row.product || 'Account') });
    });
    return [...seen.values()];
  }, [customer.demo, summary?.accounts]);

  const depositsVal = customer.demo ? 2_960_000 : (metrics?.deposits_total ?? null);
  const loansVal = customer.demo ? 2_920_000 : (metrics?.loans_total ?? null);
  const netPosVal = customer.demo ? 40_000 : (metrics?.net_position ?? null);
  const revenueVal = customer.demo ? 2_400 : (metrics?.total_revenue ?? null);
  const cashFlowVal = customer.demo ? 2_140_000 : (metrics?.net_cash_flow ?? null);
  const creditScore = customer.demo
    ? demo.creditScore
    : profile?.credit_rating !== null && profile?.credit_rating !== undefined && !Number.isNaN(Number(profile.credit_rating))
      ? Number(profile.credit_rating)
      : null;

  const mobile = customer.demo ? demo.mobile : (profile?.per_mobile_number ? String(profile.per_mobile_number) : null);
  const email = customer.demo ? demo.email : (profile?.per_e_mail ? String(profile.per_e_mail) : null);
  const nationalId = customer.demo ? demo.nationalId : (profile?.per_national_id ? String(profile.per_national_id) : null);
  const passport = customer.demo ? demo.passportExpiry : (profile?.per_passport_no ? String(profile.per_passport_no) : null);
  const rmName = customer.demo ? demo.relationshipManager : String(profile?.relationship_mngr || '—');
  const rmId = customer.demo ? demo.rmId : String(profile?.rm_id || '—');
  const tenureYears = customer.demo ? demo.tenureYears : (metrics?.tenure_years ?? null);

  return (
    <>
      <section className="compact-account" aria-labelledby="customer-name">
        <div className="sc-ctx-head compact-account-head">
          <span className="sc-eyebrow">CUSTOMER 360</span>
          <div className="compact-name-row">
            <h2 id="customer-name">{displayName}</h2>
            <button
              type="button"
              className="icon-button compact-switch-btn"
              onClick={onSwitch}
              aria-label="Switch customer"
              title="Switch customer"
            >
              <ArrowRightLeft size={14} aria-hidden="true" />
            </button>
          </div>
          <div className="compact-meta">
            <span className="sc-pill">{segment}</span>
            {kycVerified && (
              <span className="sc-pill compact-verified-pill">
                <CheckCircle2 size={11} aria-hidden="true" /> Verified
              </span>
            )}
          </div>
        </div>

        <div className="compact-account-body">
        {/* Inner framed box matching wireframe: CIF, Acc Number (dropdown if multiple), Date */}
        <div className="compact-id-box">
          <div className="compact-id-row">
            <span className="compact-id-label">CIF</span>
            <strong className="mono">{customer.cif}</strong>
          </div>

          <div className="compact-id-row">
            <span className="compact-id-label">Acc Number</span>
            {accounts.length > 1 ? (
              <details className="account-disclosure">
                <summary className="mono">
                  <span>{accounts.length} accounts</span>
                  <ChevronDown size={13} aria-hidden="true" />
                </summary>
                <ul aria-label="Customer accounts">
                  {accounts.map(({ tail, product }, i) => (
                    <li key={i}>
                      <span>{product}</span>
                      <span className="mono">•••• {tail}</span>
                    </li>
                  ))}
                </ul>
              </details>
            ) : accounts.length === 1 || customer.accountHint ? (
              <span className="mono">•••• {accounts[0]?.tail ?? customer.accountHint}</span>
            ) : (
              <span className="muted-text">{loading ? 'Loading…' : 'None on date'}</span>
            )}
          </div>

          <form
            className="compact-date-row"
            onSubmit={e => {
              e.preventDefault();
              onDateApply();
            }}
          >
            <label htmlFor="report-date" className="compact-id-label">Date</label>
            <div className="compact-date-controls">
              <input
                id="report-date"
                type="date"
                value={date}
                readOnly={customer.demo}
                required
                onChange={e => onDateChange(e.target.value)}
              />
              {!customer.demo && (
                <button type="submit" className="primary sc-btn" disabled={!date || date === customer.date}>
                  Apply
                </button>
              )}
            </div>
          </form>
        </div>

        {/* Compact live metrics strip right inside column 1 */}
        <div className="compact-mini-kpis">
          <div className="navy">
            <span>Net</span>
            <strong className="mono">{formatCompact(netPosVal, true)}</strong>
          </div>
          <div className="coral">
            <span>Deposits</span>
            <strong className="mono">{formatCompact(depositsVal)}</strong>
          </div>
          <div className="indigo">
            <span>Loans</span>
            <strong className="mono">{formatCompact(loansVal)}</strong>
          </div>
        </div>

        <div className="compact-actions">
          <button type="button" className="quiet" onClick={() => setProfileOpen(true)}>
            Full profile
          </button>
          <button type="button" className="quiet" onClick={onToggleMask} aria-pressed={!masked}>
            {masked ? <Eye size={13} aria-hidden="true" /> : <EyeOff size={13} aria-hidden="true" />}
            {masked ? 'Reveal' : 'Mask'}
          </button>
        </div>
        </div>
      </section>

      {profileOpen && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="full-profile-title" onClick={() => setProfileOpen(false)}>
          <div className="modal-card profile-modal reveal-card" onClick={e => e.stopPropagation()}>
            <header className="modal-header">
              <div>
                <p className="modal-sub mono">CIF {customer.cif} · {branchName}</p>
                <h3 id="full-profile-title">{displayName}</h3>
              </div>
              <button type="button" className="icon-button quiet" onClick={() => setProfileOpen(false)} aria-label="Close profile">
                <X size={16} />
              </button>
            </header>
            <div className="modal-body">
              <div className="profile-modal-grid">
                <div><span>Deposits</span><strong className="mono">{formatCompact(depositsVal)}</strong></div>
                <div><span>Loans</span><strong className="mono">{formatCompact(loansVal)}</strong></div>
                <div><span>Net position</span><strong className="mono">{formatCompact(netPosVal, true)}</strong></div>
                <div><span>Revenue YTD</span><strong className="mono">{formatCompact(revenueVal)}</strong></div>
                <div><span>Cash flow YTD</span><strong className="mono">{formatCompact(cashFlowVal, true)}</strong></div>
                <div><span>Credit score</span><strong className="mono">{creditScore !== null ? `${creditScore} / 850` : 'Unverified'}</strong></div>
              </div>
              <dl className="profile-modal-dl">
                <div><dt>Segment</dt><dd>{segment}</dd></div>
                <div><dt>KYC Status</dt><dd>{kycVerified ? 'Verified' : (kycRaw || 'Pending')}</dd></div>
                <div><dt>Tenure</dt><dd>{tenureYears !== null ? `${tenureYears} yrs` : '—'}</dd></div>
                <div><dt>Relationship manager</dt><dd>{rmName}</dd></div>
                <div><dt>RM ID</dt><dd className="mono">{masked ? maskId(rmId) : rmId}</dd></div>
                <div><dt>Customer since</dt><dd>{formatDateLabel(profile?.cif_creation_date ? String(profile.cif_creation_date) : null)}</dd></div>
                <div><dt>Mobile</dt><dd className="mono">{masked ? maskPhone(mobile) : (mobile ?? '—')}</dd></div>
                <div><dt>Email</dt><dd>{masked ? maskEmail(email) : (email ?? '—')}</dd></div>
                <div><dt>National ID</dt><dd className="mono">{masked ? maskId(nationalId) : (nationalId ?? '—')}</dd></div>
                <div><dt>Passport</dt><dd className="mono">{passport ?? '—'}</dd></div>
              </dl>
            </div>
            <footer className="modal-footer">
              <button type="button" className="primary" onClick={() => setProfileOpen(false)}>Done</button>
            </footer>
          </div>
        </div>
      )}
    </>
  );
}
