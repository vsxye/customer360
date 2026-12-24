import type { Scenario, ScenarioInput } from './scenarios';

// Operational estimates from staff-supplied inputs. Currency entries are limited to
// two fractional digits and added as integer hundredths for cash reconciliation.
const amount = (key: string, label: string): ScenarioInput => ({
  key,
  label,
  unit: 'amount',
  min: 0,
  max: 1e12,
  step: 0.01,
});
const rate = (key: string, label: string): ScenarioInput => ({
  key,
  label,
  unit: '%',
  min: 0,
  max: 100,
  step: 0.01,
});
const row = (label: string, value: number, unit = 'amount') => ({ label, value, unit });
const cents = (value: number) => Math.round(value * 100);
const checked = (s: Scenario): Scenario => ({
  ...s,
  calculate(values) {
    for (const { key, label, min, max } of s.inputs) {
      const v = values[key];
      if (!Number.isFinite(v) || v < min || v > max || Math.abs(v - cents(v) / 100) > 0.0000001)
        throw new Error(
          `Check ` + label + `. Enter a value from ` + min + ` to ` + max + ` with up to two decimals.`,
        );
    }
    return s.calculate(values);
  },
});
export const operations: Scenario[] = (
  [
    {
      id: 'till',
      label: 'Teller reconciliation',
      group: 'Branch operations',
      inputs: [
        amount('opening', 'Opening cash'),
        amount('received', 'Receipts'),
        amount('paid', 'Payouts'),
        amount('counted', 'Counted cash'),
      ],
      formula: 'Expected cash = opening cash + receipts − payouts. A negative difference means a shortfall.',
      calculate({ opening, received, paid, counted }) {
        const expected = cents(opening) + cents(received) - cents(paid);
        return {
          rows: [
            row('Expected cash', expected / 100),
            row('Counted cash', counted),
            row('Difference', (cents(counted) - expected) / 100),
          ],
        };
      },
    },
    {
      id: 'vault',
      label: 'Vault replenishment',
      group: 'Branch operations',
      inputs: [
        amount('cash', 'Cash on hand'),
        amount('inflow', 'Expected receipts'),
        amount('withdrawals', 'Expected withdrawals'),
        amount('floor', 'Vault minimum'),
        amount('ceiling', 'Vault maximum'),
      ],
      formula:
        'Compare projected closing cash with your minimum and maximum. Both transfer amounts are zero within range.',
      calculate({ cash, inflow, withdrawals, floor, ceiling }) {
        if (floor > ceiling) throw new Error('The minimum exceeds the vault maximum.');
        const end = cents(cash) + cents(inflow) - cents(withdrawals);
        return {
          rows: [
            row('Projected cash', end / 100),
            row('Needed to reach minimum', Math.max(0, cents(floor) - end) / 100),
            row('Excess over maximum', Math.max(0, end - cents(ceiling)) / 100),
          ],
        };
      },
    },
    {
      id: 'runoff',
      label: 'Deposit runoff',
      group: 'Portfolio stress',
      inputs: [
        amount('stable', 'Stable deposits'),
        rate('base', 'Stable outflow rate'),
        amount('other', 'Other deposits'),
        rate('stress', 'Other outflow rate'),
        amount('buffer', 'Available liquidity'),
      ],
      formula:
        'Each deposit pool is multiplied by its assumed outflow rate over the same period. Remaining liquidity is the buffer less both outflows.',
      calculate({ stable, base, other, stress, buffer }) {
        const out = (stable * base + other * stress) / 100;
        return {
          rows: [
            row('Combined outflow', out),
            row('Remaining deposits', stable + other - out),
            row('Liquidity after outflow', buffer - out),
          ],
        };
      },
    },
    {
      id: 'collateral',
      label: 'Collateral haircut',
      group: 'Portfolio stress',
      inputs: [
        amount('loan', 'Outstanding exposure'),
        amount('collateral', 'Collateral value'),
        rate('haircut', 'Haircut'),
        amount('cost', 'Realisation cost'),
      ],
      formula:
        'Net collateral = value after haircut less costs, floored at zero. Uncovered exposure excludes any excess collateral.',
      calculate({ loan, collateral, haircut, cost }) {
        const net = Math.max(0, collateral * (1 - haircut / 100) - cost);
        return {
          rows: [
            row('Net collateral', net),
            row('Covered exposure', Math.min(loan, net)),
            row('Uncovered exposure', Math.max(0, loan - net)),
          ],
        };
      },
    },
    {
      id: 'coverage',
      label: 'Provision coverage gap',
      group: 'Portfolio stress',
      inputs: [
        amount('npl', 'Non-performing balance'),
        amount('reserve', 'Provisions on that balance'),
        rate('target', 'Target coverage'),
      ],
      formula:
        'Coverage = provisions ÷ non-performing balance. Gap uses the target you entered and shows only a positive shortfall.',
      calculate({ npl, reserve, target }) {
        if (!npl) throw new Error('Enter a positive non-performing balance to measure coverage.');
        const needed = (npl * target) / 100;
        return {
          rows: [
            row('Coverage', (reserve / npl) * 100, '%'),
            row('Target provisions', needed),
            row('Shortfall', Math.max(0, needed - reserve)),
          ],
        };
      },
    },
  ] satisfies Scenario[]
).map(checked);
