// Browser checks are opt-in. The API independently enforces the admin role.
type SessionInfo = {
  authenticated: boolean;
  mode: string;
  demo_only?: boolean;
  user?: { roles: string[] };
};
export type CheckAccess = 'staff' | 'admin';

export function checkAccess(session: SessionInfo, demo: boolean): CheckAccess | null {
  if (demo || session.demo_only || !session.authenticated || session.mode !== 'staff' || !session.user)
    return null;
  return session.user.roles.includes('admin') ? 'admin' : 'staff';
}

function fields(input: unknown): Record<string, unknown> {
  return input && typeof input === 'object' ? (input as Record<string, unknown>) : {};
}

function isoDay(value: unknown) {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return;
  const d = new Date(value + 'T00:00:00Z');
  if (Number.isFinite(+d) && d.toISOString().slice(0, 10) === value) return value;
}

export type ServiceCheck = { rows: [string, string][]; notice?: string };

// Discard transport errors, identifiers, model names outside the supported
// profiles and every other server field before keeping the result in React.
export function serviceCheck(
  health: unknown,
  reporting: unknown,
  model: unknown,
  access: CheckAccess,
  selected: string,
): ServiceCheck {
  const status = fields(health);
  const services = fields(status.services);
  const report = fields(reporting);
  if (status.status !== 'ok' || services.auth !== 'staff-enabled')
    return { rows: [], notice: 'Could not verify the bank services. Try again.' };
  const rows: ServiceCheck['rows'] = [];
  let notice: string | undefined;
  if (services.reporting_backend === 'postgres') {
    const linked = services.postgres === 'connected (psycopg3 + pgvector)';
    rows.push(['PostgreSQL', linked ? 'Connected' : 'Unverified']);
    const current =
      linked &&
      services.reporting === 'connected (PostgreSQL snapshot)' &&
      report.backend === 'postgres' &&
      report.available === true &&
      typeof report.snapshot_at === 'string' &&
      report.snapshot_at === services.snapshot_at &&
      /^\d{4}-\d{2}-\d{2}T/.test(report.snapshot_at) &&
      Number.isFinite(Date.parse(report.snapshot_at))
        ? isoDay(report.snapshot_at.slice(0, 10))
        : undefined;
    rows.push(['Source snapshot', current ?? 'Unverified']);
    const latest = current && isoDay(report.latest_reporting_date);
    rows.push(['Latest reporting date', latest || 'Unknown']);
    if (!current) notice = 'Could not verify a consistent snapshot. Check again before using these reports.';
    else if (latest && isoDay(selected) && latest !== selected)
      notice =
        selected > latest
          ? 'Your selected date is later than the latest reporting date.'
          : 'You are viewing an earlier reporting date.';
  } else if (services.reporting_backend === 'oracle') {
    rows.push([
      'Oracle',
      services.oracle === 'connected (python-oracledb thin mode)' ? 'Connected' : 'Unverified',
    ]);
  } else rows.push(['Reporting source', 'Unverified']);

  const profile = services.model_profile;
  const profileLabel =
    profile === 'lite'
      ? 'Lite'
      : profile === 'full'
        ? 'Full'
        : profile === 'search'
          ? 'Search'
          : profile === 'custom'
            ? 'Custom'
            : 'Unknown';
  rows.push(['Configured profile', profileLabel]);
  if (profile === 'search') rows.push(['Local language model', 'Disabled']);
  else if (access !== 'admin') rows.push(['Model checks', 'Admin only']);
  else {
    const data = fields(model);
    const probe = data.service === 'model' && data.model_profile === profile ? data : {};
    const qwen = profile === 'lite' ? 'qwen2.5:3b' : profile === 'full' ? 'qwen2.5:7b' : null;
    // The router check only lists available models. BGE actually embeds a test string.
    const listed = qwen && services.llm === qwen && probe.llm === 'online (' + qwen + ')';
    rows.push([
      qwen ? (profile === 'lite' ? 'Qwen 3B router' : 'Qwen 7B router') : 'Router',
      listed
        ? 'Installed'
        : probe.llm === 'configured model not installed'
          ? 'Missing'
          : probe.llm === 'offline'
            ? 'Offline'
            : 'Unverified',
    ]);
    rows.push([
      'Embeddings',
      services.embedding === 'bge-m3:latest' && probe.embedding === 'online (bge-m3:latest, dim=1024)'
        ? 'BGE-M3 responded'
        : probe.embedding === 'disabled'
          ? 'Disabled'
          : probe.embedding === 'offline'
            ? 'Offline'
            : 'Unverified',
    ]);
  }
  return { rows, notice };
}
