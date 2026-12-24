import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { LoadingStatus } from './LoadingStatus';
import { CheckCircle2, Eye, EyeOff, LoaderCircle, Phone, Shield, Users } from 'lucide-react';
import {
  accessPurposes,
  fetchJson,
  formatCompact,
  profileOverview,
  revealPrivateProfile,
  type CustomerSummaryResponse,
  type PrivateProfile,
} from '../services/bankingWorkbenchApi';
type Customer = { cif: string; date: string };

// Private values belong only to this dialog. Never merge them into a
// summary, a conversation, browser storage, or an assistant request.
function usePrivateDetails(customer: Customer, allowed: boolean) {
  const [purpose, setPurpose] = useState('');
  const [pending, setPending] = useState(false);
  const [denied, setDenied] = useState(false);
  const [details, setDetails] = useState<PrivateProfile | null>(null);
  const request = useRef<AbortController | null>(null);
  const expiry = useRef<number | undefined>(undefined);
  const cancel = useCallback(() => {
    request.current?.abort();
    request.current = null;
    window.clearTimeout(expiry.current);
  }, []);
  const conceal = useCallback(() => {
    cancel();
    setDetails(null);
    setPending(false);
    setPurpose('');
    setDenied(false);
  }, [cancel]);

  useLayoutEffect(() => {
    const hidden = () => {
      if (document.visibilityState !== 'visible') conceal();
    };
    window.addEventListener('blur', conceal);
    window.addEventListener('pagehide', conceal);
    window.addEventListener('session-expired', conceal);
    document.addEventListener('visibilitychange', hidden);
    return () => {
      cancel();
      window.removeEventListener('blur', conceal);
      window.removeEventListener('pagehide', conceal);
      window.removeEventListener('session-expired', conceal);
      document.removeEventListener('visibilitychange', hidden);
    };
  }, [cancel, conceal]);

  async function reveal() {
    if (
      !allowed ||
      request.current ||
      !Object.hasOwn(accessPurposes, purpose) ||
      document.hidden ||
      !document.hasFocus()
    )
      return;
    const ctrl = new AbortController();
    request.current = ctrl;
    setPending(true);
    setDenied(false);
    try {
      const result = await revealPrivateProfile(customer, purpose, ctrl.signal);
      if (ctrl.signal.aborted) return;
      if (document.hidden || !document.hasFocus()) return conceal();
      setDetails(result);
      expiry.current = window.setTimeout(conceal, 60000);
    } catch {
      // Never display an upstream exception or denied response body.
      if (!ctrl.signal.aborted) setDenied(true);
    } finally {
      if (request.current === ctrl) {
        request.current = null;
        setPending(false);
        setPurpose('');
      }
    }
  }

  return { details, purpose, setPurpose, pending, denied, conceal, reveal };
}

function formatDateLabel(raw: string | null | undefined): string {
  if (!raw) return '—';
  const d = new Date(String(raw).slice(0, 10) + 'T00:00:00');
  return Number.isNaN(d.getTime())
    ? String(raw).slice(0, 10)
    : d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
}

function getAge(raw: string | null | undefined, refDate: string): number | null {
  if (!raw) return null;
  const dob = new Date(String(raw).slice(0, 10) + 'T00:00:00');
  const ref = new Date(refDate.slice(0, 10) + 'T00:00:00');
  if (Number.isNaN(dob.getTime()) || Number.isNaN(ref.getTime())) return null;
  let age = ref.getFullYear() - dob.getFullYear();
  if (
    ref.getMonth() < dob.getMonth() ||
    (ref.getMonth() === dob.getMonth() && ref.getDate() < dob.getDate())
  ) {
    age -= 1;
  }
  return age >= 0 && age < 130 ? age : null;
}

function initialsOf(name: string): string {
  const parts = name
    .replace(/^(mr|mrs|ms|dr|prof)\.?\s+/i, '')
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  if (!parts.length) return 'CU';
  return parts.length === 1
    ? parts[0].slice(0, 2).toUpperCase()
    : (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

function CreditGauge({ score, riskRating }: { score: number | null; riskRating?: string | null }) {
  if (score === null) {
    const tier = (riskRating || '').trim().toLowerCase();
    const level = tier.startsWith('high') ? 3 : tier.startsWith('med') ? 2 : tier.startsWith('low') ? 1 : 0;
    const tone =
      level === 3 ? 'risk-high' : level === 2 ? 'risk-medium' : level === 1 ? 'risk-low' : 'risk-unknown';
    return (
      <div
        className={`risk-box ${tone}`}
        role="status"
        aria-label={riskRating ? `Risk rating ${riskRating}, no bureau score` : 'No bureau score available'}
      >
        <div className="risk-meter" aria-hidden="true">
          <span className={level >= 1 ? 'active' : ''} />
          <span className={level >= 2 ? 'active' : ''} />
          <span className={level >= 3 ? 'active' : ''} />
        </div>
        <div>
          <strong>{riskRating || '—'}</strong>
          <span>No bureau score</span>
        </div>
      </div>
    );
  }
  const radius = 19;
  const circ = 2 * Math.PI * radius;
  const pct = Math.max(0, Math.min(1, score / 850));
  return (
    <div className="gauge-box">
      <svg viewBox="0 0 48 48" width="44" height="44" aria-hidden="true" className="gauge-svg">
        <circle cx="24" cy="24" r={radius} className="gauge-track" />
        <circle cx="24" cy="24" r={radius} className="gauge-arc" strokeDasharray={`${circ * pct} ${circ}`} />
      </svg>
      <div>
        <strong className="mono">{Math.round(score)}</strong>
        <span>of 850</span>
      </div>
    </div>
  );
}

export function CustomerProfilePanel({ customer, allowed }: { customer: Customer; allowed: boolean }) {
  const [summary, setSummary] = useState<ReturnType<typeof profileOverview> | null>(null);
  const permitted = allowed && !!summary?.reportSource && !!summary.profile && !/^demo-/i.test(customer.cif);
  const { details, purpose, setPurpose, pending, denied, conceal, reveal } = usePrivateDetails(
    customer,
    permitted,
  );
  const identity = permitted ? details?.profile : undefined;
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    setSummary(null);
    const controller = new AbortController();
    setLoading(true);
    setLoadError(false);
    const path =
      '/customers/' +
      encodeURIComponent(customer.cif) +
      '/summary?as_of_date=' +
      encodeURIComponent(customer.date);
    void fetchJson<CustomerSummaryResponse>(path, {
      signal: AbortSignal.any([controller.signal, AbortSignal.timeout(25000)]),
    })
      .then((result) => {
        if (!controller.signal.aborted) {
          setSummary(profileOverview(result, customer));
          setLoading(false);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setLoadError(true);
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, [customer.cif, customer.date, attempt]);

  const profile = summary?.profile ?? null;
  const metrics = summary?.metrics;

  const displayName = identity?.cust_name || 'Customer';
  const segment = String(profile?.business_segment || 'Unclassified');
  const branchCode = String(profile?.cif_branch || '');
  const branchName = profile?.branch_name
    ? `${branchCode ? branchCode + '-' : ''}${profile.branch_name}`
    : branchCode || '—';

  const kycRaw = String(profile?.kyc_details || '').toUpperCase();
  const kycVerified = ['Y', 'YES', 'VERIFIED', 'COMPLETE', 'COMPLETED', '1'].includes(kycRaw);
  const kycLabel = kycVerified ? 'Verified' : kycRaw || 'Unknown';

  const rawCredit =
    String(profile?.credit_rating ?? '').trim() && Number.isFinite(Number(profile?.credit_rating))
      ? Number(profile?.credit_rating)
      : null;
  const riskRating = metrics?.risk_rating ?? (profile?.risk_rating ? String(profile.risk_rating) : null);

  const depositsVal = metrics?.deposits_total ?? null;
  const loansVal = metrics?.loans_total ?? null;
  const netPosVal = metrics?.net_position ?? null;
  const revenueVal = metrics?.total_revenue ?? null;
  const netIntVal = metrics?.net_interest ?? null;
  const cashFlowVal = metrics?.net_cash_flow ?? null;
  const digitalVal = metrics?.digital_ytd ?? null;

  const depositShare = useMemo(() => {
    const dep = Math.max(0, Number(depositsVal ?? 0));
    const ln = Math.max(0, Number(loansVal ?? 0));
    return depositsVal == null || loansVal == null || dep + ln <= 0
      ? null
      : Math.round((dep / (dep + ln)) * 100);
  }, [depositsVal, loansVal]);

  const tenureYears = metrics?.tenure_years ?? null;
  const productsCount = metrics?.products_count ?? '—';
  const activeCount =
    metrics?.accounts_count == null || metrics?.loans_count == null
      ? '—'
      : metrics.accounts_count + metrics.loans_count;

  const privateCell = (key: keyof PrivateProfile['profile'], present?: unknown) =>
    identity ? identity[key] || '—' : present === false ? '—' : '••••';
  const custType = String(profile?.cust_type || segment || '—');
  const rmId = String(profile?.rm_id_masked || '—');
  const customerSince = profile?.cif_creation_date
    ? `${formatDateLabel(String(profile.cif_creation_date))}${tenureYears !== null ? ` · ${tenureYears} yrs` : ''}`
    : '—';

  const dobRaw = identity?.per_dt_of_birth;
  const age = typeof profile?.age_years === 'number' ? profile.age_years : getAge(dobRaw, customer.date);
  const genderRaw =
    identity?.per_sex === 'M' ? 'Male' : identity?.per_sex === 'F' ? 'Female' : privateCell('per_sex');
  const passport = privateCell('per_passport_no', profile?.has_passport);
  const passportExp = identity?.ppt_exp_date ? formatDateLabel(identity.ppt_exp_date) : '';
  const revenueDetail =
    metrics?.interest_earned !== null && metrics?.interest_earned !== undefined
      ? `earned ${formatCompact(metrics.interest_earned)} · paid ${formatCompact(metrics.interest_paid)} · fees ${formatCompact(metrics.fees_total)}`
      : 'No revenue rows on date';

  const cashFlowDetail =
    metrics?.inflow_ytd !== null && metrics?.inflow_ytd !== undefined
      ? `inflow ${formatCompact(metrics.inflow_ytd)} · outflow ${formatCompact(metrics.outflow_ytd)}`
      : 'No YTD cash flow rows';

  const digitalDetail =
    metrics?.digital_txns !== null && metrics?.digital_txns !== undefined
      ? `${metrics.digital_txns} digital transactions`
      : 'No channel rows on date';

  if (loadError)
    return (
      <p role="alert">
        Profile unavailable. <button onClick={() => setAttempt((v) => v + 1)}>Retry</button>
      </p>
    );
  return (
    <section className="profile-shell sc-card reveal-card" aria-label="Customer profile overview">
      <div className="profile-banner">
        <div className="profile-identity">
          <div className="profile-avatar" aria-hidden="true">
            {initialsOf(displayName)}
          </div>
          <div className="profile-heading">
            <span className="sc-eyebrow">Current profile on file</span>
            <h2>{displayName}</h2>
            <div className="profile-tags">
              <span className="sc-pill mono">CIF {customer.cif}</span>
              <span className="sc-pill">{segment}</span>
              <span className="sc-pill">{branchName}</span>
              <span className="sc-pill verified-tag">
                <CheckCircle2 size={11} aria-hidden="true" />
                {kycVerified ? 'KYC Verified' : kycLabel}
              </span>
            </div>
          </div>
        </div>

        <div className="profile-summary-tiles">
          <div className="summary-tile">
            <span className="tile-label">{rawCredit !== null ? 'Credit score' : 'Risk rating'}</span>
            <CreditGauge score={rawCredit} riskRating={riskRating} />
          </div>
          <div className="summary-tile">
            <span className="tile-label">KYC status</span>
            <strong className="tile-value">{kycLabel}</strong>
            <span className="tile-sub">{segment}</span>
          </div>
          <div className="summary-tile">
            <span className="tile-label">Tenure</span>
            <strong className="tile-value mono">{tenureYears !== null ? `${tenureYears} yrs` : '—'}</strong>
            <span className="tile-sub mono">
              {loadError ? (
                <button type="button" className="link-button" onClick={() => setAttempt((v) => v + 1)}>
                  Retry live data
                </button>
              ) : (
                `${productsCount} products · ${activeCount} accounts and loans`
              )}
            </span>
          </div>
        </div>
      </div>

      {loading ? (
        <LoadingStatus label="Loading profile metrics…" />
      ) : (
        <>
          <div className="private-access">
            {!permitted ? (
              <p>Private details are unavailable for this session.</p>
            ) : details ? (
              <>
                <EyeOff size={16} />
                <p role="status">
                  Private details hide after 60 seconds. Audit reference <strong>{details.audit_ref}</strong>
                </p>
                <button type="button" onClick={conceal}>
                  Hide private details
                </button>
              </>
            ) : (
              <>
                <label>
                  Access purpose
                  <select
                    aria-label="Access purpose"
                    disabled={pending}
                    value={purpose}
                    onChange={(event) => setPurpose(event.target.value)}
                  >
                    <option value="">Select a purpose</option>
                    {Object.entries(accessPurposes).map(([id, label]) => (
                      <option key={id} value={id}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
                <button
                  type="button"
                  className="primary"
                  disabled={pending || !purpose}
                  onClick={() => void reveal()}
                >
                  {pending ? <LoaderCircle className="progress-ring" size={16} /> : <Eye size={16} />}
                  Reveal contact and identity
                </button>
                <small>Audited access · 60 seconds</small>
                {denied && <p role="alert">Private details are unavailable for this request.</p>}
              </>
            )}
          </div>
          <div className="profile-kpi-strip">
            <div className="kpi-cell kpi-position sc-tile-card navy">
              <span className="kpi-label">NET POSITION · DEP VS LOANS</span>
              <strong className="kpi-value mono">{formatCompact(netPosVal, true)}</strong>
              {depositShare !== null && (
                <div
                  className="ratio-bar"
                  role="img"
                  aria-label={`Deposits ${depositShare}%, Loans ${100 - depositShare}%`}
                >
                  <div className="ratio-fill" style={{ width: `${depositShare}%` }} />
                </div>
              )}
              <div className="ratio-legend mono">
                <span>Deposits {formatCompact(depositsVal)}</span>
                <span>Loans {formatCompact(loansVal)}</span>
              </div>
            </div>
            <div className="kpi-cell sc-tile-card coral">
              <span className="kpi-label">TOTAL REVENUE</span>
              <strong className="kpi-value mono">{formatCompact(revenueVal)}</strong>
              <span className="kpi-sub">{revenueDetail}</span>
            </div>
            <div className="kpi-cell sc-tile-card indigo">
              <span className="kpi-label">NET INTEREST</span>
              <strong className="kpi-value mono">{formatCompact(netIntVal)}</strong>
              <span className="kpi-sub">earned less paid</span>
            </div>
            <div className="kpi-cell sc-tile-card emerald">
              <span className="kpi-label">NET CASH FLOW {customer.date.slice(0, 4)}</span>
              <strong className="kpi-value mono">{formatCompact(cashFlowVal, true)}</strong>
              <span className="kpi-sub">{cashFlowDetail}</span>
            </div>
            <div className="kpi-cell sc-tile-card amber">
              <span className="kpi-label">DIGITAL · YTD</span>
              <strong className="kpi-value mono">{formatCompact(digitalVal)}</strong>
              <span className="kpi-sub">{digitalDetail}</span>
            </div>
          </div>

          <div className="profile-detail-grid">
            <div className="detail-col sc-pane">
              <h3>
                <Users size={13} aria-hidden="true" /> RELATIONSHIP
              </h3>
              <dl>
                <div>
                  <dt>Manager ID</dt>
                  <dd>{rmId}</dd>
                </div>
                <div>
                  <dt>Customer since</dt>
                  <dd>{customerSince}</dd>
                </div>
                <div>
                  <dt>Home branch</dt>
                  <dd>{branchName}</dd>
                </div>
              </dl>
            </div>
            <div className="detail-col sc-pane">
              <h3>
                <Phone size={13} aria-hidden="true" /> CONTACT
              </h3>
              <dl>
                <div>
                  <dt>Mobile</dt>
                  <dd className="mono">{privateCell('per_mobile_number', profile?.has_mobile)}</dd>
                </div>
                <div>
                  <dt>Home telephone</dt>
                  <dd className="mono">{privateCell('hometelephone', profile?.has_home_phone)}</dd>
                </div>
                <div>
                  <dt>Email</dt>
                  <dd>{privateCell('per_e_mail', profile?.has_email)}</dd>
                </div>
                <div>
                  <dt>Customer type</dt>
                  <dd>{custType}</dd>
                </div>
              </dl>
            </div>
            <div className="detail-col sc-pane">
              <h3>
                <Shield size={13} aria-hidden="true" /> IDENTITY
              </h3>
              <dl>
                <div>
                  <dt>Gender · Age</dt>
                  <dd>
                    {genderRaw}
                    {age !== null ? ` · ${age}` : ''}
                  </dd>
                </div>
                <div>
                  <dt>Date of birth</dt>
                  <dd>{identity ? formatDateLabel(dobRaw) : '•• ••• ••••'}</dd>
                </div>
                <div>
                  <dt>National ID</dt>
                  <dd className="mono">{privateCell('per_national_id', profile?.has_national_id)}</dd>
                </div>
                <div>
                  <dt>Passport · expiry</dt>
                  <dd className="mono">{passportExp ? `${passport} · ${passportExp}` : passport}</dd>
                </div>
              </dl>
            </div>
          </div>
        </>
      )}
    </section>
  );
}
