export type DashboardId =
  | 'customer-360'
  | 'ceo'
  | 'cfo'
  | 'rm'
  | 'head-of-business'
  | 'marketing'
  | 'credit'
  | 'agency-banking';

export type ChartType =
  | 'bar'
  | 'horizontal-bar'
  | 'line'
  | 'combo'
  | 'stacked-bar'
  | 'donut'
  | 'kpi-grid'
  | 'accounts'
  | 'loan-card'
  | 'products'
  | 'table';

export type WidgetWidth = 'half' | 'full' | 'third';
export type WidgetTheme = 'navy' | 'teal' | 'amber' | 'slate';
export type BadgeTone = 'positive' | 'warning' | 'danger' | 'neutral' | 'info';

export type DashboardScope = 'customer' | 'relationship-manager' | 'bank';

export interface DashboardMeta {
  id: DashboardId;
  tabLabel: string;
  scope: DashboardScope;
  scopeLabel: string;
  eyebrow: string;
  heroTitle: string;
  heroSubtitle: string;
  sourceDoc: string;
  defaultPrompts: string[];
  starterWidgetIds: string[];
  allPresetWidgetIds: string[];
}

export interface CustomerAccount {
  cif: string;
  customerName: string;
  initials: string;
  accountNo: string;
  segment: 'Retail' | 'HNI' | 'Corporate' | 'SME';
  branch: string;
  kycStatus: 'Verified' | 'Pending Review' | 'Enhanced Due Diligence';
  creditScore: number;
  creditBand: string;
  tenureYears: number;
  productsCount: number;
  cardsCount: number;
  asOfDate: string;
  netPosition: string;
  depositsTotal: string;
  loansTotal: string;
  totalRevenue: string;
  revenueDetail: string;
  netInterest: string;
  interestDetail: string;
  netCashFlow: string;
  cashFlowDetail: string;
  digitalYtd: string;
  digitalTxns: string;
  relationshipManager: string;
  rmId: string;
  customerSince: string;
  mobile: string;
  homePhone: string;
  email: string;
  customerType: string;
  genderAge: string;
  dob: string;
  nationalId: string;
  passportExpiry: string;
  balanceScale: number;
}

export interface ChartSeries {
  name: string;
  color: string;
  data: number[];
  type?: 'bar' | 'line';
}

export interface KpiItem {
  label: string;
  value: string;
  sublabel?: string;
  delta?: string;
  tone?: BadgeTone;
}

export interface AccountItem {
  code: string;
  badgeColor: string;
  name: string;
  type: 'DEPOSIT' | 'SAVINGS' | 'CURRENT' | 'LOAN';
  accountNo: string;
  opened: string;
  balanceLabel: string;
  availableLabel: string;
  percent: number;
  status: string;
}

export interface LoanItem {
  title: string;
  accountNo: string;
  branchAndDate: string;
  status: string;
  overdueLabel: string;
  principalPct: number;
  interestLabel: string;
  totalLabel: string;
  principalOs: string;
  totalOs: string;
  arrears: string;
  daysOverdue: number;
  tone: BadgeTone;
}

export interface ProductItem {
  name: string;
  sublabel: string;
  held: boolean;
  color: string;
}

export interface FallbackSuggestion {
  label: string;
  prompt: string;
  widgetId?: string;
}

export interface ChartDisplayOptions {
  showLabels?: boolean;
  showLegend?: boolean;
  showGrid?: boolean;
  smoothLine?: boolean;
  areaFill?: boolean;
  sortOrder?: 'none' | 'asc' | 'desc' | 'alpha';
  topN?: number;
  onlySeries?: string;
  excludeSeries?: string[];
}

export interface WidgetConfig {
  id: string;
  templateId: string;
  dashboardId: DashboardId;
  title: string;
  subtitle: string;
  iconKey: string;
  chartType: ChartType;
  theme: WidgetTheme;
  width: WidgetWidth;
  viewMode: 'chart' | 'table';
  period: string;
  periodOptions: string[];
  filterValue: string;
  filterOptions: string[];
  badgeText?: string;
  badgeTone?: BadgeTone;
  sqlReference?: string;
  generatedFromPrompt?: string;
  labels: string[];
  series: ChartSeries[];
  valueUnit?: string;
  colorOverride?: string;
  gradient?: string[];
  gradientDirection?: 'horizontal' | 'vertical' | 'diagonal';
  gradientSpread?: 'inside' | 'across';
  seriesColors?: Record<number, string>;
  displayOptions?: ChartDisplayOptions;
  kpis?: KpiItem[];
  accountItems?: AccountItem[];
  loanInfo?: LoanItem;
  productItems?: ProductItem[];
  tableColumns: string[];
  tableRows: (string | number)[][];
  isFallback?: boolean;
  fallbackTitle?: string;
  fallbackMessage?: string;
  fallbackSuggestions?: FallbackSuggestion[];
  isSimulatedError?: boolean;
  errorMessage?: string;
  createdAt: string;
}

export interface LangGraphStep {
  node: string;
  status: 'ok' | 'fallback' | 'skipped';
  detail: string;
}

export interface AiQueryResult {
  widgets: WidgetConfig[];
  usedFallback: boolean;
  confidence: number;
  summary: string;
  threadId: string;
  source: 'backend-langgraph' | 'local-safe-fallback';
  trace: LangGraphStep[];
}

export interface QueryHistoryEntry {
  id: string;
  prompt: string;
  timestamp: string;
  widgetsCreated: number;
  usedFallback: boolean;
  source: 'backend-langgraph' | 'local-safe-fallback';
}
