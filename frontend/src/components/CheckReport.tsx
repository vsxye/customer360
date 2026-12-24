import { useState } from 'react';
import { createPortal } from 'react-dom';
import { ListChecks, ChevronRight } from 'lucide-react';
import { Dialog } from './Dialog';
import { reportChecks } from '../services/reportChecks';
import { chartFields, humanize, type Dataset } from '../services/bankingWorkbenchApi';

type Inputs = { entry: Dataset; rows: Dataset['rows']; columns: string[]; partial: boolean };

function CheckPanel({ entry, rows, columns, partial, close }: Inputs & { close: () => void }) {
  const { numbers } = chartFields({ ...entry, rows }, columns);
  const [measure, setMeasure] = useState('');
  const [limit, setLimit] = useState('');
  const field =
    numbers.find((n) => n === measure) ||
    numbers.find((n) => n === entry.analysis_measure || n === entry.primary_measure) ||
    numbers[0] ||
    '';
  const limited =
    partial || entry.source === 'partial' || !!(entry.row_limit && entry.rows.length >= entry.row_limit);
  const currencyField = [
    'currency',
    'ccy',
    'currency_code',
    'ccy_code',
    'acc_ccy',
    'ac_ccy',
    'account_currency',
    'transfer_ccy',
    'transfer_currency',
    'loan_currency',
    'unit',
  ].find((k) => rows.some((r) => k in r));
  const safeField = currencyField && !columns.includes(currencyField) && !field.endsWith('_lcy') ? '' : field;
  const checks = reportChecks(rows, columns, safeField, {
    partial: limited,
    threshold: limit.trim() && Number.isFinite(Number(limit)) ? Number(limit) : undefined,
  });
  return (
    <Dialog title="Report checks" close={close} large>
      <div className="tool-panel">
        <p>
          {entry.title} · {entry.as_of_date} · {rows.length} {limited ? 'filtered or limited' : 'returned'}{' '}
          rows
        </p>
        <small>
          Uses visible columns across all filtered pages, before chart sorting or top-N selection.
        </small>
        <div className="tool-fields">
          <label>
            Measure
            <select
              value={field}
              disabled={!field}
              onChange={(e) => {
                setMeasure(e.target.value);
                setLimit('');
              }}
            >
              {numbers.length ? (
                numbers.map((n) => (
                  <option key={n} value={n}>
                    {humanize(n)}
                  </option>
                ))
              ) : (
                <option>No numeric field</option>
              )}
            </select>
          </label>
          <label>
            Upper limit
            <input
              type="number"
              step="any"
              inputMode="decimal"
              disabled={!safeField}
              value={limit}
              placeholder="Optional"
              onChange={(e) => setLimit(e.target.value)}
            />
          </label>
        </div>
        {field && !safeField && <p>Show the currency column to enable numeric checks.</p>}
        <div className="check-lines">
          {checks.map((c) => (
            <details key={c.id} data-state={c.state}>
              <summary>
                <ChevronRight size={15} />
                <strong>{c.title}</strong>
                <span>{c.summary}</span>
              </summary>
              {c.details.map((d, i) => (
                <p key={i}>{d}</p>
              ))}
            </details>
          ))}
        </div>
      </div>
    </Dialog>
  );
}

export function CheckReport(props: Inputs) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        className="quiet"
        aria-label="Report checks"
        title="Report checks"
        onClick={() => setOpen(true)}
      >
        <ListChecks size={15} />
        Checks
      </button>
      {open && createPortal(<CheckPanel {...props} close={() => setOpen(false)} />, document.body)}
    </>
  );
}
