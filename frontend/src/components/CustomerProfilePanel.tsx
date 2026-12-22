import { useEffect, useMemo, useState } from 'react';
import { CheckCircle2, Phone, Shield, Users } from 'lucide-react';
import { fetchJson, formatCompact, type CustomerSummaryResponse } from '../services/bankingWorkbenchApi';
import { SAMPLE_CUSTOMERS } from '../data/mockBankingData';
import type { Customer } from './CustomerCard';

function useCountUp(target: number | null | undefined): number | null {
  const [display, setDisplay] = useState<number | null>(target ?? null);

  useEffect(() => {
    if (target === null || target === undefined || !Number.isFinite(target)) {
      setDisplay(null);
      return;
    }
    const reduced =
      typeof document !== 'undefined' &&
      (document.documentElement.dataset.motion === 'reduced' ||
        window.matchMedia?.('(prefers-reduced-motion: reduce)').matches);
    if (reduced) {
      setDisplay(target);
      return;
    }
    let frame = 0;
    const start = performance.now();
    const duration = 680;
    const tick = (now: number) => {
      const p = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - p, 3);
      setDisplay(target * eased);
      if (p < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [target]);

  return display;
}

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

function getAge(raw: string | null | undefined, refDate: string): number | null {
  if (!raw) return null;
  const dob = new Date(String(raw).slice(0, 10) + 'T00:00:00');
  const ref = new Date(refDate.slice(0, 10) + 'T00:00:00');
  if (Number.isNaN(dob.getTime()) || Number.isNaN(ref.getTime())) return null;
  let age = ref.getFullYear() - dob.getFullYear();
  if (ref.getMonth() < dob.getMonth() || (ref.getMonth() === dob.getMonth() && ref.getDate() < dob.getDate())) {
    age -= 1;
  }
  return age >= 0 && age < 130 ? age : null;
}

function initialsOf(name: string): string {
  const parts = name.replace(/^(mr|mrs|ms|dr|prof)\.?\s+/i, '').trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return 'CU';
  return parts.length === 1 ? parts[0].slice(0, 2).toUpperCase() : (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

function CreditGauge({ score, riskRating }: { score: number | null; riskRating?: string | null }) {
  if (score === null) {
    const tier = (riskRating || '').trim().toLowerCase();
    const level = tier.startsWith('high') ? 3 : tier.startsWith('med') ? 2 : tier.startsWith('low') ? 1 : 0;
    const tone = level === 3 ? 'risk-high' : level === 2 ? 'risk-medium' : level === 1 ? 'risk-low' : 'risk-unknown';
    return (
      <div className={`risk-box ${tone}`} role="status" aria-label={riskRating ? `Risk rating ${riskRating}, no bureau score` : 'No bureau score available'}>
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

export function CustomerProfilePanel({ customer, masked }: { customer: Customer; masked: boolean }) {
  const [summary, setSummary] = useState<CustomerSummaryResponse | null>(null);
  const [loading, setLoading] = useState(!customer.demo);
  const [loadError, setLoadError] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (customer.demo) {
      setLoading(false);
      setLoadError(false);
      return;
    }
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
      .then(result => {
        if (!controller.signal.aborted) {
          setSummary(result);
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
  }, [customer.cif, customer.date, customer.demo, attempt]);

  const demo = SAMPLE_CUSTOMERS[0];
  const profile = summary?.profile ?? null;
  const metrics = summary?.metrics;

  const displayName = customer.demo ? demo.customerName : String(profile?.cust_name || customer.name);
  const segment = customer.demo ? demo.segment : String(profile?.business_segment || customer.segment || 'Unclassified');
  const branchCode = customer.demo ? '' : String(profile?.cif_branch || customer.branch || '');
  const branchName = customer.demo
    ? demo.branch
    : profile?.branch_name
      ? `${branchCode ? branchCode + '-' : ''}${profile.branch_name}`
      : branchCode || '—';

  const kycRaw = customer.demo ? 'V' : String(profile?.kyc_details || '').toUpperCase();
  const kycVerified = kycRaw === 'V' || kycRaw === 'VERIFIED';
  const kycLabel = kycVerified ? 'Verified' : kycRaw || 'Pending';

  const rawCredit = customer.demo
    ? demo.creditScore
    : profile?.credit_rating !== null && profile?.credit_rating !== undefined && !Number.isNaN(Number(profile.credit_rating))
      ? Number(profile.credit_rating)
      : null;
  const riskRating = customer.demo ? null : (metrics?.risk_rating ?? (profile?.risk_rating ? String(profile.risk_rating) : null));

  const depositsVal = customer.demo ? 2_960_000 : (metrics?.deposits_total ?? null);
  const loansVal = customer.demo ? 2_920_000 : (metrics?.loans_total ?? null);
  const netPosVal = customer.demo ? 40_000 : (metrics?.net_position ?? null);
  const revenueVal = customer.demo ? 2_400 : (metrics?.total_revenue ?? null);
  const netIntVal = customer.demo ? 2_400 : (metrics?.net_interest ?? null);
  const cashFlowVal = customer.demo ? 2_140_000 : (metrics?.net_cash_flow ?? null);
  const digitalVal = customer.demo ? 4_350_000 : (metrics?.digital_ytd ?? null);

  const animNetPos = useCountUp(netPosVal);
  const animRevenue = useCountUp(revenueVal);
  const animNetInt = useCountUp(netIntVal);
  const animCash = useCountUp(cashFlowVal);
  const animDigital = useCountUp(digitalVal);

  const depositShare = useMemo(() => {
    const dep = Math.max(0, Number(depositsVal ?? 0));
    const ln = Math.max(0, Number(loansVal ?? 0));
    return dep + ln <= 0 ? 50 : Math.round((dep / (dep + ln)) * 100);
  }, [depositsVal, loansVal]);

  const tenureYears = customer.demo ? demo.tenureYears : (metrics?.tenure_years ?? null);
  const productsCount = customer.demo ? demo.productsCount : (metrics?.products_count ?? 0);
  const activeCount = customer.demo ? 4 : (metrics?.accounts_count ?? 0) + (metrics?.loans_count ?? 0);

  const mobile = customer.demo ? demo.mobile : (profile?.per_mobile_number ? String(profile.per_mobile_number) : null);
  const homeTel = customer.demo ? demo.homePhone : (profile?.hometelephone ? String(profile.hometelephone) : null);
  const email = customer.demo ? demo.email : (profile?.per_e_mail ? String(profile.per_e_mail) : null);
  const custType = customer.demo ? demo.customerType : String(profile?.cust_type || segment || '—');
  const rmName = customer.demo ? demo.relationshipManager : String(profile?.relationship_mngr || '—');
  const rmId = customer.demo ? demo.rmId : String(profile?.rm_id || '—');
  const customerSince = customer.demo
    ? demo.customerSince
    : profile?.cif_creation_date
      ? `${formatDateLabel(String(profile.cif_creation_date))}${tenureYears !== null ? ` · ${tenureYears} yrs` : ''}`
      : '—';

  const dobRaw = customer.demo ? '1987-09-17' : (profile?.per_dt_of_birth ? String(profile.per_dt_of_birth) : null);
  const age = getAge(dobRaw, customer.date);
  const genderRaw = customer.demo ? 'Male' : profile?.per_sex === 'M' ? 'Male' : profile?.per_sex === 'F' ? 'Female' : (profile?.per_sex ? String(profile.per_sex) : '—');
  const nationalId = customer.demo ? demo.nationalId : (profile?.per_national_id ? String(profile.per_national_id) : null);
  const passport = customer.demo ? demo.passportExpiry : (profile?.per_passport_no ? String(profile.per_passport_no) : null);
  const passportExp = customer.demo ? '' : (profile?.ppt_exp_date ? formatDateLabel(String(profile.ppt_exp_date)) : '');

  const revenueDetail = customer.demo
    ? demo.revenueDetail
    : metrics?.interest_earned !== null && metrics?.interest_earned !== undefined
      ? `earned ${formatCompact(metrics.interest_earned)} · paid ${formatCompact(metrics.interest_paid)} · fees ${formatCompact(metrics.fees_total)}`
      : 'No revenue rows on date';

  const cashFlowDetail = customer.demo
    ? demo.cashFlowDetail
    : metrics?.inflow_ytd !== null && metrics?.inflow_ytd !== undefined
      ? `inflow ${formatCompact(metrics.inflow_ytd)} · outflow ${formatCompact(metrics.outflow_ytd)}`
      : 'No YTD cash flow rows';

  const digitalDetail = customer.demo
    ? demo.digitalTxns
    : metrics?.digital_txns !== null && metrics?.digital_txns !== undefined
      ? `${metrics.digital_txns} digital transactions`
      : 'No channel rows on date';

  return (
    <section className="profile-shell sc-card reveal-card" aria-label="Customer profile overview">
      <div className="profile-banner">
        <div className="profile-identity">
          <div className="profile-avatar" aria-hidden="true">{initialsOf(displayName)}</div>
          <div className="profile-heading">
            <span className="sc-eyebrow">CUSTOMER PROFILE</span>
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
                <button type="button" className="link-button" onClick={() => setAttempt(v => v + 1)}>Retry live data</button>
              ) : `${productsCount} products · ${activeCount} active`}
            </span>
          </div>
        </div>
      </div>

      {loading ? (
        <div className="profile-skeleton" role="status" aria-label="Loading profile metrics">
          <div className="skeleton-line" />
          <div className="skeleton-grid">
            <div className="skeleton-block" />
            <div className="skeleton-block" />
            <div className="skeleton-block" />
          </div>
        </div>
      ) : (
        <>
          <div className="profile-kpi-strip">
            <div className="kpi-cell kpi-position sc-tile-card navy">
              <span className="kpi-label">NET POSITION · DEP VS LOANS</span>
              <strong className="kpi-value mono">{formatCompact(animNetPos, true)}</strong>
              <div className="ratio-bar" role="img" aria-label={`Deposits ${depositShare}%, Loans ${100 - depositShare}%`}>
                <div className="ratio-fill" style={{ width: `${depositShare}%` }} />
              </div>
              <div className="ratio-legend mono">
                <span>Deposits {formatCompact(depositsVal)}</span>
                <span>Loans {formatCompact(loansVal)}</span>
              </div>
            </div>
            <div className="kpi-cell sc-tile-card coral">
              <span className="kpi-label">TOTAL REVENUE</span>
              <strong className="kpi-value mono">{formatCompact(animRevenue)}</strong>
              <span className="kpi-sub">{revenueDetail}</span>
            </div>
            <div className="kpi-cell sc-tile-card indigo">
              <span className="kpi-label">NET INTEREST</span>
              <strong className="kpi-value mono">{formatCompact(animNetInt)}</strong>
              <span className="kpi-sub">earned less paid</span>
            </div>
            <div className="kpi-cell sc-tile-card emerald">
              <span className="kpi-label">NET CASH FLOW {customer.date.slice(0, 4)}</span>
              <strong className="kpi-value mono">{formatCompact(animCash, true)}</strong>
              <span className="kpi-sub">{cashFlowDetail}</span>
            </div>
            <div className="kpi-cell sc-tile-card amber">
              <span className="kpi-label">DIGITAL · YTD</span>
              <strong className="kpi-value mono">{formatCompact(animDigital)}</strong>
              <span className="kpi-sub">{digitalDetail}</span>
            </div>
          </div>

          <div className="profile-detail-grid">
            <div className="detail-col sc-pane">
              <h3><Users size={13} aria-hidden="true" /> RELATIONSHIP</h3>
              <dl>
                <div><dt>Relationship manager</dt><dd>{rmName}</dd></div>
                <div><dt>RM ID</dt><dd className="mono">{masked ? maskId(rmId) : rmId}</dd></div>
                <div><dt>Customer since</dt><dd>{customerSince}</dd></div>
                <div><dt>Home branch</dt><dd>{branchName}</dd></div>
              </dl>
            </div>
            <div className="detail-col sc-pane">
              <h3><Phone size={13} aria-hidden="true" /> CONTACT</h3>
              <dl>
                <div><dt>Mobile</dt><dd className="mono">{masked ? maskPhone(mobile) : (mobile ?? '—')}</dd></div>
                <div><dt>Home telephone</dt><dd className="mono">{masked ? maskPhone(homeTel) : (homeTel ?? '—')}</dd></div>
                <div><dt>Email</dt><dd>{masked ? maskEmail(email) : (email ?? '—')}</dd></div>
                <div><dt>Customer type</dt><dd>{custType}</dd></div>
              </dl>
            </div>
            <div className="detail-col sc-pane">
              <h3><Shield size={13} aria-hidden="true" /> IDENTITY</h3>
              <dl>
                <div><dt>Gender · Age</dt><dd>{genderRaw}{age !== null ? ` · ${age}` : ''}</dd></div>
                <div><dt>Date of birth</dt><dd>{masked ? '•• ••• ••••' : formatDateLabel(dobRaw)}</dd></div>
                <div><dt>National ID</dt><dd className="mono">{masked ? maskId(nationalId) : (nationalId ?? '—')}</dd></div>
                <div><dt>Passport · expiry</dt><dd className="mono">{passport ? `${passport}${passportExp ? ` · ${passportExp}` : ''}` : '—'}</dd></div>
              </dl>
            </div>
          </div>
        </>
      )}
    </section>
  );
}
