import type { Dataset } from './bankingWorkbenchApi';
import type { Scenario, ScenarioResult } from './scenarios';
export function calculationSummary(tool: Scenario, result: ScenarioResult): string {
  return `${tool.label}: ${result.rows.map(r => `${r.label} is ${r.value.toLocaleString('en-US', { maximumFractionDigits: r.unit === 'target/source' ? 8 : r.unit === '%' || r.unit === 'percentage points' ? 4 : 2 })} ${r.unit === 'amount' ? '(input currency)' : r.unit}`).join('; ')}. ${result.note || ''} Calculated estimates from your inputs, not verified bank records or loan approval.`;
}
export function calculationDataset(tool: Scenario, result: ScenarioResult, values: Record<string, number>): Dataset {
  return {
    id: `calc-${tool.id}-${Date.now()}`, title: tool.label, tool: 'financial-calculator',
    source: 'partial', scope: 'Entered scenario', as_of_date: new Date().toISOString().slice(0, 10),
    description: calculationSummary(tool, result),
    scope_note: 'Calculated from entered values; no database query. ' + tool.inputs.map(f => `${f.label}: ${values[f.key]} ${f.unit}`).join('; '),
    rows: result.rows.map(r => ({ Measure: r.label, Estimate: r.value, Unit: r.unit === 'amount' ? 'input currency' : r.unit })),
    view: result.rows.length >= 2 ? 'bar' : 'table', primary_measure: 'Estimate', is_custom: true,
  };
}
