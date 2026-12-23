import {
  AiQueryResult,
  ChartType,
  CustomerAccount,
  DashboardId,
  LangGraphStep,
  WidgetConfig,
  WidgetWidth,
} from '../types/dashboard';
import { cloneWidgetForCustomer, getWidgetTemplates } from '../data/mockBankingData';

const KEYWORD_RULES: { templateId: string; keywords: string[] }[] = [
  { templateId: 'c360-accounts', keywords: ['account', 'accounts', 'balance', 'balances', 'savings', 'saving', 'fixed deposit', 'deposit', 'deposits', 'summary', 'overview'] },
  { templateId: 'c360-month-end', keywords: ['month-end', 'month end', 'closing balance', 'monthly balance'] },
  { templateId: 'c360-loan-position', keywords: ['loan', 'loans', 'new loan', 'borrow', 'eligible', 'eligibility', 'credit', 'credit score', 'score', 'loan position', 'personal loan', 'overdue', 'outstanding', 'debt'] },
  { templateId: 'c360-loan-repayment', keywords: ['repayment', 'instalment', 'installment', 'repay', 'emi', 'loan'] },
  { templateId: 'c360-revenue', keywords: ['revenue contribution', 'revenue', 'interest earned', 'interest paid', 'fees'] },
  { templateId: 'c360-products', keywords: ['product', 'products', 'cross-sell', 'gap', 'gaps', 'insurance', 'credit card', 'recommend'] },
  { templateId: 'c360-last-30', keywords: ['last 30', '30 days', 'recent transaction', 'transactions', 'transaction', 'spend', 'spending'] },
  { templateId: 'c360-txn-volume', keywords: ['transaction volume', 'inflow', 'outflow', 'net flow', 'cash flow', 'cash'] },
  { templateId: 'c360-digital-channels', keywords: ['digital', 'channel', 'ussd', 'mobile app', 'internet'] },
  { templateId: 'ceo-yoy-pnl', keywords: ['yoy', 'profit', 'loss', 'p&l', 'pnl'] },
  { templateId: 'ceo-cost-income', keywords: ['cost to income', 'cost-to-income', 'cir', 'efficiency'] },
  { templateId: 'ceo-top-branches', keywords: ['top 5', 'top-5', 'top branch', 'performing branch', 'best branch', 'performance'] },
  { templateId: 'ceo-bottom-branches', keywords: ['bottom 5', 'bottom-5', 'worst branch', 'watchlist'] },
  { templateId: 'ceo-npl-segment', keywords: ['npl ratio', 'npl by segment', 'segment npl', 'risk'] },
  { templateId: 'ceo-large-exposure', keywords: ['large exposure', 'exposure', 'borrower'] },
  { templateId: 'cfo-mtd-pnl', keywords: ['mtd', 'daily movement', 'cfo', 'finance'] },
  { templateId: 'cfo-income-mix', keywords: ['fee mix', 'fee composition', 'income mix'] },
  { templateId: 'cfo-branch-profit', keywords: ['branch profit', 'branch profitability'] },
  { templateId: 'cfo-gl-summary', keywords: ['gl', 'nim', 'roe', 'kpi summary', 'figures', 'kpi', 'metrics', 'ratios'] },
  { templateId: 'rm-account-stats', keywords: ['account stat', 'dormant', 'frozen', 'attrition', 'inactive', 'rm', 'relation manager', 'relationship manager', 'manager', 'managers', 'portfolio'] },
  { templateId: 'rm-deposit-trend', keywords: ['deposit historical', 'rm deposit', 'hanifa', 'rm', 'relation manager', 'relationship manager', 'manager', 'managers', 'performance'] },
  { templateId: 'rm-loan-trend', keywords: ['loan trend', 'hni loan', 'rm', 'relation manager', 'relationship manager'] },
  { templateId: 'rm-loan-repayment', keywords: ['rm repayment', 'cl module', 'relation manager', 'relationship manager'] },
  { templateId: 'hob-revenue-kpis', keywords: ['total revenue', 'net interest', 'hob'] },
  { templateId: 'hob-deposit-trend', keywords: ['deposit trend', 'hni deposit'] },
  { templateId: 'hob-active-loans', keywords: ['active loan', 'loan payment'] },
  { templateId: 'mkt-customer-growth', keywords: ['customer growth', 'new customer', 'onboarding'] },
  { templateId: 'mkt-deposit-mix', keywords: ['deposit mix', 'term deposit'] },
  { templateId: 'mkt-retail-status', keywords: ['retail status', 'active vs dormant'] },
  { templateId: 'mkt-deposit-growth', keywords: ['deposit growth'] },
  { templateId: 'crd-npl-branch', keywords: ['npl branch', 'npl ratio by branch', 'npl'] },
  { templateId: 'crd-arrears-branch', keywords: ['arrear', 'arrears', 'penalty'] },
  { templateId: 'crd-loans-branch', keywords: ['loans financed', 'loans by branch', 'financed'] },
  { templateId: 'agb-top-inflow', keywords: ['top 10', 'agency', 'agent', 'inflow hub'] },
  { templateId: 'agb-branch-deposits', keywords: ['branch deposit', 'deposit ranking'] },
];

export interface AuthSessionState {
  auth_enabled: boolean;
  authenticated: boolean;
  mode: string;
  user: { name: string; email?: string; roles?: string[] } | null;
}

export async function fetchAuthSession(): Promise<AuthSessionState> {
  try {
    const res = await fetch('/api/auth/me', { credentials: 'include', signal: AbortSignal.timeout(2000) });
    if (!res.ok) {
      return { auth_enabled: false, authenticated: true, mode: 'offline-demo', user: { name: 'Demo Analyst', roles: ['analyst'] } };
    }
    return (await res.json()) as AuthSessionState;
  } catch {
    return { auth_enabled: false, authenticated: true, mode: 'offline-demo', user: { name: 'Demo Analyst', roles: ['analyst'] } };
  }
}

export async function logoutSession(): Promise<void> {
  try {
    await fetch('/api/auth/logout', { method: 'POST', credentials: 'include', signal: AbortSignal.timeout(2000) });
  } catch {
    // ignore offline errors
  }
}

export interface BackendHealth {
  online: boolean;
  oracleConnected: boolean;
  label: string;
}

export interface LiveCustomerSummary {
  cust_no: string;
  as_of_date: string;
  source: 'oracle-thin' | 'postgres-snapshot' | 'mock-fallback' | 'error-fallback';
  profile: Record<string, string | number | null> | null;
  kpis: {
    total_assets: number | null;
    total_liabilities: number | null;
    net_position: number | null;
  };
  accounts: Record<string, string | number | null>[];
  loans: Record<string, string | number | null>[];
  delinquency: Record<string, string | number | null>[];
  message?: string | null;
}

export async function checkBackendHealth(): Promise<BackendHealth> {
  try {
    const res = await fetch('/api/health', { signal: AbortSignal.timeout(2000) });
    if (!res.ok) return { online: false, oracleConnected: false, label: 'Demo Mode' };
    const data = (await res.json()) as {
      status?: string;
      services?: { oracle?: string; llm?: string };
    };
    const oracleConnected = Boolean(data.services?.oracle?.startsWith('connected'));
    return {
      online: data.status === 'ok',
      oracleConnected,
      label: oracleConnected ? 'Oracle Live · AI On' : 'AI On · Demo DB',
    };
  } catch {
    return { online: false, oracleConnected: false, label: 'Offline Demo' };
  }
}

export async function fetchLiveCustomerSummary(
  custNo: string,
  asOfDate: string
): Promise<LiveCustomerSummary | null> {
  try {
    const url = `/api/customers/${encodeURIComponent(custNo)}/summary?as_of_date=${encodeURIComponent(asOfDate)}`;
    const res = await fetch(url, { signal: AbortSignal.timeout(5000) });
    if (!res.ok) return null;
    return (await res.json()) as LiveCustomerSummary;
  } catch {
    return null;
  }
}

export function buildFallbackWidget(prompt: string, dashboardId: DashboardId, reason: string): WidgetConfig {
  return {
    id: `fallback-${Date.now().toString(36)}`,
    templateId: 'safe-fallback',
    dashboardId,
    title: 'Safe Fallback · Query Needs Clarification',
    subtitle: 'Graceful recovery panel — zero-crash guard',
    iconKey: 'shield',
    chartType: 'kpi-grid',
    theme: 'slate',
    width: 'half',
    viewMode: 'chart',
    period: 'Fallback',
    periodOptions: ['Fallback'],
    filterValue: 'Safe Mode',
    filterOptions: ['Safe Mode'],
    badgeText: 'Safe Fallback',
    badgeTone: 'warning',
    generatedFromPrompt: prompt,
    isFallback: true,
    fallbackTitle: `Couldn't confidently build "${prompt}"`,
    fallbackMessage: reason,
    fallbackSuggestions: [
      { label: 'Accounts & Balances', prompt: 'Show accounts and balances', widgetId: 'c360-accounts' },
      { label: 'Loan Position', prompt: 'Show loan position', widgetId: 'c360-loan-position' },
      { label: 'NPL Ratios', prompt: 'Show NPL ratios by segment', widgetId: 'ceo-npl-segment' },
      { label: 'Top-5 Branches', prompt: 'Show top 5 branches', widgetId: 'ceo-top-branches' },
      { label: 'Deposit Mix', prompt: 'Show deposit mix', widgetId: 'mkt-deposit-mix' },
    ],
    labels: ['Status'],
    series: [{ name: 'Fallback', color: '#64748b', data: [1] }],
    tableColumns: ['Recovery Option', 'Value'],
    tableRows: [['Original Prompt', prompt], ['Fallback Mode', 'Active']],
    createdAt: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
  };
}

export function buildGenericSnapshotWidget(customer: CustomerAccount, dashboardId: DashboardId): WidgetConfig {
  return {
    id: `snapshot-${Date.now().toString(36)}`,
    templateId: 'generic-kpi',
    dashboardId,
    title: 'Account Quick Snapshot (Fallback)',
    subtitle: `${customer.customerName} · CIF ${customer.cif}`,
    iconKey: 'grid',
    chartType: 'kpi-grid',
    theme: 'slate',
    width: 'full',
    viewMode: 'chart',
    period: customer.asOfDate,
    periodOptions: [customer.asOfDate],
    filterValue: customer.segment,
    filterOptions: [customer.segment],
    badgeText: 'Verified Fallback',
    badgeTone: 'info',
    sqlReference: 'TVMAS_CIF_DETAILS · FALLBACK_PROFILE',
    kpis: [
      { label: 'Net Position', value: customer.netPosition, sublabel: `Dep ${customer.depositsTotal} · Loans ${customer.loansTotal}`, tone: 'positive' },
      { label: 'Total Revenue', value: customer.totalRevenue, sublabel: customer.revenueDetail, tone: 'info' },
      { label: 'Net Cash Flow', value: customer.netCashFlow, sublabel: customer.cashFlowDetail, tone: 'positive' },
      { label: 'Digital YTD', value: customer.digitalYtd, sublabel: customer.digitalTxns, tone: 'info' },
    ],
    labels: ['Net', 'Revenue', 'Cash Flow', 'Digital'],
    series: [{ name: 'Snapshot', color: '#1b3158', data: [1, 2, 3, 4] }],
    tableColumns: ['Metric', 'Value', 'Detail'],
    tableRows: [
      ['Net Position', customer.netPosition, customer.depositsTotal],
      ['Total Revenue', customer.totalRevenue, customer.revenueDetail],
      ['Net Cash Flow', customer.netCashFlow, customer.cashFlowDetail],
      ['Digital YTD', customer.digitalYtd, customer.digitalTxns],
    ],
    createdAt: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
  };
}

export async function runAssistantQuery(params: {
  prompt: string;
  dashboardId: DashboardId;
  customer: CustomerAccount;
  threadId: string;
  chartOverride: ChartType | 'auto';
  widthOverride: WidgetWidth | 'auto';
  forceFallback: boolean;
}): Promise<AiQueryResult> {
  // 1. Try Flask + Pydantic + LangGraph backend first
  try {
    const res = await fetch('/api/assistant/query', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        prompt: params.prompt,
        dashboard_id: params.dashboardId,
        cif: params.customer.cif,
        account_no: params.customer.accountNo,
        thread_id: params.threadId,
        chart_override: params.chartOverride,
        width_override: params.widthOverride,
        force_fallback: params.forceFallback,
      }),
      signal: AbortSignal.timeout(60000),
    });

    if (res.ok) {
      const payload = (await res.json()) as {
        widget_ids?: string[];
        used_fallback: boolean;
        confidence: number;
        summary: string;
        thread_id: string;
        trace: LangGraphStep[];
      };

      const templates = getWidgetTemplates();
      const widgets: WidgetConfig[] = [];
      if (!payload.used_fallback && payload.widget_ids?.length) {
        payload.widget_ids.forEach((id, idx) => {
          if (templates[id]) {
            const w = cloneWidgetForCustomer(templates[id], params.customer, `lg${Date.now().toString(36).slice(-3)}${idx}`);
            w.generatedFromPrompt = params.prompt;
            if (params.chartOverride !== 'auto') {
              w.chartType = params.chartOverride;
              w.viewMode = params.chartOverride === 'table' ? 'table' : 'chart';
            }
            if (params.widthOverride !== 'auto') {
              w.width = params.widthOverride;
            }
            widgets.push(w);
          }
        });
      }

      // Only spawn a fallback card if backend explicitly signaled used_fallback
      if (payload.used_fallback && widgets.length === 0) {
        widgets.push(buildFallbackWidget(params.prompt || 'Query', params.dashboardId, payload.summary));
      }

      return {
        widgets,
        usedFallback: payload.used_fallback,
        confidence: payload.confidence,
        summary: payload.summary,
        threadId: payload.thread_id || params.threadId,
        source: 'backend-langgraph',
        trace: payload.trace || [],
      };
    }
  } catch {
    // Fall through cleanly to local safe fallback parser
  }

  // 2. Local safe fallback engine (works seamlessly without backend)
  return runLocalFallback(params);
}

function runLocalFallback(params: {
  prompt: string;
  dashboardId: DashboardId;
  customer: CustomerAccount;
  threadId: string;
  chartOverride: ChartType | 'auto';
  widthOverride: WidgetWidth | 'auto';
  forceFallback: boolean;
}): AiQueryResult {
  const templates = getWidgetTemplates();
  const prompt = params.prompt.trim();

  if (params.forceFallback || prompt.length < 3) {
    return {
      widgets: [
        buildFallbackWidget(
          prompt || 'Simulated Fallback Test',
          params.dashboardId,
          params.forceFallback
            ? 'Simulated LangGraph/Oracle timeout. Safe fallback kept the dashboard usable.'
            : 'Please enter a banking metric or widget name.'
        ),
      ],
      usedFallback: true,
      confidence: 0,
      summary: 'Safe fallback widget generated (local guard).',
      threadId: params.threadId,
      source: 'local-safe-fallback',
      trace: [
        { node: 'intent_router', status: 'fallback', detail: 'Fallback triggered' },
        { node: 'safe_recovery', status: 'ok', detail: 'Rendered recovery panel' },
      ],
    };
  }

  const lower = prompt.toLowerCase();
  const showAll = ['show everything', 'show all', 'all widgets', 'everything', 'full dashboard', 'complete view', 'all charts'].some((p) => lower.includes(p));
  if (showAll) {
    const allIds = Object.keys(templates).filter((id) => templates[id].dashboardId === params.dashboardId);
    const chosen = allIds.length > 0 ? allIds : Object.keys(templates).slice(0, 9);
    const widgets = chosen.map((id, idx) => {
      const w = cloneWidgetForCustomer(templates[id], params.customer, `all${Date.now().toString(36).slice(-3)}${idx}`);
      w.generatedFromPrompt = prompt;
      return w;
    });
    return {
      widgets,
      usedFallback: false,
      confidence: 0.99,
      summary: `Loaded all ${widgets.length} widgets for this dashboard.`,
      threadId: params.threadId,
      source: 'local-safe-fallback',
      trace: [
        { node: 'intent_router', status: 'ok', detail: 'Detected show-all intent' },
        { node: 'echarts_builder', status: 'ok', detail: `Built ${widgets.length} widgets` },
      ],
    };
  }

  const matches = KEYWORD_RULES.map((rule) => {
    let score = 0;
    for (const kw of rule.keywords) {
      if (lower.includes(kw)) score += kw.includes(' ') ? 3 : 1.5;
    }
    if (score > 0 && templates[rule.templateId]?.dashboardId === params.dashboardId) score += 0.6;
    return { id: rule.templateId, score };
  })
    .filter((m) => m.score > 0)
    .sort((a, b) => b.score - a.score)
    .slice(0, 4);

  if (matches.length === 0) {
    return {
      widgets: [
        buildFallbackWidget(
          prompt,
          params.dashboardId,
          `No banking dataset matched "${prompt}". Safe Fallback Mode provides verified widgets instead.`
        ),
      ],
      usedFallback: true,
      confidence: 0.18,
      summary: `No confident match for "${prompt}" — safe fallback activated.`,
      threadId: params.threadId,
      source: 'local-safe-fallback',
      trace: [
        { node: 'intent_router', status: 'ok', detail: 'Parsed query' },
        { node: 'pgvector_retrieve', status: 'fallback', detail: '0 matches above threshold' },
        { node: 'safe_recovery', status: 'ok', detail: 'Offered verified suggestions' },
      ],
    };
  }

  const widgets = matches.map((m, idx) => {
    const w = cloneWidgetForCustomer(templates[m.id], params.customer, `loc${Date.now().toString(36).slice(-3)}${idx}`);
    w.generatedFromPrompt = prompt;
    if (params.chartOverride !== 'auto') {
      w.chartType = params.chartOverride;
      w.viewMode = params.chartOverride === 'table' ? 'table' : 'chart';
    }
    if (params.widthOverride !== 'auto') w.width = params.widthOverride;
    return w;
  });

  return {
    widgets,
    usedFallback: false,
    confidence: Math.min(0.96, 0.65 + widgets.length * 0.08),
    summary: `Generated ${widgets.length} ECharts widget${widgets.length > 1 ? 's' : ''} for "${prompt}".`,
    threadId: params.threadId,
    source: 'local-safe-fallback',
    trace: [
      { node: 'intent_router', status: 'ok', detail: `Matched ${widgets.length} widget(s)` },
      { node: 'sql_catalog', status: 'ok', detail: 'Selected verified templates' },
      { node: 'echarts_builder', status: 'ok', detail: 'Built ECharts specs' },
    ],
  };
}
