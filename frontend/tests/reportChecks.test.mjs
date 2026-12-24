import test from 'node:test';
import assert from 'node:assert/strict';
import { reportChecks } from '../src/services/reportChecks.ts';

const byId = (rows, columns = ['amount', 'currency'], field = 'amount', options = {}) =>
  Object.fromEntries(reportChecks(rows, columns, field, options).map((check) => [check.id, check]));
const cash = (currency, ...values) => values.map((amount) => ({ currency, amount }));

test('every check handles an empty or hidden projection without presenting a zero balance', () => {
  for (const checks of [byId([]), byId([{ amount: 123 }], [])]) {
    assert.deepEqual(Object.keys(checks), [
      'missing',
      'duplicates',
      'outliers',
      'negative',
      'concentration',
      'threshold',
      'distribution',
      'currency',
    ]);
    assert.ok(Object.values(checks).every((c) => c.state === 'unknown'));
    assert.doesNotMatch(JSON.stringify(checks), /net 0|123/);
  }
});

test('matches only the visible row projection and counts missing cells without counting zero and false', () => {
  const rows = [
    { amount: 0, active: false, ignored: 'secret' },
    { amount: 0, active: false, ignored: 'different' },
    { amount: null, active: ' ' },
    { amount: undefined, active: NaN },
  ];
  const checks = byId(rows, ['amount', 'active']);
  assert.match(checks.missing.summary, /4 of 8 cells missing/);
  assert.match(checks.duplicates.summary, /1 repeat/);
  assert.equal(checks.duplicates.state, 'review');
  assert.doesNotMatch(JSON.stringify(checks), /secret|different records with|ignored/);
  assert.equal(byId([{ x: '1' }, { x: 1 }], ['x'], 'x').duplicates.state, 'ok');
});

test('never accesses hidden fields or treats unprojected currency as a safe grouping', () => {
  const row = Object.freeze({
    amount: 40,
    get currency() {
      throw Error('hidden currency read');
    },
    get private_note() {
      throw Error('hidden note read');
    },
  });
  const absent = byId([row], ['amount'], 'private_note');
  assert.equal(absent.distribution.state, 'unknown');
  assert.doesNotMatch(JSON.stringify(absent), /private_note/);
  const blocked = byId([row], ['amount'], 'amount', {
    currencyField: 'currency',
    currency: 'USD',
    threshold: 5,
  });
  assert.equal(blocked.threshold.state, 'unknown');
  assert.equal(blocked.currency.state, 'unknown');
  assert.equal(byId([row], ['amount']).currency.state, 'unknown');
});

test('currency subtotals, distribution and top-three absolute shares remain per currency', () => {
  const rows = Object.freeze(
    [...cash('mwk', -40, 30, 20, 10), ...cash('USD', 5, 5, 5, 5)].map(Object.freeze),
  );
  const checks = byId(rows);
  assert.match(checks.currency.details[0], /MWK · 4 values · positive 60, negative -40, net 20/);
  assert.match(checks.currency.details[1], /USD · 4 values · positive 20, negative 0, net 20/);
  assert.match(checks.distribution.details[0], /min -40, median 15, mean 5, max 30/);
  assert.match(checks.concentration.details[0], /90%/);
  assert.match(checks.concentration.details[1], /75%/);
  assert.match(checks.negative.summary, /1 below zero/);
  assert.equal(rows[0].amount, -40);
});

test('unusual values use quartile fences within each group and identify filtered row positions', () => {
  const rows = [...cash('MWK', 1, 1, 1, 1, 21), ...cash('USD', 21, 21, 21, 21)];
  const checks = byId(rows);
  assert.equal(checks.outliers.state, 'review');
  assert.match(checks.outliers.summary, /1 outside/);
  assert.match(checks.outliers.details[0], /MWK.*1 outside.*row 5/i);
  assert.match(checks.outliers.details[1], /USD.*0 outside/);
  assert.equal(byId(cash('USD', 0, 0, 0)).outliers.state, 'unknown');
  assert.equal(byId(cash('USD', 0, 0, 0, 0)).concentration.state, 'unknown');
});

test('threshold is strict, includes a zero limit and does not silently coerce strings', () => {
  const rows = cash('USD', -2, 0, 1, 2);
  const limits = byId(rows, ['currency', 'amount'], 'amount', { threshold: 0 });
  assert.match(limits.threshold.summary, /2 strictly above 0/);
  assert.equal(limits.threshold.state, 'review');
  assert.equal(byId(rows, ['currency', 'amount'], 'amount', { threshold: 2 }).threshold.state, 'ok');
  assert.equal(byId(rows, ['currency', 'amount'], 'amount', { threshold: '0' }).threshold.state, 'unknown');
});

test('labels partial samples and explains omitted values without fabricating numeric data', () => {
  const checks = byId(
    [...cash('MWK', 15, '20', NaN, Infinity, null), { amount: 100, currency: null }],
    undefined,
    'amount',
    { partial: true, threshold: 90 },
  );
  assert.ok(Object.values(checks).every((c) => c.summary.includes('Partial sample · 6 visible rows')));
  assert.equal(checks.threshold.state, 'unknown');
  assert.match(checks.currency.details[0], /net 15/);
  assert.match(checks.currency.details.at(-1), /5 rows excluded/);
  assert.doesNotMatch(JSON.stringify(checks), /Infinity|NaN|net 115/);
});

test('local equivalents keep their own units and percentages never become currency totals', () => {
  const local = byId([{ currency: 'USD', balance_lcy: 3000 }], ['currency', 'balance_lcy'], 'balance_lcy', {
    currency: 'MWK',
  });
  assert.match(local.currency.details[0], /MWK · USD accounts.*net 3,000/);
  const ratio = byId([{ currency: 'USD', npl_pct: 8 }], ['currency', 'npl_pct'], 'npl_pct');
  assert.equal(ratio.currency.state, 'unknown');
  assert.match(ratio.distribution.details[0], /USD group · %.*median 8/);
  const ambiguous = byId([{ ccy: 'MWK', currency: 'USD', amount: 300 }], ['ccy', 'currency', 'amount']);
  assert.equal(ambiguous.currency.state, 'unknown');
});

test('an explicit currency or field allows projected measurements without re-reading other keys', () => {
  const checks = byId([{ amount: 2 }, { amount: 3 }], ['amount'], 'amount', { currency: 'EUR' });
  assert.match(checks.currency.details[0], /EUR.*net 5/);
  const other = byId([{ x: 'USD', currency: 'GBP', amount: 6 }], ['x', 'currency', 'amount'], 'amount', {
    currencyField: 'x',
  });
  assert.match(other.currency.details[0], /^USD .*net 6/);
  const mixed = byId(
    [
      { metric_value: 15, unit: '%' },
      { metric_value: 300, unit: 'MWK' },
    ],
    ['unit', 'metric_value'],
    'metric_value',
  );
  assert.equal(mixed.distribution.details.length, 2);
  assert.equal(mixed.currency.state, 'unknown');
});

test('offsetting local postings reconcile to zero without binary rounding residue', () => {
  const amounts = byId([{ inflow: 0.1 }, { inflow: 0.2 }, { inflow: -0.3 }], ['inflow'], 'inflow', {
    threshold: 0,
  });
  assert.match(amounts.currency.details[0], /LCY .*net 0$/);
  assert.match(amounts.threshold.summary, /2 strictly above/);
  const mixed = byId(
    [
      { metric_value: 15, unit: '%' },
      { metric_value: 300, unit: 'MWK' },
    ],
    ['unit', 'metric_value'],
    'metric_value',
    { currencyField: 'unit' },
  );
  assert.match(mixed.distribution.details[0], /^% .*median 15/);
  assert.match(mixed.distribution.details[1], /^MWK .*median 300/);
});
