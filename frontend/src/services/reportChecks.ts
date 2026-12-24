// Local review of the visible projection only. No actions, policy scores or remote requests.
export type ReportCheck = {
  id: string;
  title: string;
  summary: string;
  details: string[];
  state: 'ok' | 'review' | 'unknown';
};

export type ReportCheckOptions = {
  partial?: boolean;
  threshold?: number;
  /** Fixed unit confirmed by report metadata, used when no row currency is projected. */
  currency?: string;
  currencyField?: string;
};

type Group = { label: string; observations: { value: number; position: number }[] };
type Row = Record<string, unknown>;
const numeric = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const read = (row: Row, key: string) => (Object.hasOwn(row, key) ? row[key] : undefined);
const missing = (v: unknown) =>
  v == null || (typeof v === 'string' && !v.trim()) || (typeof v === 'number' && !Number.isFinite(v));
const display = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 6 });
const format = (v: number) => (v !== 0 && Math.abs(v) < 1e-6 ? v.toExponential(3) : display.format(v || 0));
const code = (v: unknown) =>
  typeof v === 'string' && /^[a-z]{3}$/i.test(v.trim()) ? v.trim().toUpperCase() : '';
const positions = (indexes: number[]) =>
  indexes.length ? ' · row ' + indexes.slice(0, 5).join(', ') + (indexes.length > 5 ? ' …' : '') : '';

// Linear interpolation at (n - 1) × p, including the even-sample median.
function quantile(sorted: number[], p: number) {
  const at = (sorted.length - 1) * p;
  const lo = Math.floor(at);
  return sorted[lo] + (sorted[Math.ceil(at)] - sorted[lo]) * (at - lo);
}

// Compensated summation reduces rounding error for signed values of different magnitudes.
function sum(values: number[]) {
  let result = 0,
    adjustment = 0;
  for (const value of values) {
    const update = result + value;
    adjustment += Math.abs(result) >= Math.abs(value) ? result - update + value : value - update + result;
    result = update;
  }
  return result + adjustment;
}

// Sum the displayed decimal inputs as integers at a common scale. This avoids
// rendering an offsetting 0.1 + 0.2 − 0.3 as a tiny nonzero balance.
function signedTotal(values: number[]) {
  const parts = values.map((value) => {
    const [base, exponent = '0'] = String(value).split('e');
    const [whole, fraction = ''] = base.split('.');
    return { coefficient: BigInt(whole + fraction), scale: fraction.length - Number(exponent) };
  });
  const scale = parts.reduce((max, part) => Math.max(max, part.scale), 0);
  const total = parts.reduce(
    (total, part) => total + part.coefficient * 10n ** BigInt(scale - part.scale),
    0n,
  );
  return Number(String(total) + 'e-' + scale);
}

const currencyNames =
  /^(currency|ccy|currency_code|ccy_code|acc_ccy|ac_ccy|account_currency|transfer_ccy|transfer_currency|loan_currency)$/i;
const nonMoney =
  /(?:^|_)(pct|percent|percentage|rate|ratio|bps|share|count|accounts|loans|transactions|customers|days|months|year|month|rank|score|age|units|number|quantity|volume|frequency|points|tenure|utilisation|utilization)(?:_|$)/i;
// The catalog's cash flow and net-position aliases already refer to local amounts.
const localMoney =
  /(?:^|_)(?:lcy|local_currency)(?:_|$)|^(inflow|outflow|total_assets|total_liabilities|net_position)$/i;

export function reportChecks(
  rows: readonly Row[],
  columns: readonly string[],
  field: string,
  options: ReportCheckOptions = {},
): ReportCheck[] {
  const checks: ReportCheck[] = [];
  const keys = [...new Set(columns)];
  const coverage =
    (options.partial ? 'Partial sample · ' : '') +
    rows.length +
    ' visible ' +
    (rows.length === 1 ? 'row' : 'rows');
  function add(id: string, title: string, summary: string, details: string[], state: ReportCheck['state']) {
    checks.push({
      id,
      title,
      summary: coverage + ' · ' + summary,
      details,
      state: options.partial && state === 'ok' ? 'unknown' : state,
    });
  }

  const blanks = new Map<string, number>();
  const seen = new Set<string>();
  const repeats: number[] = [];
  for (const [i, row] of rows.entries()) {
    // Do not serialize the full row. Hidden fields cannot affect a match.
    const cells = keys.map((key) => {
      const value = read(row, key);
      if (!missing(value)) return value;
      blanks.set(key, (blanks.get(key) ?? 0) + 1);
      return null;
    });
    if (
      cells.every((v) => v === null) ||
      cells.some((v) => v !== null && !['string', 'number', 'boolean'].includes(typeof v))
    )
      continue;
    const fingerprint = JSON.stringify(cells);
    if (seen.has(fingerprint)) repeats.push(i + 1);
    else seen.add(fingerprint);
  }
  const empty = !rows.length || !keys.length;
  const missingCount = [...blanks.values()].reduce((a, b) => a + b, 0);
  add(
    'missing',
    'Missing cells',
    empty ? 'No cells to inspect' : missingCount + ' of ' + keys.length * rows.length + ' cells missing',
    [...blanks].map(([key, n]) => key.replaceAll('_', ' ') + ' · ' + n + ' missing'),
    empty ? 'unknown' : missingCount ? 'review' : 'ok',
  );
  add(
    'duplicates',
    'Repeated rows',
    !seen.size
      ? 'No comparable rows'
      : repeats.length + (repeats.length === 1 ? ' repeat' : ' repeats') + ' after the first occurrence',
    ['Compares visible columns only. Matching values can represent different records.' + positions(repeats)],
    !seen.size ? 'unknown' : repeats.length ? 'review' : 'ok',
  );

  const selected = keys.includes(field);
  const units = keys.filter((key) => currencyNames.test(key));
  const fixed = code(options.currency);
  const local = localMoney.test(field);
  const physicalUnit = keys.find((key) => /^unit$/i.test(key));
  const currencyKey =
    options.currencyField && options.currencyField !== physicalUnit
      ? options.currencyField
      : units.length === 1
        ? units[0]
        : undefined;
  const unitMissing = Boolean(options.currencyField && !keys.includes(options.currencyField));
  const ambiguous = !currencyKey && units.length > 1;
  const nonMonetary = nonMoney.test(field);
  const hasUnitColumn = Boolean(
    physicalUnit && /^(metric_value|value|earlier_value|later_value|delta)$/i.test(field),
  );
  const groups = new Map<string, Group>();
  const negatives: number[] = [];
  let excluded = 0;
  let usable = 0;
  const validRows = selected ? rows : [];
  for (const [i, row] of validRows.entries()) {
    const value = read(row, field);
    if (!numeric(value) || Math.abs(value) > Number.MAX_SAFE_INTEGER) {
      excluded++;
      continue;
    }
    usable++;
    if (value < 0) negatives.push(i + 1);
    if (unitMissing || ambiguous) {
      excluded++;
      continue;
    }
    const rowCurrency = currencyKey ? code(read(row, currencyKey)) : '';
    let label = rowCurrency || fixed || (/^mwk_/i.test(field) ? 'MWK' : '');
    if (currencyKey && !rowCurrency) {
      excluded++;
      continue;
    }
    if (local) {
      label = fixed || 'LCY';
      if (rowCurrency && rowCurrency !== label) label += ' · ' + rowCurrency + ' accounts';
    } else if (hasUnitColumn && physicalUnit) {
      const raw = read(row, physicalUnit);
      const unit = typeof raw === 'string' ? raw.trim().toUpperCase() : '';
      if (!/^(?:[A-Z]{3}|%|PERCENT|COUNT|DAYS|RATIO|BPS)$/.test(unit)) {
        excluded++;
        continue;
      }
      label = unit + (rowCurrency && rowCurrency !== unit ? ' · ' + rowCurrency + ' group' : '');
    } else if (nonMonetary) {
      label = (rowCurrency ? rowCurrency + ' group · ' : '') + (/pct|percent/i.test(field) ? '%' : 'units');
    }
    if (!label) {
      excluded++;
      continue;
    }
    const group = groups.get(label) ?? { label, observations: [] };
    group.observations.push({ value, position: i + 1 });
    groups.set(label, group);
  }
  const reason = empty
    ? 'No rows to inspect'
    : !selected
      ? 'Choose a visible numeric field'
      : unitMissing || ambiguous
        ? 'Choose a visible currency column'
        : 'No usable values with known units';
  const omitted = excluded
    ? [
        excluded +
          (excluded === 1 ? ' row' : ' rows') +
          ' excluded from grouped checks due to missing units or unusable numbers.',
      ]
    : [];
  const detail: Record<string, string[]> = {
    outliers: [],
    concentration: [],
    threshold: [],
    distribution: [],
    currency: [],
  };
  const limit = options.threshold;
  let unusual = 0,
    above = 0,
    largeGroups = 0,
    shares = 0,
    totals = 0;
  for (const { label, observations } of groups.values()) {
    const values = observations.map((o) => o.value).sort((a, b) => a - b);
    const n = values.length;
    const prefix = label + ' · ' + n + (n === 1 ? ' value' : ' values') + ' · ';
    detail.distribution.push(
      prefix +
        'min ' +
        format(values[0]) +
        ', median ' +
        format(quantile(values, 0.5)) +
        ', mean ' +
        format(sum(values) / n) +
        ', max ' +
        format(values[n - 1]),
    );
    if (n >= 4) {
      const q1 = quantile(values, 0.25),
        q3 = quantile(values, 0.75);
      const lower = q1 - 1.5 * (q3 - q1),
        upper = q3 + 1.5 * (q3 - q1);
      const outside = observations.filter((o) => o.value < lower || o.value > upper).map((o) => o.position);
      largeGroups++;
      unusual += outside.length;
      detail.outliers.push(
        prefix + outside.length + ' outside ' + format(lower) + ' to ' + format(upper) + positions(outside),
      );
    } else detail.outliers.push(prefix + 'need at least 4 values');
    if (n >= 4 && !nonMonetary && !hasUnitColumn) {
      const magnitudes = values.map(Math.abs).sort((a, b) => b - a);
      const total = sum(magnitudes);
      if (total > 0) {
        shares++;
        detail.concentration.push(
          prefix +
            format((100 * sum(magnitudes.slice(0, 3))) / total) +
            '% of absolute value in the three largest rows',
        );
      } else detail.concentration.push(prefix + 'zero absolute total');
    } else detail.concentration.push(prefix + 'requires at least four comparable monetary values');
    if (numeric(limit)) {
      const hits = observations.filter((o) => o.value > limit).map((o) => o.position);
      above += hits.length;
      detail.threshold.push(prefix + hits.length + ' above ' + format(limit) + positions(hits));
    }
    if (!nonMonetary && !hasUnitColumn) {
      const plus = sum(values.filter((v) => v > 0)),
        minus = sum(values.filter((v) => v < 0));
      if (Math.max(plus, -minus) > Number.MAX_SAFE_INTEGER) {
        detail.currency.push(prefix + 'subtotal exceeds safe display precision');
      } else {
        totals++;
        detail.currency.push(
          prefix +
            'positive ' +
            format(plus) +
            ', negative ' +
            format(minus) +
            ', net ' +
            format(signedTotal(values)),
        );
      }
    }
  }
  function grouped(id: string, title: string, summary: string, available: number, flag = false) {
    const state = flag ? 'review' : !available || excluded || available < groups.size ? 'unknown' : 'ok';
    add(id, title, groups.size ? summary : reason, [...detail[id], ...omitted], state);
  }
  if (largeGroups)
    detail.outliers.push(
      'The interquartile range (IQR) spans the middle 50% of values. Check observations beyond either quartile by more than 1.5 times that range.',
    );
  grouped(
    'outliers',
    'Unusual values',
    largeGroups ? unusual + ' outside the 1.5 × IQR fences' : 'Need at least four comparable values',
    largeGroups,
    unusual > 0,
  );
  add(
    'negative',
    'Negative values',
    usable ? negatives.length + ' below zero' : reason,
    [
      'A negative sign can be expected for some postings. Check the source convention.' +
        positions(negatives),
    ],
    !usable ? 'unknown' : negatives.length ? 'review' : usable < rows.length ? 'unknown' : 'ok',
  );
  grouped(
    'concentration',
    'Top-three concentration',
    shares ? 'Absolute share by currency' : 'Insufficient comparable monetary values',
    shares,
  );
  if (numeric(limit))
    grouped(
      'threshold',
      'Upper threshold',
      above + ' strictly above ' + format(limit),
      groups.size,
      above > 0,
    );
  else
    add(
      'threshold',
      'Upper threshold',
      'Set a numeric upper limit',
      ['A user-entered limit applies independently within each group.'],
      'unknown',
    );
  grouped('distribution', 'Distribution', 'Range and centre by unit', groups.size);
  if (totals)
    detail.currency.push(
      'Sums cover visible values only. Check for repeated balance dates before using them.',
    );
  grouped(
    'currency',
    'Currency subtotals',
    totals ? 'Signed amounts by currency' : 'Choose an amount with a known currency',
    totals,
  );
  return checks;
}
