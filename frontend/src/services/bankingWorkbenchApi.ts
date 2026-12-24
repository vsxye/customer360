import type { ChartDisplayOptions, ChartType, DashboardId, WidgetConfig } from '../types/dashboard';

export type Session = {
  authenticated: boolean;
  auth_enabled: boolean;
  mode: string;
  user?: { id: string; name: string; roles: string[]; dashboard_ids: string[] };
  reporting_date?: string | null;
  expires_at?: number;
  idle_expires_at?: number;
};

function stringList(value: unknown) {
  return Array.isArray(value) && value.every((item) => typeof item === 'string');
}

// Validate both the status check and login. A development server must not
// open the staff UI, even when it reports an authenticated user.
export function isStaffSession(value: unknown): value is Session {
  if (!value || typeof value !== 'object') return false;
  const session = value as Partial<Session> & { demo_only?: unknown; demo_enabled?: unknown };
  if (
    session.auth_enabled !== true ||
    session.mode !== 'staff' ||
    typeof session.authenticated !== 'boolean' ||
    (session.demo_only !== undefined && session.demo_only !== false) ||
    (session.demo_enabled !== undefined && session.demo_enabled !== false)
  ) return false;
  if (!session.authenticated) return session.user == null;
  const { user, expires_at: absolute, idle_expires_at: idle } = session;
  const now = Date.now() / 1000;
  return !!user &&
    typeof user.id === 'string' && !!user.id.trim() &&
    typeof user.name === 'string' && !!user.name.trim() &&
    stringList(user.roles) && stringList(user.dashboard_ids) &&
    typeof absolute === 'number' && Number.isSafeInteger(absolute) && absolute > now &&
    typeof idle === 'number' && Number.isSafeInteger(idle) && idle > now && idle <= absolute;
}

type Cell = string | number | boolean | null;

export type Dataset = {
  id?: string;
  metric_id?: string;
  title: string;
  tool?: string;
  description?: string;
  scope?: string;
  as_of_date: string;
  source:
    | 'oracle-thin'
    | 'postgres-snapshot'
    | 'demo'
    | 'demo-reporting'
    | 'unavailable'
    | 'unsupported'
    | 'partial';
  snapshot_at?: string | null;
  imported_at?: string | null;
  snapshot_id?: string | null;
  scope_note?: string;
  rows: Record<string, Cell>[];
  row_limit?: number;
  primary_measure?: string | null;
  analysis_measure?: string | null;
  message?: string;
  view?: 'table' | 'line' | 'bar' | 'horizontal-bar' | 'stacked-bar' | 'combo' | 'donut';
  is_custom?: boolean;
  replace_previous?: boolean;
  view_prompt?: string;
};

export type UiAction = {
  type:
    | 'set_widget_color'
    | 'set_all_colors'
    | 'set_series_color'
    | 'set_palette'
    | 'set_gradient'
    | 'reset_colors'
    | 'set_chart_type'
    | 'set_chart_option'
    | 'set_widget_size'
    | 'rename_widget'
    | 'remove_widget'
    | 'clear_board'
    | 'switch_dashboard'
    | 'set_theme'
    | 'set_background'
    | 'set_dashboard_background'
    | 'set_accessibility'
    | 'set_pii_mask';
  scope?: 'all' | 'widgets' | 'latest';
  target_ids?: string[];
  target_hint?: string;
  target_kind?: 'widgets' | 'charts' | 'previous';
  source_type?: ChartType;
  color?: string;
  color_name?: string;
  palette?: string[];
  direction?: 'horizontal' | 'vertical' | 'diagonal';
  spread?: 'inside' | 'across';
  load_all?: boolean;
  series_index?: number;
  option?: keyof ChartDisplayOptions | 'excludeSeries' | 'reset';
  chart_type?: ChartType;
  size?: 'full' | 'half' | 'third';
  value?: string | boolean | number;
  key?: 'highContrast' | 'reducedMotion';
  dashboard_id?: string;
  label?: string;
};

export type Metric = { id: string; title: string; tool?: string; scope?: string; description?: string };

export type DashboardMetricsResponse = {
  dashboard_id?: string;
  scope?: string;
  scope_label?: string;
  metrics: Metric[];
};

export type Context = {
  cif: string;
  account_id: string;
  masked_account?: string;
  rm_id: string;
  branch_code: string;
  currency: string;
};
export type AgentSquad = {
  complexity: 'light' | 'medium' | 'heavy' | string;
  primary_agents: string[];
  backing_agents: string[];
  pairs?: { pair: string; agents: string[]; primary: string; backing: string[] }[];
  agent_count: number;
  servers?: string[];
};
export type Agent = {
  name: string;
  model: string;
  status: string;
  dashboard_id?: DashboardId;
  tools?: string[];
  language_model?: string | null;
  squad?: AgentSquad;
};
export type Choice = {
  label: string;
  prompt: string;
  dashboard_id?: DashboardId;
  account_id?: string;
  metric_id?: string;
};

export type EmailVerificationCheck = {
  name: string;
  status: 'pass' | 'warn' | 'fail';
  detail: string;
};

export type EmailVerification = {
  verdict: 'PASS' | 'WARN' | 'BLOCK';
  checks: EmailVerificationCheck[];
  issues?: string[];
  verified_by?: string;
  llm_reviewed?: boolean;
};

export type EmailWidgetOption = {
  id: string;
  title: string;
  source?: string;
  chart_type?: string;
  tool?: string;
  row_count?: number;
  as_of_date?: string;
  description?: string;
  rows?: Record<string, Cell>[];
};

export type EmailDraft = {
  report_id?: string;
  filename?: string;
  size_bytes?: number;
  download_url?: string;
  view_url?: string;
  subject: string;
  body: string;
  recipient?: string;
  cc?: string;
  cif?: string;
  needs_email?: boolean;
  delivery_mode?: string;
  smtp_configured?: boolean;
  stage?: string;
  widget_selection_required?: boolean;
  available_widgets?: EmailWidgetOption[];
  selected_widget_ids?: string[];
  tone?: 'executive' | 'concise' | 'formal' | 'friendly';
  prompt_context?: string;
  reports_included?: string[];
  drafted_by?: string;
  verification?: EmailVerification;
};

export type QueryResult = {
  audit_ref?: string;
  presentation: 'chat' | 'canvas' | 'confirm' | 'clarify';
  requery?: 'edit' | 'new' | null;
  context: Context;
  agent?: Agent;
  choices?: Choice[];
  account_selection?: 'one' | 'one_or_all' | null;
  demo: boolean;
  credit_assessment?: CreditAssessment | null;
  email_draft?: EmailDraft | null;
  widget_ids: string[];
  summary: string;
  mode?: string;
  used_fallback?: boolean;
  confidence?: number;
  datasets: Record<string, Dataset>;
  ui_actions?: UiAction[];
  custom_widgets?: Dataset[];
  as_of_date: string;
  trace: { node: string; status: string; detail: string }[];
};

// A valid staff session can still receive a stale or misrouted response.
// Do not render or persist a fixture returned by a mismatched server.
export function isStaffResult(result: QueryResult): boolean {
  return result.demo === false &&
    result.credit_assessment?.source_mode !== 'SYNTHETIC_DEMO' &&
    [...Object.values(result.datasets ?? {}), ...(result.custom_widgets ?? [])].every(
      (report) => report.source !== 'demo' && report.source !== 'demo-reporting',
    );
}

export type CreditAssessment = {
  focus?: 'credit' | 'risk';
  risk?: {
    scope: string;
    summary: string;
    checks: { label: string; state: 'unknown' | 'review' | 'observed'; detail: string }[];
  };
  status: string;
  source_mode: 'SYNTHETIC_DEMO' | 'HYPOTHETICAL' | 'LIVE_EVIDENCE' | 'LOCAL_SNAPSHOT' | 'UNAVAILABLE';
  policy_id: string;
  policy_version: string;
  policy_mode: string;
  currency: string;
  as_of_date: string;
  inputs: Record<string, number>;
  flags: string[];
  missing_fields?: string[];
  evidence: {
    source: string;
    records: number;
    as_of_date: string | null;
    verified: boolean;
    observations?: Record<string, Cell>[];
  }[];
  human_review_required: true;
  loan_approval: null;
  [key: string]: unknown;
};

export type CustomerSummaryResponse = {
  cust_no: string;
  as_of_date: string;
  source: string;
  profile: Record<string, Cell> | null;
  kpis?: {
    total_assets?: number | null;
    total_liabilities?: number | null;
    net_position?: number | null;
  };
  accounts?: Record<string, Cell>[];
  loans?: Record<string, Cell>[];
  delinquency?: Record<string, Cell>[];
  metrics?: {
    deposits_total?: number | null;
    loans_total?: number | null;
    net_position?: number | null;
    total_revenue?: number | null;
    interest_earned?: number | null;
    interest_paid?: number | null;
    fees_total?: number | null;
    net_interest?: number | null;
    inflow_ytd?: number | null;
    outflow_ytd?: number | null;
    net_cash_flow?: number | null;
    digital_ytd?: number | null;
    digital_txns?: number | null;
    products_count?: number;
    accounts_count?: number;
    loans_count?: number;
    delinquent_count?: number;
    tenure_years?: number | null;
    risk_rating?: string | null;
  };
  message?: string | null;
};

export const accessPurposes = {
  identity_verification: 'Identity verification',
  customer_service: 'Customer service',
  compliance: 'Compliance',
} as const;

export function canRevealProfile(
  session: {
    mode: string;
    authenticated: boolean;
    demo_only?: boolean;
    user?: { roles: string[] };
  },
  demo: boolean,
) {
  return (
    !demo &&
    !session.demo_only &&
    session.authenticated &&
    session.mode === 'staff' &&
    session.user?.roles?.includes('private_profile') === true
  );
}

type CustomerRef = { cif: string; date: string };
const overviewFields = [
  'business_segment',
  'cif_branch',
  'branch_name',
  'kyc_details',
  'credit_rating',
  'risk_rating',
  'cust_type',
  'rm_id_masked',
  'cif_creation_date',
  'age_years',
  'has_mobile',
  'has_home_phone',
  'has_email',
  'has_national_id',
  'has_passport',
] as const;

// Ignore unexpected contact fields, raw account rows and identity fields in
// a summary, including data returned by a server running an older version.
export function profileOverview(result: CustomerSummaryResponse, customer: CustomerRef) {
  if (String(result.cust_no) !== customer.cif || result.as_of_date !== customer.date)
    throw new Error('Profile scope mismatch');
  const row = result.profile;
  const profile = row ? Object.fromEntries(overviewFields.map((key) => [key, row[key]])) : null;
  if (profile?.rm_id_masked && !/^••••[a-z0-9-]{0,4}$/i.test(String(profile.rm_id_masked)))
    delete profile.rm_id_masked;
  if (
    profile?.kyc_details &&
    !/^(?:y|yes|verified|complete|completed|1|active|n|no|0|pending|expired|inactive|unverified|incomplete|review|rejected)$/i.test(
      String(profile.kyc_details),
    )
  )
    delete profile.kyc_details;
  const metrics: NonNullable<CustomerSummaryResponse['metrics']> = {};
  for (const key of [
    'deposits_total',
    'loans_total',
    'net_position',
    'total_revenue',
    'interest_earned',
    'interest_paid',
    'fees_total',
    'net_interest',
    'inflow_ytd',
    'outflow_ytd',
    'net_cash_flow',
    'digital_ytd',
    'digital_txns',
    'products_count',
    'accounts_count',
    'loans_count',
    'tenure_years',
  ] as const) {
    const value = result.metrics?.[key];
    if (typeof value === 'number' && Number.isFinite(value)) metrics[key] = value;
  }
  if (typeof result.metrics?.risk_rating === 'string') metrics.risk_rating = result.metrics.risk_rating;
  const reportSource = result.source === 'oracle-thin' || result.source === 'postgres-snapshot';
  return { profile, metrics, reportSource };
}

const privateFields = [
  'cust_name',
  'per_mobile_number',
  'per_e_mail',
  'hometelephone',
  'per_dt_of_birth',
  'per_national_id',
  'per_passport_no',
  'ppt_exp_date',
  'per_sex',
] as const;
export type PrivateProfile = {
  profile: Partial<Record<(typeof privateFields)[number], string>>;
  audit_ref: string;
};

export async function revealPrivateProfile(
  customer: CustomerRef,
  purpose: string,
  signal: AbortSignal,
): Promise<PrivateProfile> {
  signal.throwIfAborted();
  if (
    !Object.hasOwn(accessPurposes, purpose) ||
    /^demo-/i.test(customer.cif) ||
    !/^(?=.*[0-9])[A-Za-z0-9-]{1,64}$/.test(customer.cif)
  )
    throw new Error('Private details unavailable.');
  const result = await fetchJson<{ profile: Record<string, unknown>; audit_ref: string }>(
    '/customers/' + encodeURIComponent(customer.cif) + '/private-profile',
    {
      method: 'POST',
      mode: 'same-origin',
      credentials: 'same-origin',
      redirect: 'error',
      referrerPolicy: 'origin',
      body: JSON.stringify({ as_of_date: customer.date, purpose }),
      signal: AbortSignal.any([signal, AbortSignal.timeout(20000)]),
    },
  );
  signal.throwIfAborted();
  if (
    !result?.profile ||
    typeof result.profile !== 'object' ||
    Array.isArray(result.profile) ||
    typeof result.audit_ref !== 'string' ||
    !result.audit_ref.trim()
  )
    throw new Error('Private details unavailable.');
  const profile: PrivateProfile['profile'] = {};
  for (const key of privateFields) {
    const value = result.profile[key];
    if ((typeof value === 'string' && value.trim()) || typeof value === 'number')
      profile[key] = String(value);
  }
  return { profile, audit_ref: result.audit_ref };
}

export async function fetchJson<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch('/api' + path, {
    cache: 'no-store',
    ...options,
    mode: 'same-origin',
    credentials: 'same-origin',
    redirect: 'error',
    referrerPolicy: 'origin',
    headers: { Accept: 'application/json', 'Content-Type': 'application/json', ...options.headers },
    signal: options.signal
      ? AbortSignal.any([options.signal, AbortSignal.timeout(305000)])
      : AbortSignal.timeout(20000),
  });
  if (response.status === 401 && path !== '/auth/login') window.dispatchEvent(new Event('session-expired'));
  if (response.status === 413)
    throw new Error(
      path.startsWith('/conversations')
        ? 'This conversation is too large to save. Start a new conversation.'
        : 'This request is too large. Shorten your input and try again.',
    );
  if (!response.headers.get('content-type')?.includes('application/json')) {
    throw new Error('The banking service is unavailable.');
  }
  const result = await response.json();
  if (!response.ok) throw new Error(result.message ?? result.error ?? 'The request could not be completed.');
  const deadline = Number(response.headers.get('X-Session-Idle-Until'));
  if (Number.isSafeInteger(deadline) && deadline > 0 && typeof window !== 'undefined')
    window.dispatchEvent(new CustomEvent('session-idle-until', { detail: deadline }));
  return result as T;
}

export type StreamStage = {
  stage: 'thinking' | 'tool_call' | 'retrieved' | 'verifying';
  label: string;
  detail: string;
};

export async function streamAssistantQuery<T>(
  body: Record<string, unknown>,
  signal: AbortSignal,
  onStage: (stage: StreamStage) => void,
  onToken: (text: string) => void,
): Promise<T> {
  const response = await fetch('/api/assistant/stream', {
    method: 'POST',
    cache: 'no-store',
    mode: 'same-origin',
    credentials: 'same-origin',
    redirect: 'error',
    referrerPolicy: 'origin',
    headers: { Accept: 'text/event-stream', 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal: AbortSignal.any([signal, AbortSignal.timeout(305000)]),
  });
  if (response.status === 401) window.dispatchEvent(new Event('session-expired'));
  if (!response.ok || !response.headers.get('content-type')?.includes('text/event-stream') || !response.body) {
    return fetchJson<T>('/assistant/query', { method: 'POST', signal, body: JSON.stringify(body) });
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let finalPayload: T | null = null;
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let splitAt = buffer.indexOf('\n\n');
    while (splitAt !== -1) {
      const chunk = buffer.slice(0, splitAt);
      buffer = buffer.slice(splitAt + 2);
      for (const line of chunk.split('\n')) {
        if (!line.startsWith('data:')) continue;
        const raw = line.slice(5).trim();
        if (!raw) continue;
        const event = JSON.parse(raw) as
          | { type: 'stage'; stage: StreamStage['stage']; label: string; detail: string }
          | { type: 'token'; text: string }
          | { type: 'done'; payload: T }
          | { type: 'error'; message?: string };
        if (event.type === 'stage') {
          onStage({ stage: event.stage, label: event.label, detail: event.detail });
        } else if (event.type === 'token') {
          onToken(event.text);
        } else if (event.type === 'done') {
          finalPayload = event.payload;
        } else if (event.type === 'error') {
          throw new Error(event.message || 'The request could not be completed.');
        }
      }
      splitAt = buffer.indexOf('\n\n');
    }
  }
  if (finalPayload === null) throw new Error('The response stream ended unexpectedly.');
  return finalPayload;
}

const NUMBER = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 2 });

export function formatValue(value?: Cell) {
  return value === null || value === undefined
    ? '—'
    : typeof value === 'number'
      ? NUMBER.format(value)
      : typeof value === 'string'
        ? value.replace(/T00:00:00$/, '')
        : String(value);
}

export function formatCompact(value?: number | null, signed = false): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—';
  const sign = signed && value > 0 ? '+' : value < 0 ? '-' : '';
  const abs = Math.abs(value);
  if (abs >= 1_000_000_000) return `${sign}${(abs / 1_000_000_000).toFixed(2)}B`;
  if (abs >= 1_000_000) return `${sign}${(abs / 1_000_000).toFixed(2)}M`;
  if (abs >= 1_000) return `${sign}${(abs / 1_000).toFixed(1)}K`;
  return `${sign}${abs.toFixed(abs % 1 === 0 ? 0 : 1)}`;
}

const labels: Record<string, string> = {
  acc_current_bal_acy: 'Balance (ACY)',
  acc_current_bal_lcy: 'Balance (LCY)',
  account_no: 'Account',
  account_ref: 'Account',
  cif_acc_num: 'Account',
  lon_acc_no: 'Loan account',
  account_status: 'Status',
  open_date: 'Opened',
  exec_date: 'Reporting date',
  month_start: 'Month',
  calendar_date: 'Date',
  cal_month: 'Month',
  cal_year: 'Year',
  branch_name: 'Branch',
  rm_name: 'Relationship manager',
  rm_id_masked: 'RM ID',
  relationship_mngr: 'Relationship manager',
  principal_arr: 'Principal arrears',
  interest_arr: 'Interest arrears',
  total_arr: 'Total arrears',
  od_days: 'Days overdue',
  no_of_missed_schdl: 'Missed payments',
  acc_type: 'Account type',
  cif_branch: 'Home branch',
  cif_creation_date: 'Customer since',
  cust_type: 'Customer type',
  per_sex: 'Recorded sex',
  kyc_details: 'KYC status',
  ccy_code: 'Currency',
  transfer_ccy: 'Transfer currency',
  transfer_amt: 'Transfer amount',
  txn_ref_no: 'Transaction reference',
  txn_branch: 'Transaction branch',
  debit_ac_no: 'Debit account',
  amount_paid: 'Repayments',
  credit_interest_snapshot_lcy: 'Interest earned (LCY)',
  debit_interest_snapshot_lcy: 'Interest paid (LCY)',
  score_assessed_on: 'Score date',
};

export function humanize(key: string) {
  if (Object.hasOwn(labels, key)) return labels[key];
  const label = key
    .replace(/[_-]+/g, ' ')
    .replace(/\b(lcy|acy)\b/gi, (unit) => '(' + unit.toUpperCase() + ')')
    .replace(/\b(pct|percent)\b/gi, '%')
    .replace(/\b(npl|rm|gl|nim|hni|mwk|cif|kyc|id)\b/gi, (abbreviation) => abbreviation.toUpperCase());
  return label.slice(0, 1).toUpperCase() + label.slice(1);
}

// API serializers and JSONB can reorder keys. Presentation must not depend on wire order.
const timeFields = [
  'month_start',
  'period',
  'report_date',
  'exec_date',
  'transaction_date',
  'calendar_date',
  'cal_month',
  'month',
];
const dimensions = [
  ...timeFields,
  'branch_name',
  'rm_name',
  'business_segment',
  'product',
  'category',
  'metric',
  'access_channel',
  'account_status',
  'account_no',
  'account_ref',
  'currency',
];
const leading = [
  'account_no',
  'account_ref',
  'cif_acc_num',
  'lon_acc_no',
  'product',
  'cal_year',
  'year',
  ...timeFields,
  'branch_name',
  'rm_name',
  'business_segment',
  'category',
  'metric',
  'access_channel',
  'currency',
  'acc_current_bal_acy',
  'acc_current_bal_lcy',
  'total_outstanding',
  'account_status',
];
export function reportColumns(rows: Dataset['rows']) {
  const columns = new Set(rows.flatMap((row) => Object.keys(row)));
  return [...leading.filter((key) => columns.delete(key)), ...columns];
}
export function formatCell(key: string, value: Cell) {
  if (/^(?:cal_)?year$/.test(key) && typeof value === 'number') return String(value);
  return formatValue(value);
}

export function chartPalette(dark = false, monochrome = false): string[] {
  if (monochrome)
    return dark
      ? ['#fafafa', '#a1a1aa', '#71717a', '#52525b', '#d4d4d8', '#3f3f46']
      : ['#09090b', '#52525b', '#71717a', '#a1a1aa', '#27272a', '#d4d4d8'];
  return dark
    ? ['#5ed4c3', '#ff9764', '#9daafa', '#e9cb62', '#f2a3c6', '#b3cfd1']
    : ['#08776d', '#d95b20', '#4b5db2', '#a8760d', '#a83d69', '#49666a'];
}

function periodKey(row: Dataset['rows'][number], field: string) {
  if (field === 'cal_month' || field === 'month') {
    return [row.cal_year ?? row.year, String(row[field]).padStart(2, '0')].filter(Boolean).join('-');
  }
  return formatValue(row[field]);
}

function periodLabel(raw: string, monthly: boolean, oneYear: boolean) {
  const match = /^(\d{4})-(\d\d)(?:-(\d\d))?$/.exec(raw);
  if (!match) return raw;
  const [, year, month, day] = match;
  const monthName = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][
    Number(month) - 1
  ];
  if (!monthName) return raw;
  return [!monthly && day ? String(Number(day)) : null, monthName, !oneYear ? year.slice(2) : null]
    .filter(Boolean)
    .join(' ');
}

function tintVariant(hex: string, step: number): string {
  if (!/^#[0-9a-fA-F]{6}$/.test(hex) || step === 0) return hex;
  const r = parseInt(hex.slice(1, 3), 16);
  const g = parseInt(hex.slice(3, 5), 16);
  const b = parseInt(hex.slice(5, 7), 16);
  const mix = Math.min(0.6, step * 0.24);
  const nr = Math.round(r + (255 - r) * mix);
  const ng = Math.round(g + (255 - g) * mix);
  const nb = Math.round(b + (255 - b) * mix);
  return `#${nr.toString(16).padStart(2, '0')}${ng.toString(16).padStart(2, '0')}${nb.toString(16).padStart(2, '0')}`;
}

const unitKind = (col: string) =>
  /pct|ratio|share|percent/i.test(col)
    ? 'percent'
    : /count|accounts|customers|rank|transactions|loans_financed|no_of_missed|npl_loans/i.test(col)
      ? 'count'
      : /days/.test(col)
        ? 'days'
        : 'value';
const unitOf = (row: Dataset['rows'][number]) => row.currency ?? row.unit ?? row.transfer_ccy ?? row.ccy_code;

// Use one source of truth for the editor and renderer. A chosen measure
// must meet the same unit and identifier rules as an automatically selected one.
export function chartFields(dataset: Dataset, columns: string[]) {
  const rows = dataset.rows;
  const categories = [...new Set([...dimensions, ...columns])].filter(
    (column) =>
      columns.includes(column) &&
      rows.some((row) => row[column] != null) &&
      (dimensions.includes(column) ||
        rows.every((row) => row[column] == null || typeof row[column] === 'string')),
  );
  const numbers = columns.filter(
    (column) =>
      !categories.includes(column) &&
      !/(?:^id|_id|_code|_rank|^(?:cal_)?year|^(?:cal_)?month|^cif|account_no|cust_no|_acc_num|_ac_no|_acc_no|_ref_no)$/i.test(
        column,
      ) &&
      rows.every((row) => row[column] == null || Number.isFinite(row[column])) &&
      rows.some((row) => Number.isFinite(row[column])),
  );
  const units = new Set(rows.map(unitOf).filter(Boolean));
  const mixed = units.size > 1 || (units.size === 1 && rows.some((row) => !unitOf(row)));
  const blocked = numbers.filter(
    (column) => mixed && unitKind(column) === 'value' && !column.endsWith('_lcy'),
  );
  return { categories, numbers, blocked, units };
}

export function makeChart(
  id: string,
  dataset: Dataset,
  columns: string[],
  options?: {
    dark?: boolean;
    monochrome?: boolean;
    colorOverride?: string;
    gradient?: string[];
    gradientDirection?: 'horizontal' | 'vertical' | 'diagonal';
    gradientSpread?: 'inside' | 'across';
    seriesColors?: Record<number, string>;
    chartTypeOverride?: ChartType;
    displayOptions?: ChartDisplayOptions;
  },
): WidgetConfig | null {
  if (!dataset.rows.length || dataset.rows.length > 60) return null;
  if (id === 'c360-profile') return null;
  const disp = options?.displayOptions;
  const { categories, numbers, blocked, units } = chartFields(dataset, columns);
  const key = disp?.category && categories.includes(disp.category) ? disp.category : categories[0];
  const temporal = !!key && timeFields.includes(key);
  const single = dataset.rows.length === 1;
  if ((!key && !single) || !numbers.length) return null;
  const preferred =
    dataset.primary_measure ??
    (
      {
        'c360-accounts': 'acc_current_bal_lcy',
        'c360-loan-position': 'total_outstanding',
        'c360-txn-volume': 'inflow',
        'c360-last-30': 'inflow',
        'c360-net-position': 'net_position',
        'c360-credit-utilisation': 'utilisation_percent',
        'crd-arrears-branch': 'total_arrears',
        'crd-loans-branch': 'financed_amount',
        'rm-all-performance': 'deposit_balance_lcy',
        'ceo-npl-segment': 'npl_pct',
        'crd-npl-branch': 'npl_pct',
        'ceo-cost-income': 'cost_to_income_pct',
        'cfo-branch-profit': 'net_result_lcy',
        'cfo-mtd-pnl': 'daily_change_lcy',
        'mkt-deposit-mix': 'balance_lcy',
        'agb-top-inflow': 'credit_inflow_lcy',
        'agb-branch-deposits': 'deposit_balance_lcy',
      } as Record<string, string>
    )[id];
  const explicitMeasure = disp?.measure && numbers.includes(disp.measure) ? disp.measure : undefined;
  const primary = explicitMeasure ?? (numbers.includes(preferred) ? preferred : numbers[0]);
  if (blocked.includes(primary)) return null;
  const sameUnit = unitKind(primary);
  let measures = explicitMeasure
    ? [explicitMeasure]
    : [
        primary,
        ...numbers.filter(
          (col) =>
            col !== primary &&
            unitKind(col) === sameUnit &&
            primary.endsWith('_lcy') === col.endsWith('_lcy'),
        ),
      ].slice(0, 4);
  if (disp?.onlySeries) {
    const q = disp.onlySeries.toLowerCase();
    const focused = measures.filter(
      (col) => col.toLowerCase().includes(q) || humanize(col).toLowerCase().includes(q),
    );
    if (focused.length) measures = focused;
  }
  if (disp?.excludeSeries?.length) {
    const excl = disp.excludeSeries.map((s) => s.toLowerCase());
    const remaining = measures.filter(
      (col) => !excl.some((ex) => col.toLowerCase().includes(ex) || humanize(col).toLowerCase().includes(ex)),
    );
    if (remaining.length) measures = remaining;
  }
  measures = measures.slice(0, 3);

  let workingRows = [...dataset.rows];
  if (temporal && !dataset.is_custom && !disp?.topN && (!disp?.sortOrder || disp.sortOrder === 'none')) {
    workingRows.sort((a, b) => periodKey(a, key!).localeCompare(periodKey(b, key!)));
  }
  if (!single && disp?.sortOrder && disp.sortOrder !== 'none') {
    const sortCol = measures[0];
    if (disp.sortOrder === 'alpha' && key) {
      workingRows.sort((a, b) => formatValue(a[key]).localeCompare(formatValue(b[key])));
    } else if (sortCol) {
      workingRows.sort((a, b) => {
        const va = a[sortCol];
        const vb = b[sortCol];
        if (typeof va !== 'number') return typeof vb === 'number' ? 1 : 0;
        if (typeof vb !== 'number') return -1;
        return disp.sortOrder === 'asc' ? va - vb : vb - va;
      });
    }
  }
  if (!single && disp?.topN && disp.topN > 0) {
    workingRows = workingRows.slice(0, disp.topN);
  }

  const dates = temporal ? workingRows.map((row) => periodKey(row, key!)) : [];
  const oneYear = new Set(dates.map((day) => day.slice(0, 4))).size === 1;
  const monthly =
    key === 'month_start' ||
    key === 'cal_month' ||
    key === 'month' ||
    new Set(dates.map((day) => day.slice(0, 7))).size === dates.length;
  const extra = ['category', 'cif_acc_num', 'access_channel', 'lon_acc_no', 'debit_ac_no'].filter(
    (field) => field !== key && new Set(workingRows.map((row) => row[field])).size > 1,
  );
  const labels = single
    ? measures.map(humanize)
    : workingRows.map((row, index) => {
        const label = temporal ? periodLabel(dates[index], monthly, oneYear) : formatValue(row[key!]);
        const details = [label];
        if (units.size > 1 && key !== 'currency') details.push(formatValue(unitOf(row)));
        if (temporal) details.push(...extra.map((field) => formatValue(row[field])));
        return details.join(' · ');
      });

  const inferredType: ChartType = single
    ? 'bar'
    : dataset.view === 'donut' && workingRows.every((row) => Number(row[primary] ?? 0) >= 0)
      ? 'donut'
      : dataset.view === 'horizontal-bar' ||
          dataset.view === 'stacked-bar' ||
          dataset.view === 'combo' ||
          dataset.view === 'line' ||
          dataset.view === 'bar'
        ? dataset.view
        : temporal && !extra.length && new Set(dates).size === dates.length && !dataset.view
          ? 'line'
          : 'bar';

  const chartType: ChartType =
    options?.chartTypeOverride && options.chartTypeOverride !== 'table'
      ? options.chartTypeOverride
      : inferredType;

  if (chartType === 'donut') {
    const values = single
      ? measures.map((col) => workingRows[0][col])
      : workingRows.map((row) => row[measures[0]]);
    // Pie chart libraries can draw equal slices for all-zero data or hide negatives.
    if (values.some((v) => typeof v !== 'number' || v < 0) || values.every((v) => v === 0)) return null;
  }

  const palette = chartPalette(options?.dark, options?.monochrome);
  const resolveSeriesColor = (idx: number) => {
    if (options?.seriesColors?.[idx]) return options.seriesColors[idx];
    if (options?.colorOverride) return tintVariant(options.colorOverride, idx);
    return palette[idx % palette.length];
  };

  const currency =
    sameUnit === 'value' && !primary.endsWith('_lcy') && units.size === 1 ? String([...units][0]) : '';
  const series = single
    ? [
        {
          name: dataset.title,
          data: measures.map((col) => Number(workingRows[0][col] ?? NaN)),
          color: resolveSeriesColor(0),
          type: (chartType === 'line' ? 'line' : 'bar') as 'bar' | 'line',
        },
      ]
    : (chartType === 'donut' ? [measures[0] ?? primary] : measures).map((col, index) => ({
        name: humanize(col) + (currency ? ' (' + currency + ')' : ''),
        data: workingRows.map((row) => Number(row[col] ?? NaN)),
        color: resolveSeriesColor(index),
        type: (chartType === 'line' ||
        (chartType === 'combo' && index === measures.length - 1 && measures.length > 1)
          ? 'line'
          : 'bar') as 'bar' | 'line',
      }));

  return {
    id,
    monochrome: options?.monochrome,
    title: dataset.title,
    chartType,
    labels,
    series,
    colorOverride: options?.colorOverride,
    gradient: options?.gradient,
    gradientDirection: options?.gradientDirection,
    gradientSpread: options?.gradientSpread,
    seriesColors: options?.seriesColors,
    displayOptions: disp,
    valueUnit:
      unitKind(primary) === 'percent' ? '%' : primary.endsWith('_lcy') ? 'LCY' : currency || undefined,
  };
}
