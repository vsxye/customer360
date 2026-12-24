import assert from 'node:assert/strict';
import test from 'node:test';
import { applyRowFilters } from '../src/services/filters.ts';
import { fetchJson, makeChart } from '../src/services/bankingWorkbenchApi.ts';
import { actions as displayActions } from '../preview/commands.ts';

test('filtering preserves identifiers, missing values, and numeric semantics', () => {
  const rows = [
    { code: '001', n: null },
    { code: '1', n: 1000 },
    { code: '2', n: -1 },
  ];
  const filter = (column, op, value) => applyRowFilters(rows, [{ column, op, value }], '');
  assert.deepEqual(filter('code', 'eq', '001'), [rows[0]]);
  assert.deepEqual(filter('n', 'lt', '0'), [rows[2]]);
  assert.deepEqual(filter('n', 'lt', 'xyz'), []);
  assert.deepEqual(filter('n', 'gte', '1,000'), [rows[1]]);
  assert.deepEqual(filter('n', 'neq', '1000'), [rows[2]]);
});

test('charts cannot combine native currencies or render invalid pie values', () => {
  const chart = (rows, type = 'bar') =>
    makeChart('metric', { rows }, Object.keys(rows[0]), { chartTypeOverride: type });
  const rows = [
    { product: 'A', currency: 'MWK', amount: 0 },
    { product: 'B', currency: 'MWK', amount: -2 },
  ];
  assert.equal(chart(rows, 'donut'), null);
  assert.equal(
    chart(
      rows.map((r) => ({ ...r, amount: 0 })),
      'donut',
    ),
    null,
  );
  assert.equal(chart(rows).series[0].data[1], -2);
  assert.equal(chart([rows[0], { ...rows[1], currency: 'USD' }]), null);
  assert.equal(chart([rows[0], { ...rows[1], currency: null }]), null);
  assert.equal(chart([{ ...rows[0], balance_lcy: 1 }]).labels.length, 1);
});

import {
  applyResult,
  choiceQuestion,
  pendingAccountTurn,
  eligibleAccounts,
  resumeQuestion,
  handoff,
  emptyWorkspace,
  expectsVisual,
  savedQuestion,
  moveEntry,
} from '../src/services/workspace.ts';

function result(overrides = {}) {
  return {
    context: emptyWorkspace().context,
    presentation: 'canvas',
    summary: 'Results',
    datasets: { a: { id: 'a', rows: [{ count: 1 }], title: 'Accounts' } },
    widget_ids: ['a'],
    as_of_date: '2025-12-31',
    ...overrides,
  };
}
test('questions stay inline and explicit charts use the grid', () => {
  assert.equal(expectsVisual({ prompt: 'Show me why revenue fell' }), false);
  assert.equal(expectsVisual({ prompt: 'Show monthly repayments as a chart' }), true);
  assert.equal(expectsVisual({ prompt: 'Show accounts as a table in chat' }), false);
  const ws = applyResult(
    emptyWorkspace(),
    result({ presentation: 'chat' }),
    { prompt: 'What are my balances?' },
    't',
  );
  assert.equal(ws.entries.length, 0);
  assert.equal(ws.turns[0].datasets[0].id, 'a');
});
test('raw account references stay out of saved prompts and widget refreshes', () => {
  const context = {
    ...emptyWorkspace().context,
    account_id: 'token',
    masked_account: '••••4321',
    cif: '123',
  };
  for (const prompt of [
    'Show account no. 987654321',
    'Account Number: 987654321',
    'Show DEMO-AC-001-01',
    'loan account 987654321',
  ]) {
    const ws = applyResult(emptyWorkspace(), result({ context }), { prompt }, 't');
    assert.doesNotMatch(JSON.stringify(ws), /987654321|DEMO-AC/);
    assert.equal(ws.entries[0].question.account_id, 'token');
    assert.match(ws.turns[0].question.label, /••••4321/);
  }
  assert.equal(
    savedQuestion({ prompt: 'Show account balance for 2025' }).prompt,
    'Show account balance for 2025',
  );
});
test('confirmed scope switches clear prior results, turns and filters', () => {
  const ws = emptyWorkspace();
  ws.context.cif = '1';
  ws.entries = [{ tile: 'private' }];
  ws.turns = [{ text: 'old answer' }];
  const next = applyResult(ws, result({ context: { ...ws.context, cif: '2' } }), { prompt: 'CIF 2' }, 't');
  assert.equal(next.entries.length, 1);
  assert.equal(next.turns.length, 1);
  assert.doesNotMatch(JSON.stringify(next), /private|old answer/);
});
test('targeted style changes preserve data and leave unrelated widgets untouched', () => {
  const ws = emptyWorkspace();
  ws.entries = [
    { tile: 'first', id: 'a', rows: [{ x: 1 }] },
    { tile: 'last', id: 'b' },
  ];
  const actions = [
    { type: 'set_widget_color', scope: 'widgets', target_ids: ['a'], color: '#123456' },
    { type: 'set_background', color: '#aa6699' },
  ];
  const next = applyResult(
    ws,
    result({ presentation: 'chat', datasets: {}, ui_actions: actions }),
    { prompt: 'Style' },
    't',
  );
  assert.equal(next.entries[0].colorOverride, '#123456');
  assert.equal(next.entries[0].rows, ws.entries[0].rows);
  assert.equal(next.entries[1], ws.entries[1]);
  assert.equal(next.background, '#aa6699');
  assert.equal(moveEntry(next.entries, 1, 0)[0].id, 'b');
});

const ceoStyle = {
  colors: { red: '#dc2626', yellow: '#ca8a04' },
  terms: {},
  presets: {},
  targets: [['npl', ['ceo-npl-segment']]],
};

function ceoOverview() {
  const rows = [{ branch: 'North', amount: 15 }, { branch: 'South', amount: 23 }];
  const datasets = {
    'ceo-yoy-pnl': { title: 'Year-over-year Profit and Loss', rows },
    'ceo-npl-segment': { title: 'NPL Ratios by Segment', rows },
    'ceo-cost-income': { title: 'Cost to Income Ratio', rows },
    'ceo-top-branches': { title: 'Top 5 Branches by Fees and Commission', rows },
  };
  const context = { ...emptyWorkspace().context, currency: 'MWK' };
  const initial = applyResult(
    emptyWorkspace(), result({ context, datasets, widget_ids: Object.keys(datasets) }),
    { prompt: 'Show dashboard' }, 'overview', true,
  );
  const id = 'ceo-cost-income';
  return applyResult(
    initial, result({ context, datasets: { [id]: datasets[id] }, widget_ids: [id] }),
    { prompt: 'Show Cost to Income Ratio' }, 'ratio',
  );
}

function recolor(state, prompt, presentation = 'chat') {
  const targets = state.entries.map(({ id, title, tile }) => ({ id, title, tile_id: tile }));
  const ui_actions = displayActions(prompt, ceoStyle, targets);
  assert.equal(ui_actions.length, 1, prompt);
  return applyResult(
    state,
    result({
      datasets: {}, widget_ids: [], context: state.context, as_of_date: state.as_of_date,
      presentation, ui_actions,
    }),
    { prompt }, 'style',
  );
}

test('CEO style follow-ups remember the whole group across an inline report and preserve scope', () => {
  const initial = ceoOverview();
  const before = structuredClone(initial);
  const red = recolor(initial, 'show all widgets in red');
  assert.match(red.turns.at(-1).text, /all 4 widgets to red/i);
  const id = 'ceo-yoy-pnl';
  const inline = applyResult(
    red,
    result({
      presentation: 'chat', context: red.context, widget_ids: [id], datasets: { [id]: red.entries[0] },
    }),
    { prompt: 'Year-over-year Profit and Loss' }, 'inline',
  );
  const yellow = recolor(inline, 'sure, can u make them yellow now');
  const again = recolor(yellow, 'make all of them yellow');
  assert.match(again.turns.at(-1).text, /already yellow/i);
  assert.deepEqual(again.entries, yellow.entries);
  assert.deepEqual(initial, before);
  for (const [state, color] of [[red, 'red'], [yellow, 'yellow']]) {
    assert.deepEqual(state.turns.at(-1).styledTiles, initial.entries.map((e) => e.tile));
    assert.deepEqual(state.previous_metric_ids, color === 'red' ? ['ceo-cost-income'] : [id]);
    assert.deepEqual(state.context, initial.context);
    assert.equal(state.as_of_date, initial.as_of_date);
    for (const [i, entry] of state.entries.entries()) {
      assert.equal(entry.colorOverride, ceoStyle.colors[color]);
      assert.equal(entry.rows, initial.entries[i].rows);
      for (const key of ['tile', 'as_of_date', 'view', 'chartTypeOverride', 'question', 'order'])
        assert.deepEqual(entry[key], before.entries[i][key], key);
    }
  }
});

test('“it” targets the last shown or styled tile, even after reordering', () => {
  const initial = ceoOverview();
  const red = recolor(initial, 'make it red');
  assert.deepEqual(red.turns.at(-1).styledTiles, [initial.entries[2].tile]);
  assert.equal(red.entries[2].view, 'table');
  const named = recolor(red, 'paint NPL red');
  const moved = { ...named, entries: moveEntry(named.entries, 1, 0) };
  const yellow = recolor(moved, 'make it yellow');
  assert.deepEqual(yellow.turns.at(-1).styledTiles, [initial.entries[1].tile]);
  assert.equal(yellow.entries[0].colorOverride, ceoStyle.colors.yellow);
  assert.equal(yellow.entries[2].colorOverride, ceoStyle.colors.red);
});

test('graph commands exclude tables, summaries, cards, filtered-out data and mixed native currencies', () => {
  const initial = ceoOverview();
  const sample = initial.entries[0];
  const extras = [
    { rows: [sample.rows[0]] },
    { cardView: true },
    { rowSearch: 'missing branch' },
    { rows: sample.rows.map((row, i) => ({ ...row, currency: i ? 'MWK' : 'USD' })) },
  ];
  extras.forEach((extra, i) => initial.entries.push({ ...sample, tile: 'extra-' + i, ...extra }));
  const red = recolor(initial, 'show all widgets in red');
  const yellow = recolor(red, 'make all of the graphs yellow');
  const selected = [0, 1, 3].map((i) => red.entries[i].tile);
  assert.deepEqual(yellow.turns.at(-1).styledTiles, selected);
  assert.match(yellow.turns.at(-1).text, /3 charts to yellow/);
  const repeated = recolor(yellow, 'make all the charts yellow');
  assert.match(repeated.turns.at(-1).text, /already yellow/);
  assert.deepEqual(repeated.entries, yellow.entries);
  const moved = { ...yellow, entries: moveEntry(yellow.entries, 0, 6) };
  const reverted = recolor(moved, 'make them red');
  for (const [i, entry] of yellow.entries.entries()) {
    if (selected.includes(entry.tile)) assert.equal(entry.colorOverride, ceoStyle.colors.yellow);
    else assert.equal(entry, red.entries[i]);
  }
  assert.deepEqual(reverted.entries, moveEntry(red.entries, 0, 6));
});

test('ambiguous, absent and unconfirmed targets leave the canvas intact', () => {
  const initial = ceoOverview();
  const prior = { ...initial.entries[1], tile: 'ceo-npl-segment/2025-11-30', as_of_date: '2025-11-30' };
  initial.entries.push(prior);
  const ambiguous = recolor(initial, 'paint NPL red');
  assert.match(ambiguous.turns.at(-1).text, /which widget/i);
  assert.deepEqual(ambiguous.entries, initial.entries);
  for (const presentation of ['clarify', 'confirm']) {
    const next = recolor(initial, 'show all widgets in red', presentation);
    assert.deepEqual(next.entries, initial.entries);
    assert.equal(next.turns.at(-1).appliedActions, undefined);
  }
  const targeted = recolor(initial, 'paint all NPL graphs red');
  assert.deepEqual(targeted.turns.at(-1).styledTiles, [initial.entries[1].tile, prior.tile]);
  const removed = { ...targeted, entries: [targeted.entries[2]] };
  const followup = recolor(removed, 'make them yellow');
  assert.deepEqual(followup.entries, removed.entries);
  assert.match(followup.turns.at(-1).text, /no longer on this canvas/i);
  const charts = recolor(removed, 'make all the charts yellow');
  assert.deepEqual(charts.entries, removed.entries);
  assert.match(charts.turns.at(-1).text, /no charts/i);
  assert.match(recolor(emptyWorkspace(), 'show all widgets in red').turns.at(-1).text, /no widgets/i);
});

import { formatCell, humanize, reportColumns } from '../src/services/bankingWorkbenchApi.ts';

test('periods and measures do not depend on sorted JSON keys', () => {
  const repayments = [
    { amount_paid: 42, currency: 'MWK', month_start: '2025-02-01T00:00:00' },
    { amount_paid: 31, currency: 'MWK', month_start: '2025-01-01T00:00:00' },
  ];
  const paymentChart = makeChart('c360-loan-repayment', { rows: repayments }, Object.keys(repayments[0]));
  assert.deepEqual(paymentChart.labels, ['Jan', 'Feb']);
  assert.deepEqual(paymentChart.series[0].data, [31, 42]);
  assert.equal(paymentChart.series[0].name, 'Repayments (MWK)');
  const flows = [
    { cal_month: 1, cal_year: 2025, inflow: 5, outflow: 9 },
    { cal_month: 12, cal_year: 2024, inflow: 8, outflow: 6 },
  ];
  const flowChart = makeChart('c360-txn-volume', { rows: flows }, Object.keys(flows[0]));
  assert.deepEqual(flowChart.labels, ['Dec 24', 'Jan 25']);
  assert.deepEqual(
    flowChart.series.map((s) => s.name),
    ['Inflow', 'Outflow'],
  );
  assert.equal(formatCell('cal_year', 2025), '2025');
  assert.equal(humanize('acc_current_bal_acy'), 'Balance (ACY)');
  assert.deepEqual(
    reportColumns([{ acc_current_bal_lcy: 0, currency: 'USD', account_no: '••••', acc_current_bal_acy: 0 }]),
    ['account_no', 'currency', 'acc_current_bal_acy', 'acc_current_bal_lcy'],
  );
});

test('reloading a report retains the active filter, style, order and width', () => {
  const ws = emptyWorkspace();
  const entry = {
    tile: 'a/2025-12-31',
    id: 'a',
    rowSearch: 'MWK',
    forceFull: true,
    colorOverride: '#00ccff',
    order: 2,
  };
  ws.entries = [entry];
  const next = applyResult(ws, result(), { prompt: 'Show accounts' }, 't');
  assert.equal(next.entries.length, 1);
  for (const key of Object.keys(entry)) assert.deepEqual(next.entries[0][key], entry[key]);
  assert.equal(next.entries[0].rows.length, 1);
});

test('refresh updates only its original date and tile, preserving the current workspace date', () => {
  const ws = applyResult(emptyWorkspace(), result(), { prompt: 'Show accounts as a table' }, 't');
  ws.as_of_date = '2026-01-31';
  ws.entries[0].chartTypeOverride = 'line';
  ws.entries[0].title = 'Personalized';
  const request = {
    prompt: 'Show accounts as a table',
    refresh: { tile: ws.entries[0].tile, date: '2025-12-31' },
  };
  const data = result({
    datasets: { a: { id: 'a', rows: [{ count: 7 }] }, b: { id: 'b', rows: [{ count: 9 }] } },
    ui_actions: [{ type: 'clear_board' }],
  });
  const refreshed = applyResult(ws, data, request, 't2');
  assert.equal(refreshed.as_of_date, '2026-01-31');
  assert.equal(refreshed.entries.length, 1);
  assert.equal(refreshed.entries[0].rows[0].count, 7);
  assert.equal(refreshed.entries[0].chartTypeOverride, 'line');
  assert.equal(refreshed.entries[0].title, 'Personalized');
  assert.throws(
    () => applyResult(ws, { ...data, as_of_date: '2025-09-30' }, request, 't2'),
    /different report/,
  );
});

test('linked account choices apply the pending report to one account or all', () => {
  const turn = {
    question: { prompt: 'Plot monthly deposits for this account' },
    choices: [
      { prompt: 'Show all customer accounts', account_id: '' },
      { prompt: 'Show accounts and balances', account_id: 'id' },
    ],
  };
  assert.equal(
    choiceQuestion(turn.choices[0], turn).prompt,
    'Plot monthly deposits for all customer accounts',
  );
  assert.equal(choiceQuestion(turn.choices[1], turn).prompt, turn.question.prompt);
  assert.equal(choiceQuestion(turn.choices[0]).prompt, turn.choices[0].prompt);
});

test('account clarifications with no choices replay the original report and explicit metric IDs', () => {
  const ws = emptyWorkspace();
  ws.context.cif = 'DEMO-CIF-001';
  const prompt = 'Plot monthly deposits for this account';
  const ids = ['customer-deposits'];
  const next = applyResult(
    ws,
    result({
      context: ws.context,
      presentation: 'clarify',
      summary: 'Select a linked deposit account or all accounts.',
      choices: [],
      datasets: {},
    }),
    { prompt: 'CIF DEMO-CIF-001 ' + prompt, ids },
    't',
  );
  const turn = pendingAccountTurn(JSON.parse(JSON.stringify(next)));
  assert.equal(turn.account_selection, 'one_or_all');
  assert.equal(turn.account_kind, 'deposit');
  const choice = { prompt: 'Show accounts and balances', label: '••••0001', account_id: 'selected' };
  assert.deepEqual(choiceQuestion(choice, turn), { ...choice, prompt, ids });
  const all = choiceQuestion({ prompt: 'Show all customer accounts', account_id: '' }, turn);
  assert.equal(all.account_id, '');
  assert.equal(all.prompt, 'Plot monthly deposits for all customer accounts');
  assert.deepEqual(all.ids, ids);
  next.turns.push({ question: { prompt: 'Other request' }, text: 'Complete.' });
  assert.equal(pendingAccountTurn(next), undefined);
});
test('single comparisons respect response metadata and legacy data messages on restored boards', () => {
  const ws = emptyWorkspace();
  const question = { prompt: 'Compare deposits this year and last year' };
  const next = applyResult(
    ws,
    result({ account_selection: 'one', summary: 'Select one loan account.', choices: [] }),
    question,
    't',
  );
  assert.equal(pendingAccountTurn(next).account_selection, 'one');
  assert.equal(pendingAccountTurn(next).account_kind, 'loan');
  ws.turns = [{ question, text: 'Report ready.', choices: [] }];
  ws.entries = [
    {
      question,
      message: 'Select one account and rerun both periods. Masked references cannot establish a match.',
    },
  ];
  const turn = pendingAccountTurn(ws);
  assert.equal(turn.account_selection, 'one');
  assert.equal(
    choiceQuestion({ account_id: 'validated', prompt: 'Show accounts and balances' }, turn).prompt,
    question.prompt,
  );
  ws.entries = [{ question, message: 'Select a loan or choose All Customer Accounts.' }];
  assert.equal(pendingAccountTurn(ws).account_kind, 'loan');
  assert.equal(pendingAccountTurn(ws).account_selection, 'one_or_all');
  ws.turns = [{ question, text: 'Which customer should I use? Enter a CIF or account number.' }];
  ws.entries = [];
  assert.equal(pendingAccountTurn(ws), undefined);
});
test('CIF clarification and direct account menu avoid losing or looping pending requests', () => {
  const ws = emptyWorkspace();
  const question = { prompt: 'Repayments for this account', ids: ['c360-repayments'] };
  const latest = { question, clarification: true, text: 'Please provide a CIF.' };
  for (const prompt of ['CIF', 'CIF DEMO-CIF', 'CIF ABC', 'Show account balances'])
    assert.deepEqual(resumeQuestion({ prompt }, latest), { prompt });
  for (const prompt of ['CIF 001', '001', 'Customer number 001'])
    assert.deepEqual(resumeQuestion({ prompt }, latest), {
      prompt: 'CIF 001 ' + question.prompt,
      ids: question.ids,
    });
  const choice = { prompt: 'Show loan position', account_id: 'opaque' };
  const picker = { question: { prompt: 'CIF DEMO-CIF-001' }, text: 'Choose an account.' };
  ws.turns = [latest, picker];
  assert.equal(choiceQuestion(choice, pendingAccountTurn(ws)).prompt, question.prompt);
  ws.turns = [picker];
  assert.equal(choiceQuestion(choice, pendingAccountTurn(ws)).prompt, choice.prompt);
  ws.turns = [{ ...picker, question: { prompt: 'select an account or all accounts' } }];
  assert.equal(choiceQuestion(choice, pendingAccountTurn(ws)).prompt, choice.prompt);
});
test('verified choices are narrowed by account kind and server eligibility, including All-only replies', () => {
  const verified = [
    { account_id: 'deposit-a', kind: 'deposit' },
    { account_id: 'deposit-b', kind: 'deposit' },
    { account_id: 'loan-a', kind: 'loan' },
  ];
  const choices = [{ account_id: 'deposit-a' }, { account_id: 'loan-a' }, { account_id: 'unverified' }];
  assert.deepEqual(
    eligibleAccounts(verified, { account_selection: 'one', account_kind: 'deposit', choices }),
    { all: false, accounts: [verified[0]] },
  );
  assert.deepEqual(
    eligibleAccounts(verified, { account_selection: 'one_or_all', choices: [{ account_id: '' }] }),
    { all: true, accounts: [] },
  );
  assert.deepEqual(eligibleAccounts(verified, { account_selection: 'one', choices: [] }), {
    all: false,
    accounts: verified,
  });
  assert.deepEqual(eligibleAccounts(verified, { account_kind: 'loan', choices: [] }), {
    all: true,
    accounts: [verified[2]],
  });
  const ws = emptyWorkspace();
  ws.turns = [
    {
      question: { prompt: 'Plot deposits' },
      error: true,
      text: 'This account is no longer linked. Select a current account.',
    },
  ];
  const stale = pendingAccountTurn(ws);
  assert.equal(stale.account_selection, 'one_or_all');
  assert.equal(
    choiceQuestion({ account_id: 'deposit-a', prompt: 'Show accounts and balances' }, stale).prompt,
    'Plot deposits',
  );
});

test('old choice labels and account numbers cannot leak into newly saved replies', () => {
  const state = applyResult(
    emptyWorkspace(),
    result({
      presentation: 'clarify',
      summary: 'Which account should I use?',
      choices: [{ label: '987654321', prompt: 'Show account 987654321', account_id: 'opaque' }],
    }),
    { prompt: 'Show accounts' },
    't',
  );
  assert.doesNotMatch(JSON.stringify(state), /987654321/);
  assert.equal(pendingAccountTurn(state).choices[0].account_id, 'opaque');
});

test('specialists receive the applicable identifiers but no unrelated results or chat', () => {
  const ws = emptyWorkspace('2025-10-31');
  Object.assign(ws.context, { cif: '123', account_id: 'opaque', rm_id: 'RM1' });
  ws.turns = [{ text: 'Sensitive' }];
  const customer = handoff(ws, 'customer-360', 'Show monthly repayments');
  assert.equal(customer.context.cif, '123');
  assert.equal(customer.context.account_id, 'opaque');
  assert.equal(customer.context.rm_id, '');
  assert.deepEqual(customer.turns, []);
  assert.equal(customer.as_of_date, ws.as_of_date);
  assert.equal(handoff(ws, 'customer-360', 'CIF 999').context.cif, '');
  const manager = handoff(ws, 'rm', 'Portfolio reports');
  assert.equal(manager.context.rm_id, 'RM1');
  assert.equal(manager.context.cif, '');
});
test('follow-up sorting and filtering replace a matching report and preserve its display settings', () => {
  const ws = applyResult(emptyWorkspace(), result(), { prompt: 'Show accounts as a table' }, 't');
  Object.assign(ws.entries[0], { forceFull: true, rowSearch: 'USD', gradient: ['#345678', '#123456'] });
  const sorted = result({
    datasets: {
      custom: {
        id: 'custom',
        metric_id: 'a',
        replace_previous: true,
        view: 'horizontal-bar',
        rows: [{ count: 9 }],
      },
    },
  });
  const next = applyResult(ws, sorted, { prompt: 'Sort by balance' }, 't2');
  assert.equal(next.entries.length, 1);
  assert.deepEqual(next.entries[0].rows, [{ count: 9 }]);
  for (const key of ['chartTypeOverride', 'forceFull', 'rowSearch', 'gradient']) {
    assert.deepEqual(next.entries[0][key], ws.entries[0][key]);
  }
  const dated = applyResult(ws, { ...sorted, as_of_date: '2024-12-31' }, { prompt: 'Sort by balance' }, 't3');
  assert.equal(dated.entries.length, 2);
});

test('custom refresh replays the complete masked view, not just the last modifier', () => {
  const context = {
    ...emptyWorkspace().context,
    cif: '123',
    account_id: 'opaque',
    masked_account: '••••4321',
  };
  const custom = {
    id: 'custom-1',
    metric_id: 'a',
    rows: [{ count: 1 }],
    view_prompt: 'Show balances for account 987654321 where currency is USD',
  };
  const ws = applyResult(
    emptyWorkspace(),
    result({ context, datasets: { 'custom-1': custom } }),
    { prompt: custom.view_prompt },
    't',
  );
  assert.deepEqual(ws.entries[0].question, {
    prompt: 'Show balances for selected account where currency is USD',
    ids: ['a'],
  });
  const data = {
    ...custom,
    id: 'custom-2',
    replace_previous: true,
    view_prompt: custom.view_prompt + ' sort by balance',
  };
  const next = applyResult(
    ws,
    result({ context, datasets: { 'custom-2': data } }),
    { prompt: 'Sort by balance' },
    't2',
  );
  assert.equal(next.entries.length, 1);
  assert.equal(
    next.entries[0].view_prompt,
    'Show balances for selected account where currency is USD sort by balance',
  );
  assert.deepEqual(next.entries[0].question, { prompt: next.entries[0].view_prompt, ids: ['a'] });
  assert.equal(next.turns.at(-1).question.prompt, 'Sort by balance');
  assert.doesNotMatch(JSON.stringify(next), /987654321/);
});

test('only a matching clarification can resume an explicit widget request', () => {
  const question = { prompt: 'Show dashboard', ids: ['c360-accounts', 'c360-loan-position'] };
  const latest = {
    question,
    clarification: true,
    text: 'Synthetic Demo Data · Which customer should I use?',
  };
  const choice = { prompt: 'CIF DEMO-CIF-003 Show dashboard', label: 'Demo customer 3' };
  assert.deepEqual(choiceQuestion(choice, latest).ids, question.ids);
  assert.equal(choiceQuestion(choice, { ...latest, clarification: false }).ids, undefined);
  assert.deepEqual(resumeQuestion({ prompt: 'CIF DEMO-CIF-003' }, latest), {
    prompt: choice.prompt,
    ids: question.ids,
  });
  for (const prompt of ['RM ID DEMO-RM-02', 'Show balances', 'DEMO-CIF', 'approve loan']) {
    assert.deepEqual(resumeQuestion({ prompt }, latest), { prompt });
  }
  assert.deepEqual(
    choiceQuestion(
      { label: 'Loan position', prompt: 'Show loan position', metric_id: 'c360-loan-position' },
      latest,
    ).ids,
    ['c360-loan-position'],
  );
});

test('explicit report order survives sorted keys and a single widget reload only requests its own report', () => {
  const question = { prompt: 'Show dashboard', ids: ['b', 'a'] };
  const next = applyResult(
    emptyWorkspace(),
    result({ datasets: { a: { rows: [], title: 'A' }, b: { rows: [], title: 'B' } } }),
    question,
    't',
  );
  assert.deepEqual(
    next.entries.map((e) => e.id),
    question.ids,
  );
  assert.deepEqual(next.entries[1].question.ids, ['a']);
});

test('explanations show the selected source, formula and audit reference and survive a layout change', () => {
  const rows = [{ total_assets: 400, total_liabilities: 130, net_position: 270 }];
  const turn = applyResult(
    emptyWorkspace(),
    result({
      audit_ref: 'qa-run',
      datasets: {
        a: {
          title: 'Net position',
          source: 'demo-reporting',
          scope: 'customer',
          as_of_date: '2025-12-31',
          rows,
        },
      },
      trace: [
        { node: 'scope_review', status: 'ok', detail: 'Scope checked' },
        { node: 'untrusted', status: 'ok', detail: 'Not retained' },
      ],
    }),
    { prompt: 'Show net position' },
    'test',
  );
  turn.entries[0].title = 'Custom label';
  const proof = turn.turns[0];
  assert.equal(proof.audit, 'qa-run');
  assert.equal(proof.trace.length, 1);
  assert.equal(proof.evidence[0].title, 'Net position');
  assert.match(proof.evidence[0].observation, /400 − liabilities 130 = net position 270/);
  assert.equal(proof.evidence[0].source, 'demo-reporting');
});

import { permittedDashboards } from '../src/services/workspace.ts';

test('granted navigation stays ordered and explicit empty grants stay empty', () => {
  assert.deepEqual(permittedDashboards(['credit', 'rm', 'unknown', 'rm']), ['rm', 'credit']);
  assert.deepEqual(permittedDashboards([]), []);
  assert.deepEqual(permittedDashboards(['cfo']), ['cfo']);
  assert.deepEqual(permittedDashboards(undefined), []);
});

test('numeric queries prefer a table, including custom reports and an existing chart', () => {
  const rows = [
    { month: 'Jan', amount: 1 },
    { month: 'Feb', amount: 5 },
  ];
  const report = result({ datasets: { a: { id: 'a', rows, view: 'line' } } });
  const overview = applyResult(emptyWorkspace(), report, { prompt: 'Show dashboard' }, 't', true);
  assert.equal(overview.entries[0].view, 'line');
  overview.entries[0].chartTypeOverride = 'bar';
  const next = applyResult(overview, report, { prompt: 'shw monthly disbursed amount' }, 't');
  assert.equal(next.entries[0].view, 'table');
  assert.equal(next.entries[0].chartTypeOverride, undefined);
  const custom = applyResult(
    emptyWorkspace(),
    result({ datasets: {}, custom_widgets: [{ id: 'top', rows, view: 'bar' }] }),
    { prompt: 'show top two values' },
    't',
  );
  assert.equal(custom.entries[0].view, 'table');
  const single = applyResult(emptyWorkspace(), result(), { prompt: 'show amount' }, 't');
  assert.equal(single.entries[0].view, 'table');
});

test('a chart request takes precedence over the last table and common graph wording is accepted', () => {
  const original = applyResult(emptyWorkspace(), result(), { prompt: 'Show balances as a table' }, 't');
  const overrides = [
    ['plot balances', 'bar'],
    ['show a line graph', 'line'],
    ['show general ledger in horizontal bars', 'horizontal-bar'],
    ['show npl as a stacked-bar chart', 'stacked-bar'],
    ['show amount as a doughnut', 'donut'],
    ['show a combo chart', 'combo'],
    ['show balances without a chart', 'table'],
    ['give me a tabular view', 'table'],
  ];
  for (const [prompt, expected] of overrides) {
    const entry = applyResult(original, result(), { prompt }, 't').entries[0];
    assert.equal(entry.chartTypeOverride ?? entry.view, expected, prompt);
  }
});

import { reportDestination } from '../src/services/workspace.ts';

test('authorized specialist responses switch desks while keeping mixed reports and refreshes local', () => {
  const grants = ['customer-360', 'credit'];
  const q = { prompt: 'Show NPL by branch' };
  const context = {
    ...emptyWorkspace().context,
    cif: 'DEMO-CIF-001',
    account_id: 'token',
    rm_id: 'DEMO-RM-01',
    currency: 'MWK',
  };
  const credit = result({
    agent: { dashboard_id: 'credit' },
    context,
    datasets: { a: { id: 'a', source: 'demo-reporting', scope: 'bank', rows: [] } },
  });
  const resolve = (data, question = q, allowed = grants) =>
    reportDestination('customer-360', data, question, allowed);
  const routed = resolve(credit);
  assert.equal(routed.owner, 'credit');
  assert.deepEqual(routed.context, { ...emptyWorkspace().context, currency: 'MWK' });
  assert.equal(resolve(credit, q, ['customer-360']), null);
  assert.equal(resolve(credit, { ...q, refresh: { tile: 'a' } }), null);
  assert.equal(resolve(credit, { ...q, ids: ['a'] }), null);
  assert.equal(resolve({ ...credit, widget_ids: ['a', 'b'] }), null);
  assert.equal(resolve({ ...credit, datasets: {} }), null);
  assert.equal(resolve({ ...credit, ui_actions: [{ type: 'switch_dashboard' }] }), null);
});

test('clear board removes widgets and assessment, preserves history and scope, and permits fresh reports', () => {
  const context = { ...emptyWorkspace().context, cif: 'DEMO-CIF', account_id: 'token' };
  const prior = applyResult(emptyWorkspace(), result({ context }), { prompt: 'Show accounts' }, 't');
  prior.credit = { score: 600 };
  prior.background = '#aa6699';
  prior.as_of_date = '2026-04-30';
  const cleared = applyResult(
    prior,
    result({ presentation: 'chat', ui_actions: [{ type: 'clear_board' }] }),
    { prompt: 'remove all widgets' },
    't2',
  );
  assert.deepEqual(cleared.entries, []);
  assert.deepEqual(cleared.previous_metric_ids, []);
  assert.equal(cleared.credit, null);
  assert.equal(cleared.as_of_date, prior.as_of_date);
  assert.equal(cleared.background, prior.background);
  assert.deepEqual(cleared.context, context);
  assert.deepEqual(cleared.turns.slice(0, -1), prior.turns);
  assert.match(cleared.turns.at(-1).text, /Removed all 2 widgets/);
  const next = applyResult(cleared, result({ context }), { prompt: 'show accounts' }, 't3');
  assert.equal(next.entries.length, 1);
  assert.deepEqual(next.previous_metric_ids, ['a']);
});

import { chartFields } from '../src/services/bankingWorkbenchApi.ts';

test('category and measure settings never plot identifiers or mixed native currencies', () => {
  const data = {
    title: 'Balances',
    primary_measure: 'balance_lcy',
    rows: [
      {
        branch_name: 'North',
        product: 'SME',
        loan_id: 81,
        currency: 'MWK',
        balance_lcy: 900,
        amount: 900,
        count: 5,
      },
      {
        branch_name: 'South',
        product: 'Retail',
        loan_id: 82,
        currency: 'USD',
        balance_lcy: 5000,
        amount: 3,
        count: 2,
      },
    ],
  };
  const columns = reportColumns(data.rows);
  const fields = chartFields(data, columns);
  assert.ok(fields.categories.includes('product'));
  assert.deepEqual(fields.blocked, ['amount']);
  assert.ok(!fields.numbers.includes('loan_id'));
  assert.equal(makeChart('x', data, columns, { displayOptions: { measure: 'amount' } }), null);
  const selected = makeChart('x', data, columns, {
    displayOptions: { category: 'product', measure: 'count' },
  });
  assert.deepEqual(selected.labels, ['SME · MWK', 'Retail · USD']);
  assert.equal(selected.series.length, 1);
  assert.deepEqual(selected.series[0].data, [5, 2]);
});

test('styling a specified chart reveals it, ordinary color changes preserve tables', () => {
  const original = applyResult(emptyWorkspace(), result(), { prompt: 'show balances' }, 't');
  const color = result({
    presentation: 'chat',
    datasets: {},
    ui_actions: [{ type: 'set_widget_color', color: '#123456' }],
  });
  const styled = applyResult(original, color, { prompt: 'make it blue' }, 't');
  assert.equal(styled.entries[0].view, 'table');
  assert.equal(styled.entries[0].chartTypeOverride, undefined);
  assert.equal(styled.entries[0].colorOverride, '#123456');
  const chart = applyResult(original, color, { prompt: 'make the horizonal bar chrt blue' }, 't');
  assert.equal(chart.entries[0].chartTypeOverride, 'horizontal-bar');
});

import { navigationIndex } from '../src/services/workspace.ts';

test('dashboard and settings keys wrap only within their own orientation', () => {
  assert.equal(navigationIndex('ArrowLeft', 0, 3, 'horizontal'), 2);
  assert.equal(navigationIndex('ArrowRight', 2, 3, 'horizontal'), 0);
  assert.equal(navigationIndex('ArrowDown', 3, 4, 'vertical'), 0);
  assert.equal(navigationIndex('ArrowUp', 0, 4, 'vertical'), 3);
  assert.equal(navigationIndex('ArrowDown', 0, 1, 'vertical'), 0);
  assert.equal(navigationIndex('ArrowRight', 1, 4, 'vertical'), undefined);
  assert.equal(navigationIndex('Home', 3, 4, 'vertical'), 0);
  assert.equal(navigationIndex('End', 0, 4, 'vertical'), 3);
  assert.equal(navigationIndex('Home', 0, 0, 'horizontal'), undefined);
});

import { isStaffSession, isStaffResult } from '../src/services/bankingWorkbenchApi.ts';

test('the sign-in form and workbench only accept the authenticated staff service', () => {
  const now = Math.floor(Date.now() / 1000);
  const guest = { auth_enabled: true, authenticated: false, mode: 'staff', user: null };
  const staff = {
    ...guest, authenticated: true, expires_at: now + 7200, idle_expires_at: now + 900,
    demo_enabled: false, demo_only: false,
    user: { id: '1', name: 'Analyst', roles: ['analyst'], dashboard_ids: ['cfo'] },
  };
  assert.equal(isStaffSession(guest), true);
  assert.equal(isStaffSession(staff), true);
  assert.equal(isStaffSession({ ...guest, auth_enabled: false }), false);
  assert.equal(isStaffSession({ ...guest, demo_enabled: true }), false);
  assert.equal(isStaffSession(null), false);
  for (const change of [
    { user: null }, { user: { ...staff.user, dashboard_ids: undefined } },
    { user: { ...staff.user, roles: 'admin' } }, { mode: 'dev-bypass' },
    { authenticated: 'true' }, { auth_enabled: undefined }, { auth_enabled: false },
    { demo_enabled: true }, { demo_only: true }, { demo_only: 'false' },
    { idle_expires_at: now - 1 }, { expires_at: now - 1 },
    { idle_expires_at: now + 7201 }, { expires_at: undefined },
  ]) assert.equal(isStaffSession({ ...staff, ...change }), false, JSON.stringify(change));
});

test('staff replies reject synthetic results, including nested custom reports and assessments', () => {
  const bank = { demo: false, datasets: { pnl: { source: 'postgres-snapshot' } } };
  assert.equal(isStaffResult(bank), true);
  assert.equal(isStaffResult({ demo: false, datasets: {} }), true);
  for (const change of [
    { demo: true }, { demo: undefined }, { demo: 'false' },
    { credit_assessment: { source_mode: 'SYNTHETIC_DEMO' } },
    { custom_widgets: [{ source: 'demo' }] }, { datasets: { pnl: { source: 'demo-reporting' } } },
  ]) assert.equal(isStaffResult({ ...bank, ...change }), false);
});

import {
  canRevealProfile,
  profileOverview,
  revealPrivateProfile,
} from '../src/services/bankingWorkbenchApi.ts';

test('private profile requires an authenticated staff grant in bank mode', () => {
  const grant = { authenticated: true, mode: 'staff', user: { roles: ['private_profile'] } };
  assert.equal(canRevealProfile(grant, false), true);
  assert.equal(canRevealProfile(grant, true), false);
  assert.equal(canRevealProfile({ ...grant, demo_only: true }, false), false);
  assert.equal(canRevealProfile({ ...grant, mode: 'dev-bypass' }, false), false);
  assert.equal(canRevealProfile({ ...grant, authenticated: false }, false), false);
  assert.equal(canRevealProfile({ ...grant, user: { roles: ['admin', 'customer-360'] } }, false), false);
});

test('summary cannot supply raw identity or contact details or a different customer', () => {
  const customer = { cif: 'TEST-1', date: '2026-07-01' };
  const result = {
    cust_no: customer.cif,
    as_of_date: customer.date,
    source: 'postgres-snapshot',
    metrics: { per_e_mail: 'Excluded', deposits_total: 123 },
    profile: {
      cust_name: 'Excluded',
      per_mobile_number: 'Excluded',
      per_national_id: 'Excluded',
      relationship_mngr: 'Excluded',
      rm_id_masked: 'Excluded',
      kyc_details: 'Excluded',
      per_e_mail: 'Excluded',
      business_segment: 'Retail',
      has_mobile: true,
    },
    accounts: [{ number: 'Excluded' }],
  };
  const summary = profileOverview(result, customer);
  assert.doesNotMatch(JSON.stringify(summary), /Excluded/);
  assert.equal(summary.profile.has_mobile, true);
  assert.equal(summary.metrics.deposits_total, 123);
  assert.equal(summary.reportSource, true);
  assert.equal(profileOverview({ ...result, source: 'demo' }, customer).reportSource, false);
  assert.equal(summary.profile.business_segment, 'Retail');
  assert.throws(() => profileOverview(result, { ...customer, cif: 'TEST-2' }), /scope mismatch/);
  assert.throws(() => profileOverview(result, { ...customer, date: '2026-07-02' }), /scope mismatch/);
});

test('private profile requests use a new purpose-bound POST, require an audit reference and ignore extra fields', async () => {
  const original = globalThis.fetch;
  const calls = [];
  let audit = 'test-reference';
  try {
    globalThis.fetch = async (path, opts) => {
      calls.push({ path, opts });
      return Response.json({
        audit_ref: audit,
        profile: { per_e_mail: 'qa@example.test', unknown: 'Excluded' },
      });
    };
    const customer = { cif: 'TEST-1', date: '2026-07-01' };
    const controller = new AbortController();
    await assert.rejects(revealPrivateProfile(customer, 'unsupported', controller.signal));
    await assert.rejects(
      revealPrivateProfile({ ...customer, cif: 'DEMO-1' }, 'compliance', controller.signal),
    );
    await assert.rejects(
      revealPrivateProfile({ ...customer, cif: '../private' }, 'compliance', controller.signal),
    );
    assert.equal(calls.length, 0);
    const item = await revealPrivateProfile(customer, 'compliance', controller.signal);
    assert.deepEqual(item, { audit_ref: audit, profile: { per_e_mail: 'qa@example.test' } });
    const { path, opts } = calls[0];
    assert.equal(path, '/api/customers/TEST-1/private-profile');
    assert.equal(opts.method, 'POST');
    assert.equal(opts.cache, 'no-store');
    assert.equal(opts.redirect, 'error');
    assert.equal(opts.credentials, 'same-origin');
    assert.deepEqual(JSON.parse(opts.body), { purpose: 'compliance', as_of_date: customer.date });
    audit = '';
    await assert.rejects(revealPrivateProfile(customer, 'identity_verification', controller.signal));
    assert.equal(calls.length, 2);
    controller.abort();
    await assert.rejects(revealPrivateProfile(customer, 'customer_service', controller.signal));
    assert.equal(calls.length, 2);
  } finally {
    globalThis.fetch = original;
  }
});

import { checkAccess, serviceCheck } from '../src/services/serviceCheck.ts';

test('bank service checks stay out of demo, unauthenticated and development sessions', () => {
  const session = { authenticated: true, mode: 'staff', user: { roles: ['admin'] } };
  assert.equal(checkAccess(session, false), 'admin');
  assert.equal(checkAccess({ ...session, user: { roles: ['rm'] } }, false), 'staff');
  assert.equal(checkAccess(session, true), null);
  assert.equal(checkAccess({ ...session, demo_only: true }, false), null);
  assert.equal(checkAccess({ ...session, authenticated: false }, false), null);
  assert.equal(checkAccess({ ...session, mode: 'dev-bypass' }, false), null);
});

const testSource = {
  backend: 'postgres',
  snapshot_at: '2026-01-02T12:32:34.531111+00:00',
  latest_reporting_date: '2025-12-31',
  available: true,
};
const testServices = {
  status: 'ok',
  services: {
    auth: 'staff-enabled',
    reporting_backend: 'postgres',
    postgres: 'connected (psycopg3 + pgvector)',
    reporting: 'connected (PostgreSQL snapshot)',
    snapshot_at: testSource.snapshot_at,
    model_profile: 'lite',
    llm: 'qwen2.5:3b',
    embedding: 'bge-m3:latest',
  },
};
const testModels = {
  service: 'model',
  model_profile: 'lite',
  llm: 'online (qwen2.5:3b)',
  embedding: 'online (bge-m3:latest, dim=1024)',
};

test('snapshot and reporting date stay distinct, model installation and live checks stay distinct', () => {
  const checked = serviceCheck(testServices, testSource, testModels, 'admin', '2026-01-01');
  const labels = Object.fromEntries(checked.rows);
  assert.equal(labels['Source snapshot'], '2026-01-02');
  assert.equal(labels['Latest reporting date'], '2025-12-31');
  assert.equal(labels['Qwen 3B router'], 'Installed');
  assert.equal(labels.Embeddings, 'BGE-M3 responded');
  assert.match(checked.notice, /later/);
  const staff = serviceCheck(testServices, testSource, testModels, 'staff', '2025-12-30');
  assert.equal(Object.fromEntries(staff.rows)['Model checks'], 'Admin only');
  assert.match(staff.notice, /earlier/);
  assert.doesNotMatch(JSON.stringify(staff), /BGE-M3|Installed/);
});

test('bank checks never echo service errors or infer model health from configuration', () => {
  const stale = { ...testSource, snapshot_at: '2024-06-30T10:10:10Z' };
  const unsafe = { ...testModels, llm: 'online (private)', embedding: 'offline (private)' };
  const result = serviceCheck(testServices, stale, unsafe, 'admin', '2026-01-01');
  const labels = Object.fromEntries(result.rows);
  assert.equal(labels['Source snapshot'], 'Unverified');
  assert.equal(labels['Qwen 3B router'], 'Unverified');
  assert.equal(labels.Embeddings, 'Unverified');
  assert.doesNotMatch(JSON.stringify(result), /private|2025|2024/);
  assert.equal(serviceCheck({ status: 'ok' }, null, null, 'admin', '').rows.length, 0);
  const mismatched = serviceCheck(testServices, testSource, { ...testModels, model_profile: 'full' }, 'admin', '2025-12-31');
  assert.doesNotMatch(JSON.stringify(mismatched), /responded|Installed/);
  const malformed = serviceCheck(testServices, { ...testSource, latest_reporting_date: '2025-02-30' }, null, 'staff', '');
  assert.equal(Object.fromEntries(malformed.rows)['Latest reporting date'], 'Unknown');
});

import { digits, letters, symbols, shuffleDigits, pressKey } from '../src/services/keyInput.ts';

test('sign-in keyboard covers printable ASCII and optional digit shuffle keeps every digit', () => {
  const chars = [...digits, ...letters.join(''), ...letters.join('').toUpperCase(), ...symbols.join(''), ' '];
  assert.equal(chars.length, 95);
  assert.equal(chars.sort().join(''), Array.from({ length: 95 }, (_, i) => String.fromCharCode(32 + i)).join(''));
  assert.equal([...shuffleDigits()].sort().join(''), '0123456789');
});

test('on-screen edits preserve selections, input limits, Unicode and input notifications', () => {
  let notifications = 0;
  const field = {
    selectionStart: 1, selectionEnd: 3, value: 'A12b', maxLength: 4,
    setRangeText(text, start, end, position) {
      assert.equal(position, 'end');
      this.value = this.value.slice(0, start) + text + this.value.slice(end);
      this.selectionStart = this.selectionEnd = start + text.length;
    },
    dispatchEvent(event) {
      assert.ok(event.bubbles && event.type === 'input' && !event.data);
      notifications++;
    },
  };
  pressKey(field,'#');
  assert.equal(field.value, 'A#b');
  pressKey(field,' ');
  assert.equal(field.value, 'A# b');
  pressKey(field,'x');
  assert.equal(field.value, 'A# b');
  pressKey(field,'Backspace');
  assert.equal(field.value, 'A#b');
  pressKey(field,'Clear');
  pressKey(field,'Backspace');
  assert.equal(field.value, '');
  assert.equal(notifications, 4);
  field.value = 'a🔓';
  field.selectionStart = field.selectionEnd = field.value.length;
  pressKey(field,'Backspace');
  assert.equal(field.value, 'a');
  field.readOnly = true;
  pressKey(field,'Clear');
  assert.equal(field.value, 'a');
});


test('API calls stay on this origin and publish only confirmed session deadlines', async () => {
  const original = globalThis.fetch;
  const browser = globalThis.window;
  const deadlines = [];
  try {
    globalThis.window = new EventTarget();
    window.addEventListener('session-idle-until', event => deadlines.push(event.detail));
    const values = ['1800000000', 'invalid', '-50'];
    globalThis.fetch = async (path, opts) => {
      assert.equal(path, '/api/agents');
      assert.equal(opts.redirect, 'error');
      assert.equal(opts.mode, 'same-origin');
      assert.equal(opts.credentials, 'same-origin');
      assert.equal(opts.referrerPolicy, 'origin');
      return Response.json({}, { headers: { 'X-Session-Idle-Until': values.shift() } });
    };
    while (values.length) await fetchJson('/agents');
    assert.deepEqual(deadlines, [1800000000]);
  } finally {
    globalThis.fetch = original;
    if (browser === undefined) delete globalThis.window;
    else globalThis.window = browser;
  }
});

import { History, draft } from '../src/services/history.ts';

test('staff history never requests or restores a fixture conversation', async () => {
  const original = globalThis.fetch;
  const history = new History();
  const signal = new AbortController().signal;
  const staff = { demo: false, id: 'staff', version: 1, title: 'Review', dashboard_id: 'ceo' };
  const fixture = { ...staff, demo: true, id: 'fixture' };
  let reply = { conversations: [fixture, staff] };
  const calls = [];
  globalThis.fetch = async (url, options) => {
    calls.push(url);
    assert.equal(Object.hasOwn(JSON.parse(options.body ?? '{}'), 'demo'), false);
    return Response.json(reply);
  };
  try {
    assert.deepEqual(await history.list(signal, ''), [staff]);
    assert.deepEqual(await history.list(signal, 'Review'), [staff]);
    const workspace = emptyWorkspace();
    reply = { ...fixture, workspace };
    await assert.rejects(history.open('fixture', signal), /cannot open/i);
    reply = { ...staff, workspace: { ...workspace, turns: [{ datasets: [{ source: 'demo-reporting' }] }] } };
    await assert.rejects(history.open('staff', signal), /cannot open/i);
    reply = { ...staff, workspace };
    assert.deepEqual(await history.open('staff', signal), reply);
    await history.save(draft(), 'ceo', workspace);
    assert.ok(calls.every((url) => !url.includes('?')));
  } finally {
    globalThis.fetch = original;
  }
});

test('leaving the workbench cancels pending writes and drops the next save', async () => {
  const original = globalThis.fetch;
  const history = new History();
  const detach = history.attach();
  const doc = draft();
  const state = { turns: [{ question: { prompt: 'Synthetic contents' } }] };
  const calls = [];
  let complete;
  try {
    globalThis.fetch = async (_, options) => {
      calls.push(options.signal);
      // Even a transport that resolves after cancellation must not restart the queue.
      return new Promise((resolve) => {
        complete = () => resolve(Response.json({ id: 'test', version: 1, demo: false }));
      });
    };
    const first = history.save(doc, 'rm', state);
    await Promise.resolve();
    const next = history.save(doc, 'rm', { ...state, entries: [] });
    assert.ok(doc.pending);
    detach();
    assert.ok(calls[0].aborted);
    assert.equal(calls.length, 1);
    const cancelled = { name: 'AbortError' };
    await assert.rejects(history.remove({ id: 'test' }), cancelled);
    await assert.rejects(history.rename({ id: 'test' }, 'Example'), cancelled);
    await assert.rejects(history.save(draft(), 'rm', state), cancelled);
    const closeFresh = history.attach();
    complete();
    await Promise.all([assert.rejects(first, cancelled), assert.rejects(next, cancelled)]);
    assert.equal(calls.length, 1);
    assert.equal(doc.pending, undefined);
    assert.equal(doc.summary, undefined);
    assert.equal(doc.running, undefined);
    closeFresh();
  } finally {
    globalThis.fetch = original;
  }
});

import { queryHistory, questionToRefine } from '../src/services/workspace.ts';

test('refining a clarification preserves verified scope and prior reports without replaying a failed turn', () => {
  const state = emptyWorkspace('2025-11-30');
  Object.assign(state.context, { cif: 'TEST-1', account_id: 'selector', currency: 'USD' });
  state.previous_metric_ids = ['c360-accounts'];
  state.turns = [{ question: { prompt: 'Show accounts' }, text: 'Two accounts' }];
  const next = applyResult(
    state,
    result({
      presentation: 'clarify',
      requery: 'edit',
      summary: 'Which measure?',
      context: state.context,
      as_of_date: state.as_of_date,
      datasets: {},
      widget_ids: [],
    }),
    { prompt: 'loan for account number 987654321', ids: ['wrong-report'], label: 'Old label' },
    't',
  );
  const turn = next.turns.at(-1);
  assert.equal(questionToRefine(turn), 'loan for selected account');
  assert.equal(next.context.account_id, 'selector');
  assert.equal(next.context.currency, 'USD');
  assert.equal(next.as_of_date, '2025-11-30');
  assert.deepEqual(next.previous_metric_ids, ['c360-accounts']);
  assert.deepEqual(queryHistory(next.turns, turn), [
    { role: 'user', content: 'Show accounts' },
    { role: 'assistant', content: 'Two accounts' },
  ]);
  assert.doesNotMatch(JSON.stringify(next.turns), /987654321/);
});

test('unsupported reports leave the last usable metric available for follow-up questions', () => {
  const state = emptyWorkspace();
  state.previous_metric_ids = ['c360-accounts'];
  const next = applyResult(
    state,
    result({
      requery: 'edit',
      datasets: { other: { id: 'other', source: 'unsupported', rows: [], title: 'Other' } },
      widget_ids: ['other'],
    }),
    { prompt: 'Forecast these balances' },
    't',
  );
  assert.equal(questionToRefine(next.turns.at(-1)), 'Forecast these balances');
  assert.deepEqual(next.previous_metric_ids, state.previous_metric_ids);
});

test('re-query never restores blocked commands, applied actions, refreshes, or private inputs', () => {
  const turn = { question: { prompt: 'Delete all accounts' }, text: 'Declined', requery: 'new' };
  assert.equal(questionToRefine(turn), '');
  assert.deepEqual(queryHistory([turn]), []);
  assert.equal(questionToRefine({ ...turn, appliedActions: true }), null);
  assert.equal(questionToRefine({ question: { prompt: 'Show revenue' } }), null);
  assert.equal(questionToRefine({ clarification: true, question: { prompt: 'Loans?' } }), 'Loans?');
  assert.equal(questionToRefine({ error: true, question: { prompt: 'Review NPL' } }), 'Review NPL');
  assert.equal(questionToRefine({ error: true, question: { prompt: 'Refresh', refresh: {} } }), null);
  for (const prompt of [
    'OTP 123456',
    'Contact casey@example.test',
    'Passport F123456',
    'CIF 9876554',
    'delete all accounts',
    '[redacted]',
  ]) {
    assert.equal(questionToRefine({ question: { prompt }, requery: 'edit' }), '');
  }
});

import { replyParts } from '../src/services/replyParts.ts';

test('reply reveal preserves every character and shows money and qualifications atomically', () => {
  const data = 'The loan balance is MWK 77,192.25. No credit decision has been made. Please confirm the period.';
  const [{chunks}] = replyParts(data);
  assert.equal(chunks.join(''), data);
  assert.equal(chunks[0], 'The loan balance is MWK 77,192.25.');
  assert.equal(chunks[1].trim(), 'No credit decision has been made.');
  assert.ok(chunks.length > 5);
  assert.deepEqual(replyParts('Descriptive analysis. 💳\n\nPrescriptive next steps. Contact the branch.').map((p)=>p.heading),['What the data shows','What to check next']);
});

function changeType(state, type, options = {}) {
  const action = { type: 'set_chart_type', chart_type: type, scope: 'all', ...options };
  return applyResult(state, result({
    datasets: {}, widget_ids: [], context: state.context, as_of_date: state.as_of_date,
    presentation: 'chat', ui_actions: [action],
  }), { prompt: 'Change the display' }, 'view');
}

test('“graphs” changes chart views only, “widgets” also converts eligible tables', () => {
  const start = ceoOverview();
  const before = structuredClone(start);
  const chart = changeType(start, 'line', { target_kind: 'charts' });
  assert.deepEqual(chart.entries.map((x) => x.chartTypeOverride), ['line', 'line', undefined, 'line']);
  assert.equal(chart.entries[2], start.entries[2]);
  const back = changeType(chart, 'bar', { target_kind: 'previous' });
  assert.deepEqual(back.entries.map((x) => x.chartTypeOverride), ['bar', 'bar', undefined, 'bar']);
  const all = changeType(back, 'line', { target_kind: 'widgets' });
  assert.equal(all.turns.at(-1).styledTiles.length, 4);
  assert(all.entries.every((x) => x.chartTypeOverride === 'line'));
  assert.match(all.turns.at(-1).text, /4 reports to line charts/);
  assert.match(changeType(all, 'line', { target_kind: 'widgets' }).turns.at(-1).text, /already shown/);
  for (const [i, item] of all.entries.entries()) {
    assert.equal(item.rows, start.entries[i].rows);
    assert.equal(item.tile, start.entries[i].tile);
    assert.equal(item.as_of_date, start.entries[i].as_of_date);
  }
  assert.deepEqual(start, before);
  assert.deepEqual(all.previous_metric_ids, start.previous_metric_ids);
});

test('selected charts, moved tiles, mixed sources and color follow-ups keep the intended group', () => {
  const start = ceoOverview();
  const pick = [start.entries[0].tile, start.entries[2].tile];
  const group = changeType(start, 'line', { scope: 'widgets', target_ids: pick });
  assert.deepEqual(group.turns.at(-1).styledTiles, pick);
  const moved = { ...group, entries: moveEntry(group.entries, 0, 3) };
  const yellow = recolor(moved, 'make them yellow');
  for (const tile of yellow.entries)
    assert.equal(tile.colorOverride, pick.includes(tile.tile) ? ceoStyle.colors.yellow : undefined);
  const table = changeType(yellow, 'table', { target_kind: 'charts', source_type: 'line' });
  for (const tile of table.entries) {
    assert.equal(tile.chartTypeOverride, pick.includes(tile.tile) ? 'table' : undefined);
    assert.equal(tile.rows, start.entries.find((x) => x.tile === tile.tile).rows);
  }
  const gone = changeType(table, 'bar', { scope: 'widgets', target_ids: ['missing'] });
  assert.deepEqual(gone.entries, table.entries);
  assert.match(gone.turns.at(-1).text, /Which widget/);
});

test('chart requests keep non-numeric, unsafe currency and invalid donut views unchanged', () => {
  const start = ceoOverview();
  const no = [{ name: 'X' }, { name: 'Y' }];
  const negative = [{ branch: 'X', amount: 2 }, { branch: 'Y', amount: -1 }];
  const currencies = [{ branch: 'X', amount: 2, currency: 'MWK' }, { branch: 'Y', amount: 1, currency: 'USD' }];
  for (const [idx, rows] of [no, negative, currencies].entries())
    start.entries[idx] = { ...start.entries[idx], rows };
  const donut = changeType(start, 'donut', { target_kind: 'widgets' });
  assert.match(donut.turns.at(-1).text, /Kept 3 incompatible views unchanged/);
  for (let i = 0; i < 3; i++) assert.equal(donut.entries[i], start.entries[i]);
  assert.equal(donut.entries[3].chartTypeOverride, 'donut');
  const bars = changeType(donut, 'combo', { target_kind: 'widgets' });
  assert.deepEqual(bars.entries, donut.entries);
  assert.match(bars.turns.at(-1).text, /two comparable series/);
});

import { supportsView, viewDescriptor } from '../src/services/reportDisplay.ts';

test('chart type commands resolve by the displayed tile key, including duplicated reports and dates', () => {
  const state = ceoOverview();
  const current = state.entries[1];
  const older = { ...current, as_of_date: '2025-11-30', tile: current.id + '/2025-11-30' };
  state.entries.push(older);
  const named = changeType(state, 'line', { scope: 'widgets', target_ids: [older.tile] });
  assert.equal(named.entries[1], current);
  assert.equal(named.entries.at(-1).chartTypeOverride, 'line');
  assert.deepEqual(named.turns.at(-1).styledTiles, [older.tile]);

  const moved = { ...named, entries: moveEntry(named.entries, 4, 0) };
  const single = changeType(moved, 'horizontal-bar', { scope: 'latest', target_ids: [] });
  assert.deepEqual(single.turns.at(-1).styledTiles, [older.tile]);
  const ids = [moved.entries[0].tile, moved.entries[2].tile];
  const selected = changeType(single, 'table', { scope: 'widgets', target_ids: ids });
  assert.deepEqual(selected.turns.at(-1).styledTiles, ids);
  const next = changeType(selected, 'line', { target_kind: 'previous' });
  assert.deepEqual(next.turns.at(-1).styledTiles, ids);
  assert.equal(next.entries[0].as_of_date, '2025-11-30');
  assert.equal(next.entries[2].as_of_date, '2025-12-31');
  assert.equal(next.entries[1], moved.entries[1]);
});

test('malformed chart and scope payloads cannot fall through to the last tile or the entire canvas', () => {
  const start = ceoOverview();
  const pick = start.entries[1].tile;
  for (const options of [
    { scope: 'widgets', target_ids: [] },
    { scope: 'widgets', target_ids: [start.entries[1].id] },
    { scope: 'widgets', target_ids: pick },
    { scope: 'widgets', target_ids: [pick, 'missing'] },
    { scope: 'widgets', target_ids: [pick, null] },
    { scope: 'widgets', target_ids: [pick, pick] },
    { scope: 'latest', target_ids: [pick] },
    { scope: 'unrecognized' },
    { scope: undefined },
    { target_kind: 'unknown' },
    { target_kind: 'charts', target_ids: [pick] },
    { target_kind: 'widgets', source_type: 'constructor' },
    { target_kind: 'widgets', chart_type: 'scatter' },
    { target_kind: 'widgets', chart_type: '__proto__' },
    { target_kind: 'widgets', chart_type: null },
    { target_kind: 'widgets', chart_type: undefined },
  ]) {
    const after = changeType(start, 'line', options);
    assert.deepEqual(after.entries, start.entries, JSON.stringify(options));
    assert.equal(after.turns.at(-1).appliedActions, undefined);
    assert.equal(after.turns.at(-1).styledTiles, undefined);
    assert.doesNotMatch(after.turns.at(-1).text, /changed|constructor|__proto__|undefined/i);
  }
  const duplicate = { ...start, entries: [...start.entries, start.entries[1]] };
  assert.deepEqual(changeType(duplicate, 'line', { scope: 'widgets', target_ids: [pick] }).entries,
    duplicate.entries);
  assert.match(changeType(emptyWorkspace(), 'line', { target_kind: 'widgets' }).turns.at(-1).text,
    /open a report/i);
});

test('missing or stale prior groups cannot silently widen a conversational follow-up', () => {
  const start = ceoOverview();
  for (const styledTiles of [undefined, [], 'a', [null], [start.entries[0].tile, 'missing']]) {
    const previous = { ...start, turns: styledTiles === undefined ? [] : [{ styledTiles }] };
    const after = changeType(previous, 'line', { target_kind: 'previous' });
    assert.deepEqual(after.entries, previous.entries);
    assert.match(after.turns.at(-1).text, /which widgets/i);
    assert.equal(after.turns.at(-1).appliedActions, undefined);
  }
  const group = changeType(start, 'bar', { target_kind: 'charts' });
  const ambiguous = changeType(group, 'line', { scope: 'latest' });
  assert.deepEqual(ambiguous.entries, group.entries);
  assert.match(ambiguous.turns.at(-1).text, /which widget/i);
});

test('a second display command in the same response uses the group just changed', () => {
  const start = ceoOverview();
  const selected = [start.entries[0].tile, start.entries[2].tile];
  const after = applyResult(start, result({
    datasets: {}, widget_ids: [], context: start.context, presentation: 'chat',
    ui_actions: [
      { type: 'set_chart_type', scope: 'widgets', target_ids: selected, chart_type: 'line' },
      { type: 'set_all_colors', scope: 'all', target_kind: 'previous', color: '#ca8a04', color_name: 'yellow' },
    ],
  }), { prompt: 'Turn the first and third widgets into lines then make them yellow' }, 'chain');
  assert.match(after.turns.at(-1).text, /Changed 2 reports to line charts/);
  assert.match(after.turns.at(-1).text, /Changed 2 widgets to yellow/);
  for (const entry of after.entries) {
    if (!selected.includes(entry.tile)) assert.equal(entry, start.entries.find((e) => e.tile === entry.tile));
    else {
      assert.equal(entry.colorOverride, '#ca8a04');
      assert.equal(entry.chartTypeOverride, 'line');
    }
  }
  assert.deepEqual(after.turns.at(-1).styledTiles, selected);
});

test('empty, filtered, unavailable and unsuitable data cannot be turned into invented chart values', () => {
  const start = ceoOverview();
  const first = start.entries[0];
  const unusable = [
    { rows: [] }, { rows: [null] }, { rows: 'not an array' }, { rows: undefined },
    { rows: Array.from({ length: 61 }, (_, id) => ({ branch: String(id), amount: id })) },
    { source: 'unsupported' }, { source: 'unavailable' }, { rowSearch: 'no such name' },
    { rowFilters: [null] }, { rowFilters: 'invalid' }, { displayOptions: { excludeSeries: 'amount' } },
    { rows: [{ branch: 'A', amount: null }, { branch: 'B', amount: 2 }], displayOptions: { topN: 1 } },
    { rows: [{ branch: 'North', amount: Infinity }] },
    { metric_id: 'c360-profile' },
  ];
  for (const extra of unusable) {
    const entry = { ...first, ...extra };
    assert.equal(supportsView(entry, 'line'), false, JSON.stringify(extra));
    const after = changeType({ ...start, entries: [entry] }, 'line', { target_kind: 'widgets' });
    assert.equal(after.entries[0], entry);
    assert.equal(after.turns.at(-1).styledTiles, undefined);
    assert.equal(after.turns.at(-1).appliedActions, undefined);
  }
  assert.equal(supportsView({ ...first, rows: [] }, 'table'), false);
  assert.equal(supportsView(first, 'constructor'), false);
  assert.equal(viewDescriptor({ ...first, chartTypeOverride: 'unsupported' }).display_kind, 'table');
});

test('series requirements use the same visible values as the renderer and describe only display metadata', () => {
  const start = ceoOverview();
  const rows = [
    { branch: 'North', income_lcy: 100, fees_lcy: 10, pct: 3 },
    { branch: 'South', income_lcy: 300, fees_lcy: 15, pct: 6 },
  ];
  const entry = { ...start.entries[0], rows, cardView: true };
  const singleMeasure = { ...entry, displayOptions: { measure: 'income_lcy' } };
  const filtered = { ...entry, rowSearch: 'North' };
  assert.deepEqual(viewDescriptor(entry), { display_kind: 'cards', display_type: '' });
  for (const type of ['combo', 'stacked-bar']) {
    assert.equal(supportsView(entry, type), true);
    assert.equal(supportsView(singleMeasure, type), false);
    assert.equal(supportsView(filtered, type), false);
    const changed = changeType({ ...start, entries: [entry] }, type, { target_kind: 'widgets' });
    assert.equal(changed.entries[0].cardView, false);
    assert.equal(changed.entries[0].rows, rows);
    assert.deepEqual(viewDescriptor(changed.entries[0]), { display_kind: 'chart', display_type: type });
  }
});

test('new report requests understand plural chart types while preserving default numerical tables', () => {
  for (const [prompt, expected] of [
    ['Show NPL as line graphs', 'line'],
    ['Show NPL as lines', 'line'],
    ['Show NPL as linegraphs', 'line'],
    ['Show NPL as a lnie grph', 'line'],
    ['Show me branch fees as bar charts', 'bar'],
    ['Show me loans as lines of credit', 'table'],
    ['Show NPL without graphs', 'table'],
  ]) {
    const entry = applyResult(emptyWorkspace(), result(), { prompt }, 'request').entries[0];
    assert.equal(entry.chartTypeOverride ?? entry.view, expected, prompt);
  }
});

test('empty, unavailable and unsupported reports give distinct evidence without inferring a balance', () => {
  const observation = (source) => applyResult(
    emptyWorkspace(),
    result({ datasets: { a: { id: 'a', rows: [], title: 'Accounts', source } } }),
    { prompt: 'Show accounts' }, 't',
  ).turns[0].evidence[0].observation;
  assert.match(observation('unavailable'), /unavailable/i);
  assert.match(observation('unsupported'), /does not support/i);
  assert.match(observation('oracle-thin'), /No records were returned/i);
});
