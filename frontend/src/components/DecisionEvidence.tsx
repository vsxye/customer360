import { useState } from 'react';
import { BookOpenCheck, FileSearch, ListChecks, ScanEye } from 'lucide-react';
import type { Turn } from '../services/workspace';
import { humanize } from '../services/bankingWorkbenchApi';
import { Dialog } from './Dialog';

function label(source: string) {
  if (__C360_TEST_FIXTURE__ && (source === 'demo-reporting' || source === 'SYNTHETIC_DEMO')) return 'Synthetic Demo Data';
  if (source === 'postgres-snapshot' || source === 'LOCAL_SNAPSHOT') return 'PostgreSQL snapshot';
  if (source === 'oracle-thin') return 'Oracle';
  return humanize(source.toLowerCase());
}

export function DecisionEvidence({ turn }: { turn?: Turn }) {
  const [open, setOpen] = useState(false);
  if (!turn || !turn.evidence?.length) return null;
  const records = turn.evidence;
  const trace = turn.trace || [];
  const checked = (name: string) => trace.some((step) => step.node === name && step.status === 'ok');
  const selection = () => {
    if (checked('qwen_route')) return 'The local Qwen model chose from a restricted shortlist. The reporting engine supplied the values.';
    if (checked('intent_model')) return 'The trained desk classifier and local report ranking agreed on the report. The reporting engine supplied the values.';
    if (checked('report_phrase')) return 'The wording matched an approved report phrase for this desk. The reporting engine supplied the values.';
    if (checked('report_scope')) return 'The specialist matched the requested measure and scope to an approved report for this desk.';
    if (checked('local_rank')) return 'Local banking vocabulary and report matching identified the report. The reporting engine supplied the values.';
    if (__C360_TEST_FIXTURE__ && checked('preview_review')) return 'The browser used the offline catalog to select the matching synthetic reports.';
    return 'The specialist matched this request to approved reports using local routing rules and catalog retrieval.';
  };
  const noReportValues = (turn.method === 'matched' || turn.method === 'selection') &&
    records.every((item) => !item.rows || item.source === 'unavailable' || item.source === 'unsupported');
  const method = noReportValues
    ? 'No report values were returned. Check the source and reporting period before drawing conclusions.'
    : turn.method === 'scenario'
      ? 'The application applied the example policy to the supplied terms. No customer history was used.'
      : turn.method === 'assessment'
        ? 'The credit workflow checked income, repayment evidence and missing inputs. The figures and flags come from fixed calculations and evidence rules.'
        : turn.method === 'selection'
          ? 'The selected widgets determined the reports. The application read their results and calculated the displayed summaries.'
          : selection();
  const actions = [...new Set(records.map((item) => item.action))];
  return (
    <>
      <button className="evidence-trigger" onClick={() => setOpen(true)} aria-haspopup="dialog">
        <FileSearch size={15} />
        Analysis &amp; evidence
      </button>
      {open && (
        <Dialog title="Analysis & evidence" close={() => setOpen(false)} large>
          <div className="decision-proof">
            <div className="proof-about">
              <div>
                <span className="eyebrow">{turn.agent?.name || 'Report review'}</span>
                <h3>How AI helped</h3>
              </div>
              <time dateTime={turn.at}>{new Date(turn.at).toLocaleString()}</time>
              <p>
                {method}{' '}
                {checked('handoff') && 'Additional dashboard specialists checked the requested reports.'}
              </p>
              <small>Request · {turn.question.label || turn.question.prompt}</small>
              {turn.agent && (
                <small>
                  Retriever · {turn.agent.model}
                  {checked('qwen_route') &&
                    turn.agent.language_model &&
                    ' · Router ' + turn.agent.language_model}
                </small>
              )}
              {turn.audit && <small>Bank audit · {turn.audit}</small>}
            </div>
            <div className="proof-body">
              <section>
                <h3>
                  <ScanEye size={17} />
                  Descriptive analysis
                </h3>
                <p>What the report showed at the time of the request</p>
                {records.map((item, i) => (
                  <article key={i}>
                    <strong>{item.title}</strong>
                    <p>{item.observation}</p>
                    <small>
                      {label(item.source)} · {item.day} · {humanize(item.scope)} · {item.rows}{' '}
                      {item.rows === 1 ? 'record' : 'records'}
                    </small>
                    <small>
                      {item.tool}
                      {item.snapshot && ' · Snapshot ' + item.snapshot}
                    </small>
                  </article>
                ))}
              </section>
              <section>
                <h3>
                  <ListChecks size={17} />
                  Prescriptive analysis
                </h3>
                <p>Checks for the reviewer</p>
                <ol>
                  {actions.map((action) => (
                    <li key={action}>{action}</li>
                  ))}
                </ol>
                {!!trace.length && (
                  <>
                    <h3>
                      <BookOpenCheck size={17} />
                      Review steps
                    </h3>
                    <ul>
                      {trace.map(({ node, detail, status }, i) => (
                        <li key={node + i}>
                          <strong>
                            {humanize(node)} · {humanize(status)}
                          </strong>
                          <div>{detail}</div>
                        </li>
                      ))}
                    </ul>
                  </>
                )}
                <p>
                  These observations reflect the original query. Refresh a report to verify current values.
                  Any lending or account action requires authorized human review.
                </p>
              </section>
            </div>
          </div>
        </Dialog>
      )}
    </>
  );
}
