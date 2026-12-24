import assert from 'node:assert/strict';
import test from 'node:test';
import { actions, declinedEdit, greeting, isDisplayCommand, layout, normal } from './commands.ts';

const style = {
  colors: { red: '#dc2626', yellow: '#ca8a04', gold: '#b45309', blue: '#2563eb', 'royal blue': '#1d4ed8' },
  terms: { pls: 'please', yelow: 'yellow', yelllow: 'yellow', nw: 'now', grphs: 'graphs', chrts: 'charts' },
  targets: [
    ['npl', ['ceo-npl-segment']],
    ['cost to income', ['ceo-cost-income']],
  ],
  presets: { ocean: ['#0f172a', '#0891b2', '#5eead4'] },
};
const active = [
  { id: 'ceo-npl-segment', title: 'NPL Ratios by Segment', tile_id: 'tile-1' },
  { id: 'ceo-cost-income', title: 'Cost to Income Ratio', tile_id: 'tile-2' },
];

test('CEO follow-ups select every intended tile without changing the view', () => {
  for (const [prompt, kind, color] of [
    ['show all widgets in red', 'widgets', 'red'],
    ['sure, can u make them yellow now', 'previous', 'yellow'],
    ['make all of them yellow', 'widgets', 'yellow'],
    ['make each of them yellow', 'widgets', 'yellow'],
    ['make all of the graphs yellow', 'charts', 'yellow'],
    ['make all the charts yellow', 'charts', 'yellow'],
    ['showallwidgetsinred', 'widgets', 'red'],
    ['makeallthechartsred', 'charts', 'red'],
    ['pls turn all_of_the_grphs yelow nw!', 'charts', 'yellow'],
    ['could u make these ones royal blue?', 'previous', 'royal blue'],
    ['give me red charts', 'charts', 'red'],
    ['apply blue to all panels', 'widgets', 'blue'],
    ['make every single one of them yellow', 'widgets', 'yellow'],
    ['ALL-CHRTS: YELLLOW', 'charts', 'yellow'],
  ]) {
    const changes = actions(prompt, style, active);
    assert.equal(changes.length, 1, prompt);
    const [change] = changes;
    assert.equal(change.type, 'set_all_colors', prompt);
    assert.equal(change.scope, 'all', prompt);
    assert.equal(change.target_kind, kind, prompt);
    assert.equal(change.color_name, color, prompt);
    assert.equal(change.color, style.colors[color], prompt);
    assert.equal(change.chart_type, undefined, prompt);
  }
});

test('singular, named, duplicated, missing and report-plus-color targets stay scoped', () => {
  const paint = (text, widgets = active) => actions(text, style, widgets)[0];
  assert.equal(paint('turn it red').scope, 'latest');
  assert.deepEqual(paint('make cost to income yellow').target_ids, ['tile-2']);
  assert.deepEqual(paint('change only the NPL Ratios by Segment chart to red').target_ids, ['tile-1']);
  const duplicate = [...active, { ...active[0], tile_id: 'another' }];
  assert.deepEqual(paint('paint NPL red', duplicate).target_ids, []);
  assert.deepEqual(paint('paint all NPL graphs red', duplicate).target_ids, ['tile-1', 'another']);
  assert.deepEqual(paint('paint NPL red', active.slice(1)).target_ids, []);
  const combined = paint('show Cost to Income Ratio in red');
  assert.equal(combined.scope, 'latest');
  assert.equal(combined.color_name, undefined);
  assert.equal(paint('apply ocean gradient inside the bars').type, 'set_gradient');
});

test('greetings and non-commands do not send a chart mutation', () => {
  assert.equal(greeting('hi'), 'hi');
  assert.equal(greeting('hello, show NPL by branch'), 'hello, ');
  assert.equal(greeting('high interest accounts'), undefined);
  for (const prompt of [
    "don't make all charts red",
    'make all widgets except NPL yellow',
    'never paint them blue',
    'all in red except one',
  ]) {
    assert.ok(declinedEdit(prompt, style));
    assert.deepEqual(actions(prompt, style, active), []);
  }
  for (const prompt of [
    'show all widgets',
    'what are gold loans?',
    'show red flags in deposits',
    'is the branch in the red?',
    'show me all loans',
    'which accounts are in red?',
    'close this account',
    'please remove the last payment',
    'unmask sensitive fields',
  ])
    assert.deepEqual(actions(prompt, style, active), [], prompt);
});

test('polite actions take the same local path as direct commands', () => {
  for (const [text, expected] of [
    [
      'can you add a horizontal ocean gradient to every graph',
      { type: 'set_gradient', scope: 'all', direction: 'horizontal', palette: style.presets.ocean },
    ],
    ['apply a vertical ocean gradient', { type: 'set_gradient', scope: 'latest', direction: 'vertical' }],
    [
      'could you add a blue to red gradient',
      { type: 'set_gradient', palette: [style.colors.blue, style.colors.red] },
    ],
    ['can you color series 2 red', { type: 'set_series_color', series_index: 1 }],
    ['could you render it as a doughnut chart?', { type: 'set_chart_type', chart_type: 'donut' }],
    ['can you render this graph as a tabular view?', { type: 'set_chart_type', chart_type: 'table' }],
    [
      'could you display the gridlines on all charts',
      { type: 'set_chart_option', scope: 'all', option: 'showGrid', value: true },
    ],
    [
      'hide the data labels on the NPL chart',
      { type: 'set_chart_option', scope: 'widgets', option: 'showLabels', value: false },
    ],
    ['please only show top 5 items', { type: 'set_chart_option', scope: 'latest', option: 'topN', value: 5 }],
    ['can you limit the chart to 99 items?', { type: 'set_chart_option', option: 'topN', value: 50 }],
    ['can u rename this chart to Portfolio Summary', { type: 'rename_widget', value: 'Portfolio Summary' }],
    ['could you remove this chart please?', { type: 'remove_widget', scope: 'latest' }],
    ['can you disable animations', { type: 'set_accessibility', key: 'reducedMotion', value: true }],
    ['enable animations', { type: 'set_accessibility', key: 'reducedMotion', value: false }],
    ['apply a colorful palette to all charts', { type: 'set_palette', scope: 'all', load_all: false }],
    ['could you mask sensitive fields?', { type: 'set_pii_mask', value: true }],
  ]) {
    const list = actions(text, style, active);
    assert.ok(isDisplayCommand(normal(text, style)), text);
    assert.equal(list.length, 1, text);
    for (const [key, value] of Object.entries(expected)) assert.deepEqual(list[0][key], value, text);
  }
  assert.equal(layout('can u jump to the treasury dashboard')?.dashboard_id, 'cfo');
  assert.equal(layout('jump to the Customer 360 tab')?.dashboard_id, 'customer-360');
});

test('mixed data and view requests still require report retrieval', () => {
  for (const text of [
    'show Cost to Income Ratio in red',
    'display loans as a line chart',
    'render this month’s revenue as a bar chart',
    'show only top 5 branches by fees',
    'add a deposit report with a blue to red gradient',
    'can you show the legend and then show NPL ratios?',
    'switch to a bar chart and load deposits',
  ]) {
    assert.equal(isDisplayCommand(normal(text, style)), false, text);
    assert.equal(layout(normal(text, style)), undefined, text);
    assert.ok(
      actions(text, style, active).every((change) => !change.target_kind && !change.color_name),
      text,
    );
  }
});
