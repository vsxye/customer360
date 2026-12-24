import type { Dataset, QueryResult } from './bankingWorkbenchApi';

export type Evidence = {
  day: string;
  title: string;
  scope: string;
  source: string;
  snapshot?: string | null;
  tool?: string;
  rows: number;
  observation: string;
  action: string;
};

const numeric = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value);
const format = (n: number) => n.toLocaleString('en-GB', { maximumFractionDigits: 2 });

// A failed request provides no evidence that an account or period was empty.
export function emptyReportMessage(data: Dataset) {
  if (data.message) return data.message;
  if (data.source === 'unavailable') return 'The report is unavailable. Try refreshing it or check services.';
  if (data.source === 'unsupported') return 'This report does not support the selected scope. Choose another report or scope.';
  return 'No records were returned for this scope and reporting period.';
}

function describe(data: Dataset): [string, string] {
  const row = data.rows[0];
  if (!row || ['unavailable', 'unsupported'].includes(data.source))
    return [
      emptyReportMessage(data),
      'Verify the reporting period, filters and feed. An empty result does not establish a zero balance.',
    ];
  if (
    data.source === 'partial' ||
    (data.row_limit && data.row_limit > 1 && data.rows.length >= data.row_limit)
  )
    return [
      'Coverage is limited to the rows returned.',
      'Reconcile the complete source before drawing a conclusion about the whole portfolio.',
    ];
  const { total_assets: assets, total_liabilities: liabilities, net_position: net } = row;
  if (numeric(assets) && numeric(liabilities) && numeric(net) && Math.abs(assets - liabilities - net) < 0.01)
    return [
      `Assets ${format(assets)} − liabilities ${format(liabilities)} = net position ${format(net)} in local currency.`,
      'Reconcile the asset and liability totals with the same dated account and loan records.',
    ];
  if (numeric(row.inflow) && numeric(row.outflow) && numeric(row.cal_month) && numeric(row.cal_year))
    return [
      `${row.cal_year}-${String(row.cal_month).padStart(2, '0')} · Inflows ${format(row.inflow)} − outflows ${format(row.outflow)} = net flow ${format(row.inflow - row.outflow)} in local currency.`,
      'Check one-off payments and posting dates before interpreting a change as recurring.',
    ];
  if (
    numeric(row.earlier_value) &&
    numeric(row.later_value) &&
    numeric(row.delta) &&
    Math.abs(row.later_value - row.earlier_value - row.delta) < 0.01
  )
    return [
      `First comparison row · ${format(row.later_value)} − ${format(row.earlier_value)} = ${format(row.delta)}.`,
      'Confirm both periods cover the same population and units. A rate difference uses percentage points.',
    ];
  if (numeric(row.acc_current_bal_acy) && typeof row.currency === 'string')
    return [
      `First returned account · ${row.currency} ${format(row.acc_current_bal_acy)} in account currency.`,
      'Reconcile each account separately. Use local balances for mixed-currency totals.',
    ];
  if (
    numeric(row.npl_pct) &&
    numeric(row.nonperforming_amount) &&
    numeric(row.disbursed_amount) &&
    row.disbursed_amount > 0
  )
    return [
      `First row · ${row.branch_name || row.business_segment || 'Portfolio'} · ${row.currency || 'local currency'} · Non-performing amount ${format(row.nonperforming_amount)} ÷ disbursed amount ${format(row.disbursed_amount)} × 100 ≈ ${format(row.npl_pct)}%.`,
      'Check the overdue facilities and the denominator before comparing branch performance.',
    ];
  const field = data.primary_measure || data.analysis_measure;
  const value = field && row[field];
  const unit = field?.endsWith('_lcy')
    ? ' LCY'
    : field?.endsWith('_pct') || field?.endsWith('_percent')
      ? '%'
      : field && /amount|balance|interest|arrears|outstanding|fees|inflow|outflow/.test(field) && row.currency
        ? ' ' + row.currency
        : field === 'metric_value' && row.unit
          ? ' ' + row.unit
          : '';
  const subject =
    row.branch_name ||
    row.category ||
    row.business_segment ||
    row.metric ||
    String(row.month_start || row.exec_date || '').slice(0, 10);
  const observation =
    field && numeric(value)
      ? 'First returned row · ' +
        (subject ? subject + ' · ' : '') +
        field.replace(/_(lcy|pct|percent)$/, '').replaceAll('_', ' ') +
        ' = ' +
        format(value) +
        unit +
        '.'
      : data.description || 'Review the returned records individually. No aggregate was calculated.';
  if (/repay|arrear|delinquen|loan|exposure|npl/i.test(data.title))
    return [observation, 'Check the repayment schedule and overdue balances against actual postings.'];
  if (/profit|income|ledger|cost/i.test(data.title))
    return [observation, 'Reconcile the ledger and compare like periods before changing allocations.'];
  if (/dormant|status/i.test(data.title))
    return [observation, 'Verify account status and contact permissions before considering outreach.'];
  return [
    observation,
    'Compare the same scope, currency and period with an independent report before acting.',
  ];
}

// Save only the small provenance summary. A report may be edited or removed
// later. That must not rewrite the observations made in an earlier turn.
export function collectEvidence(result: QueryResult): Evidence[] {
  const items: Evidence[] = Object.entries(result.datasets || {}).map(([id, data]) => {
    const [observation, action] = describe(data);
    return {
      title: data.title,
      day: data.as_of_date || result.as_of_date,
      scope: data.scope || 'Report',
      source: data.source,
      snapshot: data.snapshot_at,
      tool: data.tool || data.metric_id || id,
      rows: data.rows.length,
      observation,
      action,
    };
  });
  const credit = result.credit_assessment;
  if (!credit) return items;
  const {
    existing_obligations: debt,
    proposed_emi: emi,
    monthly_income: income,
    projected_foir: foir,
  } = credit;
  const context = {
    day: credit.as_of_date,
    scope: credit.risk?.scope || 'Credit scenario',
    source: credit.source_mode,
    snapshot: typeof credit.snapshot_at === 'string' ? credit.snapshot_at : undefined,
  };
  if (numeric(debt) && numeric(emi) && numeric(income) && income > 0 && numeric(foir)) {
    items.push({
      ...context,
      title: 'Projected FOIR',
      tool: credit.policy_id + ' v' + credit.policy_version,
      rows: 1,
      observation: `(Obligations ${format(debt)} + proposed instalment ${format(emi)}) ÷ monthly income ${format(income)} × 100 ≈ ${format(foir)}%. Amounts in ${credit.currency}.`,
      action:
        'Recheck the assumptions, other debts and the bank’s own policy. Refer lending decisions to an authorized reviewer.',
    });
  }
  for (const check of credit.risk?.checks || []) {
    const payment = /record|snapshot/i.test(check.label);
    const evidence = credit.evidence?.find((e) =>
      payment ? /schedules|loan_evidence/i.test(e.source) : /scenario and monthly inputs/i.test(e.source),
    );
    items.push({
      ...context,
      title: check.label,
      tool: evidence?.source || credit.policy_id,
      rows: evidence?.records ?? 0,
      observation: check.detail,
      action:
        check.state === 'unknown'
          ? 'Obtain the missing evidence from an authorized source.'
          : check.state === 'review'
            ? 'Refer this exception to a credit reviewer for reconciliation.'
            : 'Verify the observation against the underlying documents.',
    });
  }
  if (!items.length)
    items.push({
      ...context,
      title: 'Credit assessment',
      tool: credit.policy_id,
      rows: 0,
      observation: credit.status.replaceAll('_', ' '),
      action: 'Verify income, obligations, proposed terms and payment history with a human reviewer.',
    });
  return items;
}
