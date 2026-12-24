import assert from 'node:assert/strict';
import test from 'node:test';
import { overviewIds, scores } from '../src/services/scorecards.ts';

const day = '2025-12-31';
const entry = (id, rows, options = {}) => ({
  id,
  title: id,
  source: 'demo-reporting',
  as_of_date: day,
  rows,
  ...options,
});
const balances = entry('c360-net-position', [
  { total_assets: 3922400, total_liabilities: 881000, net_position: 3041400 },
]);
const flow = entry('c360-txn-volume', [
  { cal_month: 12, cal_year: 2025, inflow: 450000, outflow: 150000 },
  { cal_month: 11, cal_year: 2025, inflow: 380000, outflow: 150000 },
]);

test('desk starter sets are distinct and all-scope starts blank', () => {
  assert.equal(Object.keys(overviewIds).length, 9);
  assert.deepEqual(overviewIds['all-scope'], []);
  for (const [dashboard, ids] of Object.entries(overviewIds)) {
    assert.equal(new Set(ids).size, ids.length);
    assert.ok(dashboard === 'all-scope' ? ids.length === 0 : ids.length >= 3 && ids.length <= 4);
    assert.deepEqual(scores(dashboard, [], day), []);
  }
});

test('customer figures use actual totals and chronological monthly cash flow', () => {
  const cards = scores('customer-360', [balances, flow], day);
  assert.deepEqual(
    cards.map((card) => card.value),
    ['3,922,400', '881,000', '3,041,400', '300,000'],
  );
  assert.equal(cards[0].detail, 'MWK · All accounts');
  assert.equal(cards[3].detail, 'MWK · Dec 2025');
  assert.equal(cards[3].id, 'c360-txn-volume');
  assert.deepEqual(cards[3].trend, [230000, 300000]);
  assert.equal(flow.rows[0].cal_month, 12);
  assert.deepEqual(scores('customer-360', [{ ...flow, rows: flow.rows.slice(1) }], day), []);
  const partial = entry('c360-net-position', [
    { total_assets: 0, total_liabilities: null, net_position: NaN },
  ]);
  assert.deepEqual(
    scores('customer-360', [partial], day).map((card) => card.value),
    ['0'],
  );
});

test('filtered, custom, stale, unavailable or inconsistent sources are never summarized', () => {
  for (const flags of [
    { rows: [] },
    { as_of_date: '2025-11-30' },
    { is_custom: true },
    { comparison: true },
    { source: 'partial' },
    { source: 'unsupported' },
    { scope: 'account' },
    { rowSearch: 'term' },
    { rowFilters: [{ column: 'currency', value: 'USD' }] },
    { displayOptions: { topN: 1 } },
    { possibly_truncated: true },
    { message: 'Filtered' },
  ]) {
    assert.deepEqual(scores('customer-360', [{ ...balances, ...flags }], day), []);
  }
  assert.deepEqual(scores('customer-360', [{ ...balances, snapshot_id: 'older' }, flow], day), []);
  assert.deepEqual(scores('customer-360', [balances, { ...flow, source: 'oracle-thin' }], day), []);
});

test('RM totals stay in the selected portfolio even when the bank-wide report is present', () => {
  const cards = scores(
    'rm',
    [
      entry('rm-all-performance', [{ deposit_balance_lcy: 999999 }]),
      entry('rm-deposit-trend', [{ exec_date: day, deposit_balance_lcy: 4604800 }]),
      entry('rm-loan-repayment', [{ month_start: '2025-12-01', repayments_lcy: 750000 }]),
      entry('rm-account-stats', [
        { account_status: 'Active', account_count: 4 },
        { account_status: 'Frozen', account_count: 1 },
      ]),
    ],
    day,
  );
  assert.deepEqual(
    cards.map((c) => c.value),
    ['4,604,800', '750,000', '5', '4'],
  );
});

test('CEO ratios use weighted totals, respect zero denominators and surface ties', () => {
  const rows = [
    { cost_lcy: 5, income_lcy: 10, cost_to_income_pct: 50 },
    { cost_lcy: 9, income_lcy: 90, cost_to_income_pct: 10 },
  ];
  const cards = scores(
    'ceo',
    [
      entry('ceo-cost-income', rows),
      entry('ceo-top-branches', [
        { branch_name: 'A', net_fees_and_commission_lcy: 10 },
        { branch_name: 'B', net_fees_and_commission_lcy: 10 },
      ]),
    ],
    day,
  );
  assert.equal(cards[0].value, '14%');
  assert.equal(cards[1].detail, 'MWK · 2 tied');
  assert.deepEqual(scores('ceo', [entry('ceo-cost-income', [{ cost_lcy: 1, income_lcy: 0 }])], day), []);
});

test('credit risk groups and loan payments never add balances in different currencies', () => {
  const mixed = ['MWK', 'USD'].map((currency) => ({
    currency,
    total_arrears: 5,
    outstanding_amount: 5,
    amount_paid: 5,
    month_start: '2025-12-01',
  }));
  assert.deepEqual(
    scores('credit', [entry('crd-arrears-branch', mixed), entry('ceo-large-exposure', mixed)], day),
    [],
  );
  assert.deepEqual(scores('head-of-business', [entry('hob-active-loans', mixed)], day), []);
});

test('finance uses signed movements and separates percentages from money', () => {
  const cards = scores(
    'cfo',
    [
      entry('cfo-gl-summary', [
        { metric: 'NET INTEREST MARGIN', unit: '%', metric_value: 5 },
        { metric: 'INTEREST INCOME', unit: 'LCY', metric_value: 5000 },
      ]),
      entry('cfo-mtd-pnl', [{ category: 'OPERATING COST', exec_date: day, movement_lcy: -90000 }]),
    ],
    day,
  );
  assert.deepEqual(
    cards.map((c) => c.value),
    ['-90,000', '5%'],
  );
});

test('no missing status, incomplete branch total or prior month is presented as current', () => {
  assert.deepEqual(
    scores(
      'marketing',
      [
        entry('mkt-deposit-growth', [{ exec_date: '2025-11-30', balance_lcy: 777 }]),
        entry('mkt-dormant-by-branch', [{ account_count: 3 }, { account_count: null }]),
      ],
      day,
    ),
    [],
  );
  const reports = [
    entry('agb-inflow-by-account-currency', [
      { currency: 'MWK', credit_inflow_lcy: 250, transactions: 1 },
      { currency: 'USD', credit_inflow_lcy: 350, transactions: 1 },
    ]),
  ];
  assert.deepEqual(
    scores('agency-banking', reports, day).map((c) => c.value),
    ['600', '2'],
  );
});
