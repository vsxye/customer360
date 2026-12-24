import test from 'node:test';
import assert from 'node:assert/strict';
import { calculationDataset, calculationSummary } from '../src/services/calculationOutput.ts';
import { scenarios } from '../src/services/scenarios.ts';
import { operations } from '../src/services/operations.ts';
test('every financial tool generates a readable result and a unit-preserving table widget', () => {
  for (const tool of [...scenarios, ...operations]) {
    const result = { rows: [{ label: 'Payment', value: 123.45, unit: 'amount' }, { label: 'Rate', value: 5, unit: '%' }], note: 'Illustration' };
    const values = Object.fromEntries(tool.inputs.map(f => [f.key, f.min]));
    const ds = calculationDataset(tool, result, values);
    assert.equal(ds.rows[0].Estimate, 123.45);
    assert.equal(ds.rows[1].Unit, '%');
    assert.equal(ds.view, 'table');
    assert.match(ds.scope_note, /no database query/);
    assert.match(calculationSummary(tool, result), /Payment is 123.45/);
    assert.match(ds.description, /not verified bank records/);
  }
});
