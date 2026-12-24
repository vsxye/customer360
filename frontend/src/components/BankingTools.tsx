import { useState, type FormEvent } from 'react';
import { createPortal } from 'react-dom';
import { Calculator } from 'lucide-react';
import { Dialog } from './Dialog';
import { scenarios, type Scenario, type ScenarioResult } from '../services/scenarios';
import { operations } from '../services/operations';
import '../tools.css';

const tools = [...scenarios, ...operations];
const units = (s: string) => (s === 'amount' ? '' : s);
const number = (n: number, unit = '') =>
  n.toLocaleString('en-US', {
    maximumFractionDigits: unit === 'target/source' ? 8 : ['%', 'percentage points'].includes(unit) ? 4 : 2,
    minimumFractionDigits: unit === 'months' ? 0 : 2,
  });
type Outcome = { result: ScenarioResult; values: Record<string, number> };

function Estimate({ tool }: { tool: Scenario }) {
  const [current, setCurrent] = useState<Outcome>();
  const [baseline, setBaseline] = useState<Outcome>();
  const [error, setError] = useState('');
  function calculate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const values = Object.fromEntries(
      tool.inputs.map(({ key }) => [key, data.get(key) ? Number(data.get(key)) : NaN]),
    );
    try {
      const result = tool.calculate(values);
      if (result.rows.some((row) => !Number.isFinite(row.value)))
        throw new Error('Try a smaller amount or shorter period.');
      setCurrent({ result, values });
      setError('');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Check the inputs.');
      setCurrent(undefined);
    }
  }
  return (
    <>
      <form
        autoComplete="off"
        onSubmit={calculate}
        onInput={() => {
          setCurrent(undefined);
          setError('');
        }}
        onReset={() => {
          setCurrent(undefined);
          setBaseline(undefined);
          setError('');
        }}
      >
        <div className="tool-fields">
          {tool.inputs.map((field) => (
            <label key={field.key}>
              <span>
                {field.label}{' '}
                <small>{field.label.toLowerCase().includes(field.unit) ? '' : units(field.unit)}</small>
              </span>
              <input
                type="number"
                aria-label={field.label}
                inputMode="decimal"
                required
                name={field.key}
                min={field.min}
                max={field.max}
                step={field.step}
              />
            </label>
          ))}
        </div>
        <p>{tool.formula}</p>
        {error && <p role="alert">{error}</p>}
        <footer>
          <button type="reset">Reset</button>
          <button type="submit" className="primary">
            Calculate
          </button>
        </footer>
      </form>
      {baseline && (
        <details>
          <summary>Baseline inputs</summary>
          <dl>
            {tool.inputs.map(({ key, label, unit }) => (
              <div key={key}>
                <dt>{label}</dt>
                <dd>
                  {number(baseline.values[key], unit)} {units(unit)}
                </dd>
              </div>
            ))}
          </dl>
        </details>
      )}
      {current && (
        <div className="tool-output" aria-live="polite">
          <div className="table-scroll">
            <table aria-label="Calculation results">
              <thead>
                <tr>
                  <th>Measure</th>
                  {baseline && <th>Baseline</th>}
                  <th>Estimate</th>
                  {baseline && <th>Change</th>}
                </tr>
              </thead>
              <tbody>
                {current.result.rows.map(({ label, value, unit }) => {
                  const before = baseline?.result.rows.find(
                    (r) => r.label === label && r.unit === unit,
                  )?.value;
                  return (
                    <tr key={label}>
                      <th scope="row">{label}</th>
                      {baseline && (
                        <td>{before === undefined ? '—' : number(before, unit) + ' ' + units(unit)}</td>
                      )}
                      <td>
                        {number(value, unit)} {units(unit)}
                      </td>
                      {baseline && (
                        <td>
                          {before === undefined
                            ? '—'
                            : number(value - before, unit) + ' ' + (unit === '%' ? 'pp' : units(unit))}
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {current.result.note && <small>{current.result.note}</small>}
          {!!current.result.schedule?.length && (
            <details>
              <summary>Repayment schedule</summary>
              <div className="table-scroll">
                <table aria-label="Repayment schedule">
                  <thead>
                    <tr>
                      {['Month', 'Opening', 'Payment', 'Principal', 'Interest', 'Closing'].map((x) => (
                        <th key={x}>{x}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {current.result.schedule.map((r) => (
                      <tr key={r.month}>
                        <th scope="row">{r.month}</th>
                        {[r.opening, r.payment, r.principal, r.interest, r.closing].map((n, i) => (
                          <td key={i}>{number(n)}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
          )}
          <button type="button" onClick={() => setBaseline(baseline ? undefined : current)}>
            {baseline ? 'Clear baseline' : 'Use as baseline'}
          </button>
        </div>
      )}
    </>
  );
}
function ToolsPanel({ close }: { close: () => void }) {
  const [tool, select] = useState(tools[0]);
  return (
    <Dialog title="Banking tools" close={close} large>
      <div className="tool-panel">
        <select
          aria-label="Calculator"
          value={tool.id}
          onChange={(e) => select(tools.find((t) => t.id === e.target.value)!)}
        >
          {[...new Set(tools.map((t) => t.group))].map((group) => (
            <optgroup label={group} key={group}>
              {tools
                .filter((t) => t.group === group)
                .map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.label}
                  </option>
                ))}
            </optgroup>
          ))}
        </select>
        <small>Illustrative estimates · Use one currency unless converting. Closing clears inputs.</small>
        <Estimate key={tool.id} tool={tool} />
      </div>
    </Dialog>
  );
}
export function BankingTools() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" aria-label="Banking tools" title="Banking tools" onClick={() => setOpen(true)}>
        <Calculator />
        <span>Tools</span>
      </button>
      {open && createPortal(<ToolsPanel close={() => setOpen(false)} />, document.body)}
    </>
  );
}
