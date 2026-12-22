import { FormEvent, useState } from 'react';
import { ArrowRight } from 'lucide-react';
import rumangoWordmark from '../assets/rumango-wordmark.png';
import { CustomerAccount, DashboardId, DashboardMeta } from '../types/dashboard';
import { LegalDocType } from './LegalModal';

interface Props {
  sampleCustomers: CustomerAccount[];
  dashboards: DashboardMeta[];
  initialCustomer: CustomerAccount;
  initialDashboard: DashboardId;
  authEnabled?: boolean;
  authAuthenticated?: boolean;
  authUser?: string;
  onEnter: (customer: CustomerAccount, dashboardId: DashboardId) => void;
  onOpenLegal: (doc: LegalDocType) => void;
}

export function AccountGate({
  sampleCustomers,
  dashboards,
  initialCustomer,
  initialDashboard,
  authEnabled = false,
  authAuthenticated = true,
  authUser = 'Authorized Analyst',
  onEnter,
  onOpenLegal,
}: Props) {
  const [cif, setCif] = useState(initialCustomer.cif);
  const [accountNo, setAccountNo] = useState(initialCustomer.accountNo);
  const [customerName, setCustomerName] = useState(initialCustomer.customerName);
  const [asOfDate, setAsOfDate] = useState(initialCustomer.asOfDate);
  const [dashboardId, setDashboardId] = useState<DashboardId>(initialDashboard);
  const [error, setError] = useState('');

  const pickSample = (c: CustomerAccount) => {
    setCif(c.cif);
    setAccountNo(c.accountNo);
    setCustomerName(c.customerName);
    setAsOfDate(c.asOfDate);
    setError('');
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const cleanCif = cif.trim();
    const cleanAcc = accountNo.trim();
    const cleanName = customerName.trim();

    if ((!cleanCif && !cleanAcc) || (!/[0-9]/.test(cleanCif) && !/[0-9]/.test(cleanAcc))) {
      setError(
        cleanName
          ? 'A unique identifier is required. Enter a CIF or Account Number.'
          : 'Enter a Customer/CIF Number or Account Number.'
      );
      return;
    }
    setError('');

    const matched = sampleCustomers.find((c) => c.cif === cleanCif || (cleanAcc && c.accountNo === cleanAcc));
    const customer: CustomerAccount = matched
      ? { ...matched, customerName: cleanName || matched.customerName, accountNo: cleanAcc || matched.accountNo, asOfDate }
      : {
          ...sampleCustomers[0],
          cif: cleanCif || cleanAcc,
          accountNo: cleanAcc || '—',
          customerName: cleanName || `Customer ${cleanCif || cleanAcc}`,
          initials: (cleanName || 'CU').split(' ').filter(Boolean).slice(0, 2).map((p) => p[0].toUpperCase()).join('') || 'CU',
          asOfDate,
          balanceScale: 1,
        };
    onEnter(customer, dashboardId);
  };

  return (
    <div className="gate-backdrop">
      <div className="gate-card animate-in" role="main" aria-labelledby="gate-heading">
        <aside className="gate-brand">
          <div className="brand-logo brand-gate">
            <img src={rumangoWordmark} alt="Rumango" className="brand-wordmark gate-wordmark" />
            <span className="brand-divider" aria-hidden="true" />
            <span className="brand-product-gate">Customer360</span>
          </div>

          <h1 id="gate-heading" className="gate-headline">Customer 360 &amp; Executive Suite</h1>
          <p className="gate-copy">
            Look up a CIF or Account Number to open 8 role dashboards with live ECharts widgets and AI queries.
          </p>

          <div className="gate-footer-note">Authorized banking access · Demo fallback included</div>
        </aside>

        <section className="gate-form-panel">
          <div>
            <h2>Open Dashboard</h2>
          </div>

          <div
            className="quick-picks"
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: 10,
              flexWrap: 'wrap',
            }}
          >
            <div>
              <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--ink-primary)' }}>
                {authEnabled ? (authAuthenticated ? `Signed in: ${authUser}` : 'Keycloak SSO Required') : 'Keycloak OIDC · Dev Bypass Active'}
              </div>
              <div style={{ fontSize: 11, color: 'var(--ink-muted)' }}>
                {authEnabled ? 'Verified via Authlib OpenID Connect' : 'Set AUTH_ENABLED=true in backend/.env to enforce SSO'}
              </div>
            </div>
            <button
              type="button"
              className="btn-secondary"
              style={{ height: 32, padding: '0 12px', fontSize: 12 }}
              onClick={() => { window.location.href = '/api/auth/login'; }}
            >
              Sign in with Keycloak
            </button>
          </div>

          <div className="quick-picks">
            <span className="quick-label">Demo profiles</span>
            <div className="chip-row">
              {sampleCustomers.map((c) => (
                <button
                  key={c.cif}
                  type="button"
                  className={`sample-chip ${cif === c.cif ? 'active' : ''}`}
                  onClick={() => pickSample(c)}
                  aria-pressed={cif === c.cif}
                >
                  <strong className="mono-code">{c.cif}</strong>
                  <span>{c.segment}</span>
                </button>
              ))}
            </div>
          </div>

          <form onSubmit={handleSubmit} className="lookup-form" noValidate>
            <div className="field-grid">
              <div className="field">
                <label htmlFor="gate-cif">CIF / Customer No <span className="req">*</span></label>
                <input id="gate-cif" value={cif} onChange={(e) => setCif(e.target.value)} placeholder="Enter customer number" required />
              </div>
              <div className="field">
                <label htmlFor="gate-account">Account No</label>
                <input id="gate-account" value={accountNo} onChange={(e) => setAccountNo(e.target.value)} placeholder="25059380" />
              </div>
            </div>

            <div className="field-grid">
              <div className="field">
                <label htmlFor="gate-date">As-of Date</label>
                <input id="gate-date" type="date" value={asOfDate} onChange={(e) => setAsOfDate(e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor="gate-dashboard">Dashboard</label>
                <select id="gate-dashboard" value={dashboardId} onChange={(e) => setDashboardId(e.target.value as DashboardId)}>
                  {dashboards.map((d) => (
                    <option key={d.id} value={d.id}>{d.tabLabel}</option>
                  ))}
                </select>
              </div>
            </div>

            <div className="field">
              <label htmlFor="gate-name">Name <span className="opt">(optional)</span></label>
              <input id="gate-name" value={customerName} onChange={(e) => setCustomerName(e.target.value)} placeholder="Reference only" />
            </div>

            {error && <div className="error-banner" role="alert">{error}</div>}

            <div className="form-actions">
              <button
                type="button"
                className="btn-secondary"
                onClick={() => { setCif(''); setAccountNo(''); setCustomerName(''); setError(''); }}
              >
                Clear
              </button>
              <button type="submit" className="btn-primary">
                <span>Launch</span>
                <ArrowRight size={16} aria-hidden="true" />
              </button>
            </div>
          </form>

          <div className="gate-legal-links">
            <button type="button" className="link-btn" onClick={() => onOpenLegal('privacy')}>Privacy</button>
            <button type="button" className="link-btn" onClick={() => onOpenLegal('terms')}>Terms</button>
            <button type="button" className="link-btn" onClick={() => onOpenLegal('cookies')}>Cookies</button>
          </div>
        </section>
      </div>
    </div>
  );
}
