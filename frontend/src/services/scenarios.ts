/** Illustrations only. No rate feed, stored bank data, recommendation or write path. */
export type ScenarioInput = {
  key: string;
  label: string;
  unit: string;
  min: number;
  max: number;
  step: number;
};

type Payment = {
  month: number;
  opening: number;
  payment: number;
  principal: number;
  interest: number;
  closing: number;
};

export type ScenarioResult = {
  rows: { label: string; value: number; unit: string }[];
  schedule?: Payment[];
  note?: string;
};

export type Scenario = {
  id: string;
  group: string;
  label: string;
  formula: string;
  inputs: ScenarioInput[];
  calculate(values: Record<string, number>): ScenarioResult;
};

const amountLimit = 1_000_000_000_000;
function field(
  key: string,
  label: string,
  min = 0,
  max = amountLimit,
  step = 0.01,
  unit = 'amount',
): ScenarioInput {
  return { key, label, unit, min, max, step };
}
const rateField = (key: string, label: string) => field(key, label, 0, 100, 0.0001, '%');
const row = (label: string, value: number, unit = 'amount') => ({
  label,
  value: value === 0 ? 0 : value,
  unit,
});
const term = field('months', 'Term in months', 1, 600, 1, 'months');
const principal = field('principal', 'Loan balance', 0.01);
const rate = rateField('rate', 'Nominal annual rate');
const loan = [principal, rate, term];
const savings = [field('opening', 'Starting balance'), rate, term];

// Keep the same input contract for the form and anyone calling the service directly.
function scenario(spec: Scenario): Scenario {
  return {
    ...spec,
    calculate(values) {
      for (const { key, label, min, max, step } of spec.inputs) {
        const value = values[key];
        if (!Number.isFinite(value) || value < min || value > max) {
          throw new Error(label + ' must be between ' + min + ' and ' + max + '.');
        }
        const units = value / step;
        if (Math.abs(units - Math.round(units)) > 4 * Number.EPSILON * Math.max(1, units)) {
          throw new Error(label + ' must use increments of ' + step + '.');
        }
      }
      const result = spec.calculate(values);
      if (
        result.rows.some(
          ({ value }) => !Number.isFinite(value) || Math.abs(value) > Number.MAX_SAFE_INTEGER / 100,
        )
      ) {
        throw new Error(
          'This result is too large for a reliable estimate. Reduce the input amounts, term or rate.',
        );
      }
      return result;
    },
  };
}

// r is a monthly rate. log1p and expm1 keep short terms and near-zero rates stable.
function accumulation(r: number, months: number) {
  const growth = Math.expm1(months * Math.log1p(r));
  return { growth, annuity: r === 0 ? months : growth / r };
}

function instalment(balance: number, annual: number, months: number) {
  const r = annual / 1200;
  return r === 0 ? balance / months : (balance * r) / -Math.expm1(-months * Math.log1p(r));
}

function amortize(balance: number, annual: number, months: number, extra = 0) {
  const r = annual / 1200;
  const schedule: Payment[] = [];
  // For a fixed payment, the principal component grows by (1 + r) every month.
  // Computing it directly avoids subtracting two nearly equal values at high rates.
  let part = balance / accumulation(r, months).annuity + extra;
  let opening = balance;
  let totalInterest = 0;
  for (let month = 1; month <= months && opening > 0; month++) {
    const interest = opening * r;
    const closing = month === months || opening - part < 1e-9 ? 0 : opening - part;
    const principal = closing === 0 ? opening : part;
    schedule.push({ month, opening, payment: principal + interest, principal, interest, closing });
    totalInterest += interest;
    opening = closing;
    part *= 1 + r;
  }
  return { schedule, totalInterest };
}

export const scenarios: Scenario[] = [
  scenario({
    id: 'amortization',
    group: 'Loans',
    label: 'Loan repayment schedule',
    inputs: loan,
    formula:
      'For monthly rate r = annual rate ÷ 12 and n months, payment = balance × r ÷ [1 − (1 + r)⁻ⁿ]. At zero interest, divide the balance by n. Payments are due at month end.',
    calculate({ principal, rate, months }) {
      const { schedule, totalInterest } = amortize(principal, rate, months);
      return {
        rows: [
          row('Monthly payment', schedule[0].payment),
          row('Total interest', totalInterest),
          row('Total paid', principal + totalInterest),
        ],
        schedule,
      };
    },
  }),
  scenario({
    id: 'early-repayment',
    group: 'Loans',
    label: 'Early repayment',
    inputs: [...loan, field('extra', 'Extra principal each month')],
    formula:
      'Add the extra amount to each scheduled payment until the balance reaches zero. Compare interest and term with the original loan. Assumes no early repayment charges.',
    calculate({ principal, rate, months, extra }) {
      const original = amortize(principal, rate, months);
      const { schedule, totalInterest } = amortize(principal, rate, months, extra);
      return {
        rows: [
          row('First payment with extra principal', schedule[0].payment),
          row('Time to repay', schedule.length, 'months'),
          row('Time saved', months - schedule.length, 'months'),
          row('Interest with extra payments', totalInterest),
          row('Interest saved', original.totalInterest - totalInterest),
        ],
        schedule,
      };
    },
  }),
  scenario({
    id: 'refinance',
    group: 'Loans',
    label: 'Refinancing break-even',
    inputs: [
      ...loan,
      rateField('newRate', 'New nominal annual rate'),
      field('fees', 'Upfront refinancing fees'),
    ],
    formula:
      'Keep the balance and term unchanged. Divide upfront fees by monthly payment savings and round up to the next payment. Net savings deduct fees without discounting.',
    calculate({ principal, rate, months, newRate, fees }) {
      const oldPayment = instalment(principal, rate, months);
      const newPayment = instalment(principal, newRate, months);
      const saving = oldPayment - newPayment;
      const breakEven = saving > 0 ? Math.ceil(fees / saving - 1e-10) : Infinity;
      const rows = [
        row('Current monthly payment', oldPayment),
        row('New monthly payment', newPayment),
        row('Monthly savings', saving),
        row('Net savings over term', saving * months - fees),
      ];
      if (breakEven <= months) {
        rows.push(row('Fees recovered after', Math.max(0, breakEven), 'months'));
        return { rows };
      }
      return {
        rows,
        note:
          saving <= 0
            ? 'There is no reduction in the monthly payment.'
            : 'Savings do not recover the fees within the remaining term.',
      };
    },
  }),
  scenario({
    id: 'rate-shock',
    group: 'Loans',
    label: 'Floating rate change',
    inputs: [...loan, field('change', 'Rate change', -100, 100, 0.0001, 'percentage points')],
    formula:
      'Add the change in percentage points to the annual rate. Recalculate the monthly payment at the new rate for the entire remaining term with no further resets.',
    calculate({ principal, rate, months, change }) {
      const adjusted = Math.round((rate + change) * 10_000) / 10_000;
      if (adjusted < 0 || adjusted > 100)
        throw new Error('The resulting annual rate must be between 0% and 100%.');
      const before = instalment(principal, rate, months);
      const after = instalment(principal, adjusted, months);
      return {
        rows: [
          row('Adjusted annual rate', adjusted, '%'),
          row('Current payment', before),
          row('Adjusted payment', after),
          row('Monthly change', after - before),
          row('Interest change over term', (after - before) * months),
        ],
      };
    },
  }),
  scenario({
    id: 'deposit',
    group: 'Savings',
    label: 'Deposit maturity',
    inputs: [field('principal', 'Initial deposit', 0.01), rate, term],
    formula:
      'Maturity = deposit × (1 + annual rate ÷ 12)ⁿ for n months. Interest is reinvested monthly before tax.',
    calculate({ principal, rate, months }) {
      const r = rate / 1200;
      const earned = principal * accumulation(r, months).growth;
      return {
        rows: [
          row('Maturity amount', principal + earned),
          row('Interest earned', earned),
          row('Effective annual yield', 100 * accumulation(r, 12).growth, '%'),
        ],
      };
    },
  }),
  scenario({
    id: 'recurring',
    group: 'Savings',
    label: 'Recurring savings',
    inputs: [...savings, field('monthly', 'Deposit each month')],
    formula:
      'Compound the opening balance monthly. Add deposits at month end. For monthly rate r = annual rate ÷ 12, the deposit factor is [(1 + r)ⁿ − 1] ÷ r, or n at a zero rate.',
    calculate({ opening, rate, months, monthly }) {
      const { growth, annuity } = accumulation(rate / 1200, months);
      const paid = opening + months * monthly;
      const earned = opening * growth + monthly * (annuity - months);
      return {
        rows: [
          row('Ending balance', paid + earned),
          row('Total contributed', paid),
          row('Interest earned', earned),
        ],
      };
    },
  }),
  scenario({
    id: 'target',
    group: 'Savings',
    label: 'Savings goal',
    inputs: [...savings, field('goal', 'Target balance', 0.01)],
    formula:
      'Subtract the future value of current savings from the goal. Divide any shortfall by the future value of one unit deposited at each month end. Round up to two decimals.',
    calculate({ opening, rate, months, goal }) {
      const { growth, annuity } = accumulation(rate / 1200, months);
      const future = opening * (1 + growth);
      const needed = Math.max(0, goal - future) / annuity;
      const monthly = Math.ceil(needed * 100 - 1e-9) / 100;
      return {
        rows: [
          row('Required monthly deposit', monthly),
          row('Without further deposits', future),
          row('Projected balance', future + monthly * annuity),
        ],
      };
    },
  }),
  scenario({
    id: 'runway',
    group: 'Savings',
    label: 'Emergency fund runway',
    inputs: [
      field('reserves', 'Available reserves'),
      field('expenses', 'Monthly essential expenses', 0.01),
      field('income', 'Continuing monthly income'),
    ],
    formula:
      'Divide liquid reserves by the monthly gap between essential spending and continuing income. Assumes constant cash flows and no interest.',
    calculate({ reserves, expenses, income }) {
      const gap = (Math.round(expenses * 100) - Math.round(income * 100)) / 100;
      const rows = [row('Monthly cash flow', -gap)];
      if (gap <= 0)
        return {
          rows,
          note: 'Monthly income covers these expenses. The reserves stay intact under these assumptions.',
        };
      rows.push(row('Expenses covered for', reserves / gap, 'months'));
      return { rows };
    },
  }),
  scenario({
    id: 'dti',
    group: 'Ratios',
    label: 'Debt to income',
    inputs: [
      field('income', 'Gross monthly income', 0.01),
      field('existing', 'Existing monthly debt payments'),
      field('additional', 'Proposed monthly payment'),
    ],
    formula:
      'Divide monthly debt payments by gross monthly income and multiply by 100. Compare current obligations with the proposed total.',
    calculate({ income, existing, additional }) {
      return {
        rows: [
          row('Current debt to income', (100 * existing) / income, '%'),
          row('With proposed payment', (100 * (existing + additional)) / income, '%'),
          row('Combined monthly payments', existing + additional),
        ],
      };
    },
  }),
  scenario({
    id: 'dscr',
    group: 'Ratios',
    label: 'Debt service coverage',
    inputs: [
      field('cash', 'Annual cash available for debt service', -amountLimit),
      field('principal', 'Annual principal due'),
      field('interest', 'Annual interest due'),
    ],
    formula:
      'Divide annual cash available for debt service by principal and interest due over the same year.',
    calculate({ cash, principal, interest }) {
      const debt = principal + interest;
      if (debt === 0)
        throw new Error('Enter a positive principal or interest payment to measure coverage.');
      return {
        rows: [
          row('Coverage ratio', cash / debt, '×'),
          row('Annual debt service', debt),
          row('Cash after debt service', cash - debt),
        ],
      };
    },
  }),
  scenario({
    id: 'ltv',
    group: 'Ratios',
    label: 'Loan to value',
    inputs: [
      principal,
      field('collateral', 'Appraised collateral value', 0.01),
      field('other', 'Other loans on this collateral'),
    ],
    formula:
      'Divide loan balance by appraised collateral value and multiply by 100. Combined loan to value includes the other loans secured by the same asset.',
    calculate({ principal, collateral, other }) {
      return {
        rows: [
          row('Loan to value', (100 * principal) / collateral, '%'),
          row('Combined loan to value', (100 * (principal + other)) / collateral, '%'),
          row('Remaining equity', collateral - principal - other),
        ],
      };
    },
  }),
  scenario({
    id: 'fx',
    group: 'Payments',
    label: 'Currency conversion and fees',
    inputs: [
      field('amount', 'Amount sent', 0.01, amountLimit, 0.01, 'source'),
      field(
        'quote',
        'Target units per source unit',
        0.00000001,
        1_000_000,
        0.00000001,
        'target/source',
      ),
      rateField('percent', 'Fee on amount sent'),
      field('fixed', 'Flat fee', 0, amountLimit, 0.01, 'source'),
    ],
    formula:
      'Deduct the flat fee and percentage of the gross amount in source currency. Multiply the remainder by the supplied exchange rate. No live quote is used.',
    calculate({ amount, quote, percent, fixed }) {
      const fees = fixed + (amount * percent) / 100;
      if (fees >= amount) throw new Error('The fees must leave a positive amount to convert.');
      const received = (amount - fees) * quote;
      return {
        rows: [
          row('Amount received', received, 'target'),
          row('Total fees', fees, 'source'),
          row('Amount converted', amount - fees, 'source'),
          row('Effective exchange rate', received / amount, 'target/source'),
        ],
      };
    },
  }),
];
