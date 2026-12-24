import assert from 'node:assert/strict';
import test from 'node:test';
import { scenarios } from '../src/services/scenarios.ts';

function calculate(id, values) {
  return scenarios.find((s) => s.id === id).calculate(values);
}

function near(actual, expected) {
  assert.ok(
    Math.abs(actual - expected) < 1e-7 * Math.max(1, Math.abs(expected)),
    actual + ' ≠ ' + expected,
  );
}

function result(id, values, expected) {
  const out = calculate(id, values);
  assert.equal(out.rows.length, expected.length);
  expected.forEach((value, i) => near(out.rows[i].value, value));
  return out;
}

test('all 12 offline tools have distinct IDs, descriptive metadata and guarded numeric inputs', () => {
  assert.equal(scenarios.length, 12);
  assert.equal(new Set(scenarios.map((s) => s.id)).size, 12);
  for (const s of scenarios) {
    assert.ok(s.label && s.formula && s.group && s.inputs.length);
    assert.equal(new Set(s.inputs.map((v) => v.key)).size, s.inputs.length);
    const values = Object.fromEntries(s.inputs.map(({ key }) => [key, 10]));
    if (s.id === 'fx') values.fixed = 0;
    assert.ok(s.calculate(values).rows.every((r) => r.label && r.unit && Number.isFinite(r.value)));
    for (const f of s.inputs) {
      assert.ok(f.label && f.key && f.unit && f.min < f.max && f.step > 0);
      for (const invalid of [
        '',
        NaN,
        Infinity,
        undefined,
        null,
        '123',
        f.min - 1,
        f.max + 1,
        f.min + f.step / 2,
      ]) {
        assert.throws(() => s.calculate({ ...values, [f.key]: invalid }), Error);
      }
    }
  }
});

test('fixed payments reconcile against balances each month, including near-zero interest', () => {
  for (const rate of [0, 0.0001, 4.75, 12, 100]) {
    for (const months of [1, 12, 360, 600]) {
      const principal = 100000;
      const { rows, schedule } = calculate('amortization', { principal, rate, months });
      assert.equal(schedule.length, months);
      let balance = principal;
      let interest = 0;
      for (const line of schedule) {
        near(line.opening, balance);
        near(line.interest, (balance * rate) / 1200);
        near(line.payment, rows[0].value);
        near(line.payment, line.interest + line.principal);
        balance -= line.principal;
        near(line.closing, balance);
        assert.ok(line.closing >= 0);
        interest += line.interest;
      }
      assert.equal(schedule.at(-1).closing, 0);
      near(rows[1].value, interest);
      near(rows[2].value, principal + interest);
    }
  }
  result('amortization', { principal: 1200, rate: 0, months: 12 }, [100, 0, 1200]);
  near(
    calculate('amortization', { principal: 100000, rate: 6, months: 360 }).rows[0].value,
    599.550525,
  );
});

test('extra principal shortens the schedule and never overcharges the final payment', () => {
  const loan = { principal: 1200, rate: 0, months: 12 };
  const out = result('early-repayment', { ...loan, extra: 90 }, [190, 7, 5, 0, 0]);
  assert.equal(out.schedule.at(-1).payment, 60);
  result('early-repayment', { ...loan, extra: 0 }, [100, 12, 0, 0, 0]);
  const paid = calculate('early-repayment', { ...loan, rate: 12, extra: 2000 });
  assert.equal(paid.schedule.length, 1);
  near(paid.schedule[0].payment, 1212);
  assert.ok(paid.rows.at(-1).value > 0);
});

test('refinancing recognizes unrecovered fees, zero savings and same-term break-even', () => {
  const loan = { principal: 1200, rate: 12, months: 1, newRate: 0 };
  result('refinance', { ...loan, fees: 12 }, [1212, 1200, 12, 0, 1]);
  assert.ok(result('refinance', { ...loan, fees: 15 }, [1212, 1200, 12, -3]).note);
  assert.ok(result('refinance', { ...loan, fees: 0, newRate: 12 }, [1212, 1212, 0, 0]).note);
});

test('rate shocks use percentage points in either direction', () => {
  const loan = { principal: 1200, rate: 12, months: 1 };
  result('rate-shock', { ...loan, change: 2 }, [14, 1212, 1214, 2, 2]);
  result('rate-shock', { ...loan, change: -12 }, [0, 1212, 1200, -12, -12]);
  assert.throws(() => calculate('rate-shock', { ...loan, change: -13 }));
});

test('deposit maturity compounds before adding end-of-month recurring deposits', () => {
  result('deposit', { principal: 1000, rate: 12, months: 2 }, [1020.1, 20.1, 12.682503]);
  result('recurring', { opening: 1000, rate: 12, months: 2, monthly: 100 }, [1221.1, 1200, 21.1]);
  result('recurring', { opening: 500, rate: 0, months: 3, monthly: 100 }, [800, 800, 0]);
  assert.throws(() => calculate('deposit', { principal: 1e12, rate: 100, months: 600 }));
});

test('a monthly savings target rounds up, with no contribution if the goal is met', () => {
  result('target', { opening: 1000, rate: 12, months: 2, goal: 1221.1 }, [100, 1020.1, 1221.1]);
  result('target', { opening: 0, rate: 0, months: 3, goal: 100 }, [33.34, 0, 100.02]);
  result('target', { opening: 1200, rate: 0, months: 3, goal: 100 }, [0, 1200, 1200]);
});

test('runway reports non-depleting reserves without an infinite estimate', () => {
  result('runway', { reserves: 1000, expenses: 500, income: 100 }, [-400, 2.5]);
  assert.ok(result('runway', { reserves: 0, expenses: 500, income: 500 }, [0]).note);
});

test('ratios keep signs, explicit denominators and combined debt', () => {
  result('dti', { income: 5000, existing: 750, additional: 200 }, [15, 19, 950]);
  result('dscr', { cash: 1500, principal: 900, interest: 100 }, [1.5, 1000, 500]);
  result('dscr', { cash: -100, principal: 500, interest: 0 }, [-0.2, 500, -600]);
  assert.throws(() => calculate('dscr', { cash: 1500, principal: 0, interest: 0 }));
  result('ltv', { principal: 90000, collateral: 100000, other: 20000 }, [90, 110, -10000]);
});

test('conversion subtracts fees in the source currency before applying a manual quote', () => {
  const data = { amount: 1000, quote: 2.5, percent: 1.5, fixed: 5 };
  const out = result('fx', data, [2450, 20, 980, 2.45]);
  assert.deepEqual(
    out.rows.map((r) => r.unit),
    ['target', 'source', 'source', 'target/source'],
  );
  assert.throws(() => calculate('fx', { ...data, fixed: 985 }));
  assert.throws(() => calculate('fx', { ...data, quote: 0 }));
});
