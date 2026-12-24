import type { DashboardId } from '../types/dashboard';
import type { Entry } from './workspace';

export const overviewIds: Record<DashboardId, string[]> = {
  'all-scope': [],
  'customer-360': ['c360-txn-volume', 'c360-accounts', 'c360-loan-repayment', 'c360-net-position'],
  rm: ['rm-deposit-trend', 'rm-loan-repayment', 'rm-account-stats', 'rm-all-performance'],
  ceo: ['ceo-yoy-pnl', 'ceo-npl-segment', 'ceo-cost-income', 'ceo-top-branches'],
  cfo: ['cfo-branch-profit', 'cfo-income-mix', 'cfo-mtd-pnl', 'cfo-gl-summary'],
  'head-of-business': ['hob-deposit-trend', 'hob-active-loans', 'hob-revenue-kpis'],
  marketing: ['mkt-deposit-growth', 'mkt-deposit-mix', 'mkt-retail-status', 'mkt-dormant-by-branch'],
  credit: ['crd-npl-branch', 'crd-arrears-branch', 'crd-loans-branch', 'ceo-large-exposure'],
  'agency-banking': ['agb-branch-deposits', 'agb-top-inflow', 'agb-inflow-by-account-currency'],
};

export type Score = { label: string; value: string; detail: string; id: string; trend?: number[] };

type Row = Entry['rows'][number];
const number = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 2 });
const approvedSources = new Set(['demo-reporting', 'postgres-snapshot', 'oracle-thin']);
const finite = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value);
const dateOf = (row: Row) => String(row.exec_date ?? row.month_start ?? '').slice(0, 10);
const one = (rows: Row[]) => (rows.length === 1 ? rows[0] : undefined);

function total(rows: Row[], field: string) {
  const values = rows.map((row) => row[field]);
  return values.length && values.every(finite) ? values.reduce((sum, value) => sum + value, 0) : null;
}

function currency(rows: Row[]) {
  const first = rows[0]?.currency;
  return typeof first === 'string' && first && rows.every((row) => row.currency === first) ? first : null;
}

function isBase(entry: Entry, day: string) {
  const flags = entry as Entry & { comparison?: boolean; possibly_truncated?: boolean };
  return (
    entry.as_of_date === day &&
    approvedSources.has(entry.source) &&
    entry.rows.length > 0 &&
    !entry.is_custom &&
    !entry.replace_previous &&
    !flags.comparison &&
    !flags.possibly_truncated &&
    !(entry.row_limit && entry.row_limit > 1 && entry.rows.length >= entry.row_limit) &&
    !entry.message &&
    !entry.rowSearch?.trim() &&
    !entry.rowFilters?.length &&
    !entry.displayOptions?.topN &&
    !entry.displayOptions?.onlySeries &&
    !entry.displayOptions?.excludeSeries?.length &&
    entry.scope !== 'account'
  );
}

const reportMonth = new Intl.DateTimeFormat('en-GB', {
  month: 'short',
  year: 'numeric',
  timeZone: 'UTC',
});

// Only summarize the same base reports that are on the canvas. Values from
// different report generations, scopes or currencies must never be combined.
export function scores(dashboard: DashboardId, entries: Entry[], day: string): Score[] {
  const ids = overviewIds[dashboard];
  const current = entries.filter((entry) => ids.includes(entry.id) && isBase(entry, day));
  if (!current.length || new Set(current.map((e) => e.source + '/' + e.snapshot_id)).size !== 1) return [];
  const local = current[0].source === 'demo-reporting' ? 'MWK' : 'LCY';
  const month = day.slice(0, 7);
  const date = new Date(day + 'T00:00:00Z');
  if (!Number.isFinite(date.getTime())) return [];
  const monthLabel = reportMonth.format(date);
  const results: Score[] = [];
  const rows = (id: string) => current.find((entry) => entry.id === id)?.rows ?? [];
  function add(id: string, label: string, value: unknown, detail: string, trend?: number[], percent = false) {
    if (!finite(value)) return;
    results.push({
      id,
      label,
      value: number.format(value) + (percent ? '%' : ''),
      detail,
      ...(trend && trend.length > 1 && trend.every(finite) ? { trend } : {}),
    });
  }
  function peak(id: string, label: string, field: string, dimension: string, unit: string) {
    const group = rows(id);
    if (!group.length || !group.every((row) => finite(row[field]))) return;
    const highest = Math.max(...group.map((row) => Number(row[field])));
    const tied = group.filter((row) => row[field] === highest);
    const name = tied.length > 1 ? tied.length + ' tied' : tied[0][dimension];
    if (!name) return;
    const denomination = field === 'npl_pct' ? currency(tied) : unit;
    add(
      id,
      label,
      highest,
      [denomination, name].filter(Boolean).join(' · '),
      undefined,
      field.endsWith('_pct'),
    );
  }
  function series(id: string, label: string, field: string, unit: string, monthly = false) {
    const key = (row: Row) => dateOf(row).slice(0, monthly ? 7 : 10);
    const target = monthly ? month : day;
    const history = rows(id)
      .filter((row) => key(row) && key(row) <= target)
      .sort((a, b) => key(a).localeCompare(key(b)));
    const latest = one(history.filter((row) => key(row) === target));
    const values = history.map((row) => row[field]);
    const trend =
      values.every(finite) && new Set(history.map(key)).size === history.length ? values : undefined;
    add(id, label, latest?.[field], unit + ' · ' + monthLabel, trend);
  }

  switch (dashboard) {
    case 'customer-360': {
      const id = 'c360-net-position';
      const balances = one(rows(id));
      const detail = local + ' · All accounts';
      add(id, 'Total assets', balances?.total_assets, detail);
      add(id, 'Total liabilities', balances?.total_liabilities, detail);
      add(id, 'Net position', balances?.net_position, detail);
      const cash = 'c360-txn-volume';
      const flows = rows(cash)
        .filter((row) => finite(row.cal_year) && finite(row.cal_month))
        .map((row) => ({
          period: String(row.cal_year) + '-' + String(row.cal_month).padStart(2, '0'),
          net: finite(row.inflow) && finite(row.outflow) ? row.inflow - row.outflow : null,
        }))
        .filter((row) => row.period <= month)
        .sort((a, b) => a.period.localeCompare(b.period));
      if (flows.at(-1)?.period === month && new Set(flows.map((row) => row.period)).size === flows.length) {
        const values = flows.map((row) => row.net);
        add(
          cash,
          'Net cash flow',
          values.at(-1),
          local + ' · ' + monthLabel,
          values.every(finite) ? values : undefined,
        );
      }
      break;
    }
    case 'rm': {
      series('rm-deposit-trend', 'Portfolio deposits', 'deposit_balance_lcy', local);
      series('rm-loan-repayment', 'Loan repayments', 'repayments_lcy', local, true);
      const id = 'rm-account-stats';
      add(id, 'Accounts', total(rows(id), 'account_count'), 'RM portfolio');
      const active = one(rows(id).filter((row) => row.account_status === 'Active'));
      add(id, 'Active accounts', active?.account_count, 'RM portfolio');
      break;
    }
    case 'ceo': {
      const pnl = 'ceo-yoy-pnl';
      const income = one(
        rows(pnl).filter((row) => dateOf(row) === day && row.category === 'INTEREST INCOME'),
      );
      add(pnl, 'Interest income', income?.amount_lcy, local + ' · ' + day);
      const costs = 'ceo-cost-income';
      const cost = total(rows(costs), 'cost_lcy');
      const revenue = total(rows(costs), 'income_lcy');
      if (cost !== null && revenue !== null && revenue > 0)
        add(costs, 'Cost to income', (100 * cost) / revenue, 'Reported branches', undefined, true);
      peak('ceo-npl-segment', 'Peak segment NPL', 'npl_pct', 'business_segment', '');
      peak('ceo-top-branches', 'Highest fees', 'net_fees_and_commission_lcy', 'branch_name', local);
      break;
    }
    case 'cfo': {
      const branches = 'cfo-branch-profit';
      add(
        branches,
        'Branch net result',
        total(rows(branches), 'net_result_lcy'),
        local + ' · Reported branches',
      );
      const mix = 'cfo-income-mix';
      const income = one(rows(mix).filter((row) => row.category === 'INTEREST INCOME'));
      add(mix, 'Interest income', income?.amount_lcy, local + ' · ' + day);
      const pnl = 'cfo-mtd-pnl';
      const expense = one(
        rows(pnl).filter((row) => dateOf(row) === day && row.category === 'OPERATING COST'),
      );
      add(pnl, 'Operating cost', expense?.movement_lcy, local + ' · ' + day);
      const gl = 'cfo-gl-summary';
      const margin = one(rows(gl).filter((row) => row.metric === 'NET INTEREST MARGIN' && row.unit === '%'));
      add(gl, 'Net interest margin', margin?.metric_value, 'GL summary', undefined, true);
      break;
    }
    case 'head-of-business': {
      const deposits = 'hob-deposit-trend';
      series(deposits, 'HNI deposits', 'hni_balance_lcy', local);
      const prior = String(Number(day.slice(0, 4)) - 1) + day.slice(4);
      const lastYear = one(rows(deposits).filter((row) => dateOf(row) === prior));
      add(
        deposits,
        'Prior year deposits',
        lastYear?.hni_balance_lcy,
        local + ' · HNI · ' + prior.slice(0, 4),
      );
      const repayments = 'hob-active-loans';
      const unit = currency(rows(repayments));
      if (unit) series(repayments, 'Loan repayments', 'amount_paid', unit, true);
      const segments = 'hob-revenue-kpis';
      const groups = rows(segments).map((row) => row.business_segment);
      if (groups.length && groups.every(Boolean))
        add(segments, 'Segments', new Set(groups).size, 'Interest report');
      break;
    }
    case 'marketing': {
      series('mkt-deposit-growth', 'Retail deposits', 'balance_lcy', local);
      peak('mkt-deposit-mix', 'Largest share', 'share_pct', 'product', 'Retail');
      const status = 'mkt-retail-status';
      add(status, 'Retail accounts', total(rows(status), 'account_count'), 'All reported statuses');
      const dormant = 'mkt-dormant-by-branch';
      add(dormant, 'Dormant accounts', total(rows(dormant), 'account_count'), 'Reported branches');
      break;
    }
    case 'credit': {
      peak('crd-npl-branch', 'Peak branch NPL', 'npl_pct', 'branch_name', '');
      const arrears = 'crd-arrears-branch';
      const unit = currency(rows(arrears));
      if (unit)
        add(arrears, 'Total arrears', total(rows(arrears), 'total_arrears'), unit + ' · Reported branches');
      const loans = 'crd-loans-branch';
      add(loans, 'Loans financed', total(rows(loans), 'loans_financed'), 'Reported branches');
      const exposure = 'ceo-large-exposure';
      const denomination = currency(rows(exposure));
      if (denomination)
        peak(exposure, 'Largest CIB exposure', 'outstanding_amount', 'borrower_ref', denomination);
      break;
    }
    case 'agency-banking': {
      peak('agb-branch-deposits', 'Highest deposits', 'deposit_balance_lcy', 'branch_name', local);
      peak('agb-top-inflow', 'Highest inflow', 'credit_inflow_lcy', 'branch_name', local);
      const detail = 'agb-inflow-by-account-currency';
      add(
        detail,
        'Deposit inflows',
        total(rows(detail), 'credit_inflow_lcy'),
        local + ' · Reported branches',
      );
      const currencies = rows(detail).map((row) => row.currency);
      if (currencies.length && currencies.every(Boolean))
        add(detail, 'Currencies', new Set(currencies).size, 'Deposit accounts');
      break;
    }
  }
  return results;
}
