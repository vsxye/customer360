import test from 'node:test';
import assert from 'node:assert/strict';
import { operations } from '../src/services/operations.ts';

const compute = (id, inputs) =>
  operations
    .find((item) => item.id === id)
    .calculate(inputs)
    .rows.map((row) => row.value);
test('Teller reconciliation balances fractional cash and signed differences', () => {
  assert.deepEqual(compute('till', { opening: 0.1, received: 0.2, paid: 0, counted: 0.3 }), [0.3, 0.3, 0]);
  assert.deepEqual(compute('till', { opening: 525, received: 100, paid: 75, counted: 547 }), [550, 547, -3]);
});
test('Vault target distinguishes shortage, headroom and excess', () => {
  const base = { cash: 300, inflow: 200, withdrawals: 100, floor: 100, ceiling: 500 };
  assert.deepEqual(compute('vault', base), [400, 0, 0]);
  assert.deepEqual(compute('vault', { ...base, withdrawals: 520 }), [-20, 120, 0]);
  assert.deepEqual(compute('vault', { ...base, cash: 501 }), [601, 0, 101]);
  assert.throws(() => compute('vault', { ...base, floor: 550 }));
});
test('Liquidity outflows apply independently to both pools', () => {
  assert.deepEqual(
    compute('runoff', { stable: 400, base: 5, other: 100, stress: 40, buffer: 55 }),
    [60, 440, -5],
  );
});
test('Collateral recovery limited to current exposure, floored at zero', () => {
  const base = { loan: 1200, collateral: 1000, haircut: 20, cost: 100 };
  assert.deepEqual(compute('collateral', base), [700, 700, 500]);
  assert.deepEqual(compute('collateral', { ...base, haircut: 100 }), [0, 0, 1200]);
  assert.deepEqual(compute('collateral', { ...base, loan: 100 }), [700, 100, 0]);
});
test('Coverage gap requires nonzero denominator and ignores excess', () => {
  assert.deepEqual(compute('coverage', { npl: 500, reserve: 100, target: 50 }), [20, 250, 150]);
  assert.deepEqual(compute('coverage', { npl: 500, reserve: 300, target: 50 }), [60, 250, 0]);
  assert.throws(() => compute('coverage', { npl: 0, reserve: 300, target: 50 }));
});
test('All operational inputs reject missing, infinite, negative or excessive decimal values', () => {
  for (const tool of operations) {
    const values = Object.fromEntries(tool.inputs.map((field) => [field.key, 1]));
    for (const { key } of tool.inputs)
      for (const value of [undefined, -1, NaN, Infinity, 2.355, 1e15])
        assert.throws(() => tool.calculate({ ...values, [key]: value }));
  }
});
