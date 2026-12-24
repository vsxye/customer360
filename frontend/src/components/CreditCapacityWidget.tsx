import { useEffect, useState } from 'react';
import { formatValue, type CreditAssessment } from '../services/bankingWorkbenchApi';

const FIELDS = [
  ['monthly_income', 'Monthly income', 'MWK'],
  ['existing_obligations', 'Existing monthly obligations', 'MWK'],
  ['loan_amount', 'Proposed loan amount', 'MWK'],
  ['annual_rate', 'Annual interest rate', '%'],
  ['tenure_months', 'Tenure', 'months'],
] as const;
const METRICS = [
  ['monthly_income', 'Monthly income', false],
  ['existing_obligations', 'Monthly obligations', false],
  ['proposed_emi', 'Proposed EMI', false],
  ['current_foir', 'Current FOIR', true],
  ['projected_foir', 'Projected FOIR', true],
  ['stress_foir_20_percent_income_drop', 'FOIR after 20% income drop', true],
  ['warning_foir', 'Policy warning', true],
  ['foir_limit', 'Policy maximum', true],
  ['maximum_additional_emi', 'Maximum additional EMI', false],
  ['maximum_affordable_principal', 'Maximum affordable principal', false],
  ['residual_income_before_living_costs', 'Residual before living costs', false],
] as const;

export function CreditCapacityWidget({
  assessment,
  busy,
  onSimulate,
}: {
  assessment: CreditAssessment;
  busy: boolean;
  onSimulate: (prompt: string) => void;
}) {
  const [values, setValues] = useState<Record<string, string>>(() =>
    Object.fromEntries(FIELDS.map(([key]) => [key, String(assessment.inputs?.[key] ?? '')])),
  );
  useEffect(() => {
    setValues(
      Object.fromEntries(FIELDS.map(([key]) => [key, String(assessment.inputs?.[key] ?? '')])),
    );
  }, [assessment]);
  const [preferred, setPreferred] = useState<{ data: CreditAssessment; risk: boolean }>();
  const risk = assessment.risk;
  const showRisk = !!risk && (preferred?.data === assessment ? preferred.risk : assessment.focus === 'risk');
  return (
    <section
      className="assessment"
      aria-label="Credit and repayment capacity"
      style={{ padding: 16, overflowWrap: 'anywhere' }}
    >
      {risk && (
        <div className="review-selector">
          <button aria-pressed={!showRisk} onClick={() => setPreferred({ data: assessment, risk: false })}>
            Credit capacity
          </button>
          <button aria-pressed={showRisk} onClick={() => setPreferred({ data: assessment, risk: true })}>
            Repayment risk
          </button>
        </div>
      )}
      <h2>{showRisk ? 'Repayment risk review' : 'Credit & Repayment Capacity'}</h2>
      <p>
        {__C360_TEST_FIXTURE__ && assessment.source_mode === 'SYNTHETIC_DEMO'
          ? 'Synthetic Demo Data'
          : assessment.source_mode === 'HYPOTHETICAL'
            ? 'Hypothetical · unverified inputs'
            : assessment.source_mode === 'LOCAL_SNAPSHOT'
              ? 'Local PostgreSQL snapshot · verification incomplete'
              : assessment.source_mode === 'LIVE_EVIDENCE'
                ? 'Live Oracle evidence · human review required'
                : 'Evidence unavailable'}
      </p>
      {typeof assessment.snapshot_at === 'string' && <p>Source snapshot: {assessment.snapshot_at}</p>}
      <p>
        {assessment.policy_id} v{assessment.policy_version} · {assessment.policy_mode} · {assessment.currency}{' '}
        · {assessment.as_of_date}
      </p>
      {typeof assessment.income_source === 'string' && (
        <p style={{ opacity: 0.78, fontSize: '0.88em' }}>
          Income source: {assessment.income_source}
          {typeof assessment.obligation_source === 'string'
            ? ` · Obligations: ${assessment.obligation_source}`
            : ''}
        </p>
      )}
      {typeof assessment.income_source !== 'string' && typeof assessment.obligation_source === 'string' && (
        <p style={{ opacity: 0.78, fontSize: '0.88em' }}>
          Obligations source: {assessment.obligation_source}
        </p>
      )}
      {showRisk && risk ? (
        <>
          <p>
            <strong>{risk.scope}</strong>
          </p>
          <p>{risk.summary}</p>
          <ul className="review-list">
            {risk.checks.map((check) => (
              <li className={'check-' + check.state} key={check.label}>
                <div>
                  <strong>{check.label}</strong>
                  <small>{{ review: 'Review', unknown: 'Verify', observed: 'Observed' }[check.state]}</small>
                </div>
                <span>{check.detail}</span>
              </li>
            ))}
          </ul>
          <p>These checks describe the available records. They cannot establish a probability of default.</p>
        </>
      ) : (
        <>
          <p role="status">
            <strong>{assessment.status.replaceAll('_', ' ')}</strong>
          </p>
          {typeof assessment.explanation === 'string' && <p>{assessment.explanation.split('\n\n')[0]}</p>}
          <dl
            style={{
              display: 'grid',
              gridTemplateColumns: 'minmax(0, 1fr) auto',
              gap: 8,
              fontVariantNumeric: 'tabular-nums',
            }}
          >
            {METRICS.map(([key, label, percent]) => (
              <div key={key} style={{ display: 'contents' }}>
                <dt>{label}</dt>
                <dd style={{ margin: 0 }}>
                  {typeof assessment[key] === 'number'
                    ? `${percent ? '' : assessment.currency + ' '}${(assessment[key] as number).toLocaleString('en-US', { maximumFractionDigits: 2 })}${percent ? '%' : ''}`
                    : (key === 'proposed_emi' || key === 'projected_foir' || key === 'maximum_affordable_principal') &&
                        typeof assessment.monthly_income === 'number'
                      ? 'Enter loan terms'
                      : 'Not in Oracle'}
                </dd>
              </div>
            ))}
          </dl>
          {!!assessment.missing_fields?.length && (
            <p>Required: {assessment.missing_fields.map((key) => key.replaceAll('_', ' ')).join(', ')}.</p>
          )}
          {!!assessment.flags?.length && (
            <ul>
              {assessment.flags.map((flag) => (
                <li key={flag}>{flag.replaceAll('_', ' ')}</li>
              ))}
            </ul>
          )}
        </>
      )}
      {!!assessment.evidence?.length && (
        <details>
          <summary>Evidence provenance and recorded values</summary>
          <p>
            These source values are unverified. Income and expense frequency, effective dates and completeness
            must be established before they become monthly affordability inputs.
          </p>
          <ul>
            {assessment.evidence.map((item) => (
              <li key={item.source}>
                {item.source}: {item.records} records · {item.as_of_date ?? 'Date unknown'} ·{' '}
                {item.verified ? 'Verified' : 'Unverified'}
                {item.observations?.map((row, index) => (
                  <dl key={index}>
                    {Object.entries(row).map(([key, value]) => (
                      <div key={key}>
                        <dt>{key.replaceAll('_', ' ')}</dt>
                        <dd>{formatValue(value)}</dd>
                      </div>
                    ))}
                  </dl>
                ))}
              </li>
            ))}
          </ul>
        </details>
      )}
      <details>
        <summary>Edit hypothetical loan scenario</summary>
        <p>All entered values are assumptions in MWK, separate from live evidence.</p>
        <form
          onSubmit={(event) => {
            event.preventDefault();
            onSimulate(
              `Assume monthly income is MWK ${values.monthly_income}, existing monthly obligations are MWK ${values.existing_obligations}, loan amount is MWK ${values.loan_amount} at ${values.annual_rate}% for ${values.tenure_months} months.`,
            );
          }}
          style={{ display: 'grid', gap: 10 }}
        >
          {FIELDS.map(([key, label, unit]) => (
            <label key={key} style={{ display: 'grid', gap: 4 }}>
              {label} ({unit})
              <input
                type="number"
                required
                min={key === 'monthly_income' || key === 'loan_amount' || key === 'tenure_months' ? 1 : 0}
                max={key === 'tenure_months' ? 600 : key === 'annual_rate' ? 1000 : 1e15}
                step={key === 'tenure_months' ? 1 : '0.01'}
                value={values[key]}
                onChange={(event) => setValues((current) => ({ ...current, [key]: event.target.value }))}
              />
            </label>
          ))}
          <button type="submit" disabled={busy}>
            Recalculate hypothetical scenario
          </button>
        </form>
      </details>
      <p>
        <strong>No loan approval. Authorized human review required.</strong>
      </p>
    </section>
  );
}
