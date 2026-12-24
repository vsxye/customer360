import type { ChartDisplayOptions, ChartType, DashboardId } from '../types/dashboard';
import type {
  Agent,
  Choice,
  Context,
  CreditAssessment,
  Dataset,
  EmailDraft,
  QueryResult,
  UiAction,
} from './bankingWorkbenchApi';
import type { RowFilter } from './filters';
import { supportsView, validViewType, viewDescriptor } from './reportDisplay.ts';
import { collectEvidence, type Evidence } from './evidence.ts';

export const dashboards: Record<DashboardId, string> = {
  'all-scope': 'All Scope',
  'customer-360': 'Customer 360',
  rm: 'RM',
  ceo: 'CEO',
  cfo: 'CFO',
  'head-of-business': 'Head of Business',
  marketing: 'Marketing',
  credit: 'Credit',
  'agency-banking': 'Branch / Agency',
};
export const dashboardIds = Object.keys(dashboards) as DashboardId[];
// Shared navigation for the dashboard strip, settings tabs and account menu.
export function navigationIndex(
  key: string,
  index: number,
  length: number,
  orientation: 'horizontal' | 'vertical',
) {
  if (length <= 0) return undefined;
  if (key === 'Home') return 0;
  if (key === 'End') return length - 1;
  if (key === (orientation === 'horizontal' ? 'ArrowRight' : 'ArrowDown')) return (index + 1) % length;
  if (key === (orientation === 'horizontal' ? 'ArrowLeft' : 'ArrowUp')) return (index + length - 1) % length;
  return undefined;
}

// The server enforces data access. Mirror its explicit dashboard grants in
// navigation, history and handoffs. An empty allowlist must stay empty.
export function permittedDashboards(grants: string[] | undefined) {
  return dashboardIds.filter((id) => grants?.includes(id));
}

const fixtureSource = typeof __C360_TEST_FIXTURE__ !== 'undefined' && __C360_TEST_FIXTURE__
  ? 'Synthetic Demo Data' : 'Unavailable';
export const sources = {
  'oracle-thin': 'Oracle',
  'postgres-snapshot': 'PostgreSQL snapshot',
  demo: fixtureSource,
  'demo-reporting': fixtureSource,
  unavailable: 'Unavailable',
  unsupported: 'Unsupported',
  partial: 'Partial',
};

export type Question = {
  prompt: string;
  ids?: string[];
  account_id?: string;
  label?: string;
  refresh?: { tile: string; date: string };
};
export type Entry = Dataset & {
  id: string;
  tile: string;
  question: Question;
  order: number;
  monochrome?: boolean;
  colorOverride?: string;
  gradient?: string[];
  gradientDirection?: 'horizontal' | 'vertical' | 'diagonal';
  gradientSpread?: 'inside' | 'across';
  seriesColors?: Record<number, string>;
  chartTypeOverride?: ChartType;
  displayOptions?: ChartDisplayOptions;
  rowFilters?: RowFilter[];
  rowSearch?: string;
  forceFull?: boolean;
  width?: 'half' | 'third';
  subtitle?: string;
  headerTheme?: 'navy' | 'teal' | 'slate-blue' | 'charcoal';
  hiddenColumns?: string[];
  cardView?: boolean;
  tall?: boolean;
  collapsed?: boolean;
};
export type Turn = {
  question: Question;
  clarification?: boolean;
  requery?: 'edit' | 'new';
  appliedActions?: boolean;
  // References are tile keys on this conversation, never row values.
  styledTiles?: string[];
  shownTiles?: string[];
  text: string;
  agent?: Agent;
  trace?: QueryResult['trace'];
  audit?: string;
  evidence?: Evidence[];
  method?: 'assessment' | 'selection' | 'matched' | 'scenario';
  choices?: Choice[];
  account_selection?: QueryResult['account_selection'];
  account_kind?: 'loan' | 'deposit';
  datasets?: Dataset[];
  credit?: CreditAssessment | null;
  emailDraft?: EmailDraft | null;
  error?: boolean;
  needsIdentifier?: boolean;
  at: string;
};
export type Workspace = {
  context: Context;
  as_of_date: string;
  turns: Turn[];
  entries: Entry[];
  previous_metric_ids: string[];
  background?: string;
  credit?: CreditAssessment | null;
};
export function emptyWorkspace(date = '2025-12-31'): Workspace {
  return {
    context: { cif: '', account_id: '', rm_id: '', branch_code: '', currency: '' },
    as_of_date: date,
    turns: [],
    entries: [],
    previous_metric_ids: [],
  };
}

// Carry just the scope of a specialist's suggested destination.
export function handoff(state: Workspace, target: DashboardId, prompt: string) {
  const next = emptyWorkspace(state.as_of_date);
  const { cif, account_id, masked_account, branch_code, currency, rm_id } = state.context;
  if (target === 'customer-360' && /^CIF\s+\S+$/i.test(prompt)) return next;
  Object.assign(next.context, { branch_code, currency });
  if (target === 'customer-360' || target === 'credit') {
    Object.assign(next.context, { cif, account_id, masked_account });
  }
  if (target === 'rm') next.context.rm_id = rm_id;
  return next;
}

// A typed single-report request can be handed to another authorized specialist.
// Explicit picks, mixed report sets and refreshes retain their original board.
export function reportDestination(
  target: DashboardId,
  result: QueryResult,
  question: Question,
  available: DashboardId[],
) {
  const owner = result.agent?.dashboard_id;
  if (
    !owner ||
    owner === target ||
    !available.includes(owner) ||
    question.ids?.length ||
    question.refresh ||
    result.widget_ids.length !== 1 ||
    result.ui_actions?.some((action) => action.type === 'switch_dashboard')
  )
    return null;
  const report = Object.values(result.datasets ?? {})[0] ?? result.custom_widgets?.[0];
  if (!report || ['unsupported', 'unavailable'].includes(report.source)) return null;
  // Never display a bank report as if it were restricted to the prior CIF.
  const { branch_code, currency, cif, account_id, masked_account, rm_id } = result.context;
  const context = { ...emptyWorkspace().context, branch_code, currency };
  if (report.scope === 'customer' || report.scope === 'account' || result.credit_assessment) {
    Object.assign(context, { cif, account_id, masked_account });
  }
  if (report.scope === 'relationship-manager') context.rm_id = rm_id;
  return { owner, context };
}

const specificAccount =
  /\b(?:this|that|selected|specific|which|one|individual|single) (?:loan |deposit )?account\b/i;
const customerRef =
  /^(?:(?:cif|customer (?:number|id)|account(?: number)?)\s*(?:[:#=]\s*|\s+)[\w-]*\d[\w-]*|DEMO-(?:CIF|AC|LN)-[\d-]+|\d+)$/i;
const customerRequest =
  /\b(?:which (?:demo )?customer|(?:enter|provide|supply|choose) (?:a |the )?(?:customer (?:number|id)|CIF))\b/i;
const accountRequest =
  /\b(?:select|choose|pick|specify|which|switch to) (?:(?:an?|the|one|another|current|different|linked|single|specific|all|customer) )*(?:(?:loan |deposit )?accounts?(?! number)|loan(?= or ))\b/i;
const pickerOnly =
  /^(?:(?:please|pls) )?(?:(?:let me )?(?:choose|select|pick|switch|change)(?: to)? |show (?:my |the )?linked )(?:(?:an?|one|the|my|another|different|linked|specific) )?(?:accounts?|accts?)(?: or (?:all|every)(?: (?:customer )?accounts?)?)?[?.! ]*$/i;
const defaultAccountAction = /^show (all customer accounts|accounts and balances|loan position)$/i;

// Legacy conversations can ask for an account in the report message alone.
type Selection = Pick<Turn, 'account_selection' | 'account_kind'>;
export function selectionFor(source: Selection, text: string): Selection {
  const match = accountRequest.exec(text);
  if (!source.account_selection && !match) return {};
  const account_kind =
    source.account_kind ??
    (/\bloan\b/i.test(match?.[0] ?? '')
      ? 'loan'
      : /\bdeposit\b/i.test(match?.[0] ?? '')
        ? 'deposit'
        : undefined);
  const single =
    /\b(?:compare|both periods|single account|one account only)\b/i.test(text) &&
    !/\bor (?:choose )?all\b/i.test(text);
  return {
    account_selection: source.account_selection || (single ? 'one' : 'one_or_all'),
    ...(account_kind ? { account_kind } : {}),
  };
}

export function resultSelection(result: QueryResult): Selection {
  const data = [...Object.values(result.datasets ?? {}), ...(result.custom_widgets ?? [])];
  return selectionFor(result, [result.summary, ...data.map((d) => d.message)].join('\n'));
}

export function pendingAccountTurn(state: Workspace): Turn | undefined {
  const turn = state.turns.at(-1);
  if (!turn) return;
  const reports =
    turn.datasets ??
    (turn.error ? [] : state.entries.filter((entry) => entry.question.prompt === turn.question.prompt));
  const selection = selectionFor(turn, [turn.text, ...reports.map((d) => d.message)].join('\n'));
  if (!selection.account_selection && !turn.choices?.some((c) => typeof c.account_id === 'string')) return;
  const previous = state.turns.at(-2);
  const question =
    previous?.clarification && customerRequest.test(previous.text) && customerRef.test(turn.question.prompt)
      ? previous.question
      : turn.question;
  return { ...turn, ...selection, question };
}

// The resolver proves current ownership. A turn can narrow that list further
// (for example, accounts present in both reporting periods), never expand it.
export function eligibleAccounts<T extends { account_id: string; kind: string }>(verified: T[], turn?: Turn) {
  const offered = new Set(
    turn?.choices?.map((choice) => choice.account_id).filter((id) => typeof id === 'string'),
  );
  return {
    all: turn?.account_selection !== 'one' && (!offered.size || offered.has('')),
    accounts: verified.filter(
      (account) =>
        account.account_id &&
        (!offered.size || offered.has(account.account_id)) &&
        (!turn?.account_kind || account.kind === turn.account_kind),
    ),
  };
}

export function choiceQuestion(choice: Choice, latest?: Turn): Question {
  let prompt = choice.prompt;
  let ids = choice.metric_id ? [choice.metric_id] : undefined;
  if (choice.account_id !== undefined && latest) {
    // Re-query the requested report with the verified selector. Replaying a CIF
    // here would re-resolve the customer and discard the selected account.
    const report = latest.question.prompt
      .replace(/\b(?:CIF\s*[:#=]?\s*[\w-]*\d[\w-]*|DEMO-CIF-\d+)\b/gi, '')
      .trim();
    const original =
      latest.choices?.find((c) => c.account_id && specificAccount.test(c.prompt))?.prompt ?? report;
    const pending = latest.account_selection || latest.clarification || specificAccount.test(original);
    if (pending && report && !customerRef.test(report) && !pickerOnly.test(report)) {
      if (defaultAccountAction.test(prompt)) prompt = original;
      if (!choice.account_id) prompt = prompt.replace(specificAccount, 'all customer accounts');
      ids = latest.question.ids?.length ? latest.question.ids : ids;
    }
  } else if (latest?.clarification && !ids) {
    const resumed = resumeQuestion({ prompt }, latest);
    prompt = resumed.prompt;
    if (/^(CIF|RM ID) \S+ /i.test(prompt)) ids = latest.question.ids;
  }
  return { prompt, label: choice.label, account_id: choice.account_id, ...(ids ? { ids } : {}) };
}

export function resumeQuestion(question: Question, latest?: Turn): Question {
  if (!latest?.clarification || question.ids || question.refresh || question.account_id !== undefined)
    return question;
  const prompt = question.prompt.trim();
  const manager = /^(?:rm(?: id)?\s+[\w-]+|DEMO-RM-\d+)$/i;
  const response = typeof __C360_TEST_FIXTURE__ !== 'undefined' && __C360_TEST_FIXTURE__
    ? latest.text.replace(/^Synthetic Demo Data · /, '') : latest.text;
  if (
    !(customerRef.test(prompt) && (customerRequest.test(response) || latest.account_selection)) &&
    !(manager.test(prompt) && /^(?:Which relationship manager|Choose an RM ID)/.test(response))
  )
    return question;
  const prior = latest.question.prompt;
  if (/\b(?:CIF|RM ID|account number)\s*[:#]?\s*\S*\d|\bDEMO-(?:CIF|AC|LN|RM)-/i.test(prior)) return question;
  const named = /^\d+$/.test(prompt)
    ? 'CIF ' + prompt
    : prompt.replace(/^(?:cif|customer (?:id|number))\s*(?:[:#=]\s*|\s+)/i, 'CIF ');
  const combined = named + ' ' + prior;
  if (combined.length > 2000) return question;
  return { ...question, prompt: combined, ids: latest.question.ids };
}

// The account selector is sufficient for subsequent requests. Keep raw
// identifiers out of saved titles, questions, widget refreshes and chat history.
const accountReference =
  /\b(?:(?:loan\s+)?(?:account(?:\s+(?:number|no\.?))?|acct)\s*(?:[=:#]\s*|\s+)(?=[\w-]*\d)[\w-]+|DEMO-(?:AC|LN)-\d+(?:-\d+)?)\b/gi;
export function savedQuestion(question: Question, context?: Context): Question {
  const prompt = question.prompt.replace(accountReference, 'selected account');
  if (prompt === question.prompt) return question;
  const label = question.prompt.replace(accountReference, 'account ' + (context?.masked_account || '••••'));
  return { ...question, label, prompt, account_id: context?.account_id || undefined };
}

// Restore only the saved wording. Never copy selector tokens, forced report IDs,
// private details, layout commands or a past customer-switch confirmation into an edit.
const privateInput =
  /\[redacted\]|\b(?:pin|password|passcode|cvv|otp|passport|national[ _-]?id|dob|mobile|telephone|phone)\b|[\w.+-]+@[\w.-]+|(?:\d[ -]?){13,19}|^\d{6,}$|\b(?:cif|customer (?:no|id|number)|rm id)\s*[:#=]?\s*(?!DEMO-)[\w-]*\d/i;
const command =
  /\b(?:delete|clear|remove|apply|rename|reset|close|approve|disburse|update|modify|execute|drop|send money|transfer funds|make a payment)\b/i;
export function questionToRefine(turn: Turn): string | null {
  if (turn.appliedActions || turn.question.refresh || !(turn.requery || turn.clarification || turn.error))
    return null;
  if (turn.requery === 'new' || turn.needsIdentifier) return '';
  const { prompt } = savedQuestion(turn.question);
  return privateInput.test(prompt) || command.test(prompt) ? '' : prompt;
}

export function queryHistory(turns: Turn[], editing?: Turn) {
  return turns
    .filter(
      (turn) =>
        turn !== editing &&
        !turn.error &&
        turn.requery !== 'new' &&
        !privateInput.test(turn.question.prompt),
    )
    .slice(-5)
    .flatMap((turn) => [
      { role: 'user', content: turn.question.prompt },
      { role: 'assistant', content: turn.text },
    ]);
}

export function expectsVisual({ prompt, ids }: Question) {
  if (ids?.length) return true;
  if (/\b(?:inline|in chat|without (?:a |the )?(?:chart|widget|dashboard)|chat only)\b/i.test(prompt))
    return false;
  if (
    /^\s*(?:show me why|explain|why|what|how|tell me|change|make it|color|remove|clear|switch|rename)\b/i.test(
      prompt,
    )
  )
    return false;
  return (
    /\b(chart|graph|plot|widget|visuali[sz]e|dashboard|report|table)\b/i.test(prompt) ||
    /^\s*(?:show|display|draw|create)\b/i.test(prompt)
  );
}

function requestedView(prompt: string): Dataset['view'] | 'chart' {
  const text = prompt
    .normalize('NFKC')
    .toLowerCase()
    .replace(/[-_]+/g, ' ')
    .replace(/\s+/g, ' ')
    .replace(/\b(?:chrt|chrat)s?\b/g, 'chart')
    .replace(/\b(?:grph|grahp)s?\b/g, 'graph')
    .replace(/\b(line|bar|pie|combo|donut)(charts?|graphs?)\b/g, '$1 $2')
    .replace(/\b(?:lnie|lne)\b/g, 'line')
    .replace(/\b(?:horizonal|horzontal)\b/g, 'horizontal');
  if (/\b(?:tables?|tabular|grid|spreadsheet|no charts?|without (?:a )?(?:charts?|graphs?))\b/.test(text))
    return 'table';
  if (/\bhorizontal bars?\b/.test(text)) return 'horizontal-bar';
  if (/\bstacked bars?\b/.test(text)) return 'stacked-bar';
  if (/\b(?:combo|combination|bars? and lines?|lines? and bars?)\b/.test(text)) return 'combo';
  if (/\b(?:(?:lines?|trend) (?:plots?|charts?|graphs?)|as (?:a )?lines?(?! of\b))\b/.test(text)) return 'line';
  if (/\b(?:pies?|donuts?|doughnuts?)\b/.test(text)) return 'donut';
  if (/\b(?:bars? (?:plots?|charts?|graphs?)|as (?:a )?bars?)\b/.test(text)) return 'bar';
  if (/\b(?:charts?|graphs?|plots?|graphical(?:ly)?|visuali[sz](?:e|ation))\b/.test(text)) return 'chart';
  return undefined;
}

function reportView(data: Dataset, prompt: string, overview: boolean, previous?: Entry) {
  const request = requestedView(prompt);
  if (request === 'chart') {
    // Recover a chart even when a previous manual table toggle or the
    // server's tabular comparison default would otherwise override it.
    const view = data.view && data.view !== 'table' ? data.view : data.rows.length === 1 ? 'bar' : undefined;
    return { view, chartTypeOverride: undefined };
  }
  if (request) return { view: request, chartTypeOverride: request };
  if (data.replace_previous && previous)
    return { view: previous.view, chartTypeOverride: previous.chartTypeOverride };
  if (!overview && data.rows.some((row) => Object.values(row).some((value) => typeof value === 'number'))) {
    return { view: 'table' as const, chartTypeOverride: undefined };
  }
  const baseTable = ['c360-accounts', 'c360-profile', 'c360-loan-position', 'c360-products'].includes(
    data.id ?? '',
  );
  return { view: data.view ?? (baseTable ? ('table' as const) : undefined), chartTypeOverride: undefined };
}

function styled(entry: Entry, action: UiAction, index: number): Entry {
  switch (action.type) {
    case 'set_gradient':
      if ((action.palette?.length ?? 0) < 2) return entry;
      return {
        ...entry,
        colorOverride: undefined,
        seriesColors: undefined,
        gradient: action.palette,
        gradientDirection: action.direction,
        gradientSpread: action.spread,
      };
    case 'set_palette':
    case 'set_all_colors':
    case 'set_widget_color':
    case 'reset_colors': {
      const color = action.palette?.length ? action.palette[index % action.palette.length] : action.color;
      return {
        ...entry,
        colorOverride: color,
        monochrome: action.type === 'reset_colors',
        gradient: undefined,
        seriesColors: undefined,
      };
    }
    case 'set_series_color':
      return action.color
        ? { ...entry, seriesColors: { ...entry.seriesColors, [action.series_index ?? 0]: action.color } }
        : entry;
    case 'rename_widget':
      return { ...entry, title: String(action.value || entry.title) };
    case 'set_widget_size':
      return {
        ...entry,
        forceFull: action.size === 'full',
        width: action.size === 'full' ? undefined : action.size,
      };
    case 'set_chart_type':
      return { ...entry, cardView: false, chartTypeOverride: action.chart_type };
    case 'set_chart_option': {
      if (!action.option) return entry;
      const prior = entry.displayOptions;
      const value =
        action.option === 'excludeSeries'
          ? [...(prior?.excludeSeries ?? []), String(action.value)]
          : action.value;
      return {
        ...entry,
        displayOptions: action.option === 'reset' ? undefined : { ...prior, [action.option]: value },
      };
    }
    default:
      return entry;
  }
}

function tileList(value: unknown): value is string[] {
  return Array.isArray(value) && value.length > 0 &&
    value.every((id) => typeof id === 'string' && !!id.trim()) && new Set(value).size === value.length;
}

// Never widen a partial or stale selection to a report ID. The same report
// can appear on this canvas more than once, including at different dates.
function exactTiles(entries: Entry[], keys: unknown): keys is string[] {
  if (!tileList(keys) || keys.length > entries.length) return false;
  const counts = new Map<string, number>();
  for (const { tile } of entries) counts.set(tile, (counts.get(tile) ?? 0) + 1);
  return keys.every((key) => counts.get(key) === 1);
}

function validChartAction(action: UiAction, entries: Entry[]) {
  if (!validViewType(action.chart_type)) return false;
  if (action.source_type !== undefined && !validViewType(action.source_type)) return false;
  if (action.scope === 'widgets') return action.target_kind === undefined && exactTiles(entries, action.target_ids);
  if (action.target_ids !== undefined && (!Array.isArray(action.target_ids) || action.target_ids.length))
    return false;
  if (action.scope === 'latest') return action.target_kind === undefined;
  return action.scope === 'all' &&
    (action.target_kind === 'widgets' || action.target_kind === 'charts' || action.target_kind === 'previous');
}

function earlierTargets(state: Workspace, plural: boolean): string[] | undefined {
  // Use the group the user actually saw, even if tiles have since moved.
  // A new, single report does not replace the last plural referent.
  for (let i = state.turns.length - 1; i >= 0; i--) {
    const turn = state.turns[i];
    if (turn.error || turn.clarification) continue;
    if (turn.styledTiles !== undefined)
      return tileList(turn.styledTiles) ? turn.styledTiles : [];
    if (turn.shownTiles !== undefined) {
      if (!tileList(turn.shownTiles)) return [];
      if (!plural || turn.shownTiles.length > 1) return turn.shownTiles;
    }
    if (turn.appliedActions) break;
  }
  return undefined;
}

function viewFeedback(action: UiAction, matches: Entry[], eligible: Entry[], total: number): string {
  if (!total) return 'Open a report first, then ask me to change its view.';
  if (!validViewType(action.chart_type))
    return 'Which view would you like? Choose table, line, bar, horizontal bar, stacked bar, combo or donut.';
  if (!matches.length) {
    if (action.source_type) return 'No matching chart type is open. Which view should I change?';
    if (action.target_kind === 'charts') return 'There are no charts here yet. Say “change all widgets to line charts” to include tables.';
    if (action.target_kind === 'previous') return 'Those reports are no longer open. Which widgets should I change?';
    return 'Which widget should I change? Use its title or position.';
  }
  const names: Record<ChartType, string> = {
    line: 'line', bar: 'bar', 'stacked-bar': 'stacked bar', 'horizontal-bar': 'horizontal bar',
    combo: 'bar and line', donut: 'donut', table: 'table',
  };
  const type = action.chart_type;
  const count = eligible.length;
  const chart = names[type] + (type === 'table' ? '' : ' chart');
  if (!count) {
    if (type === 'donut') return 'A donut chart needs nonnegative values and a positive total. I kept the existing views.';
    if (type === 'stacked-bar' || type === 'combo') return 'This view needs two comparable series. I kept the existing views.';
    return 'I kept the original views. Choose up to 60 rows with comparable numeric values.';
  }
  const same = eligible.every((entry) => viewDescriptor(entry).display_type === type);
  const subject = count === 1 ? eligible[0].title || 'the report' : count + ' reports';
  const format = count === 1 ? 'a ' + chart : chart + 's';
  const text = same
    ? subject + (count === 1 ? ' is already shown as ' : ' are already shown as ') + format + '.'
    : 'Changed ' + subject + ' to ' + format + '.';
  const skipped = matches.length - count;
  return text + (skipped ? ' Kept ' + skipped + ' incompatible ' + (skipped === 1 ? 'view' : 'views') + ' unchanged.' : '');
}

function colorFeedback(action: UiAction, matches: Entry[], total: number, unchanged: boolean): string {
  if (!total) return 'There are no widgets here yet. Open Reports and choose one to add to the canvas.';
  const charts = action.target_kind === 'charts';
  if (!matches.length) {
    if (charts) return 'There are no charts on this canvas. Switch a report to Chart or ask me to color all widgets.';
    if (action.target_kind === 'previous') return 'Those widgets are no longer on this canvas. Which ones should I change?';
    return 'Which widget should I change? Use its report name or say “all widgets”.';
  }
  const count = matches.length;
  const name = count === 1 ? matches[0].title || 'the widget' : (count === total ? 'all ' : '') + count + (charts ? ' charts' : ' widgets');
  const label = action.color_name || action.color;
  const color = label && /^(?:[a-z][a-z -]{0,30}|#[a-f0-9]{6})$/i.test(label) ? label : '';
  if (action.type === 'reset_colors') return 'Reset the colors on ' + name + '.';
  if (!color) return 'Updated the colors on ' + name + '.';
  if (unchanged) return name[0].toUpperCase() + name.slice(1) + (count === 1 ? ' is' : ' are') + ' already ' + color + '.';
  return 'Changed ' + name + ' to ' + color + '.';
}

export function applyResult(
  state: Workspace,
  result: QueryResult,
  question: Question,
  at: string,
  overview = false,
): Workspace {
  const { agent, presentation } = result;
  const selection = resultSelection(result);
  const choices = result.choices?.map((choice) =>
    typeof choice.account_id === 'string'
      ? {
          ...choice,
          label: choice.account_id ? 'Linked account' : 'All Customer Accounts',
          prompt: savedQuestion({ prompt: choice.prompt }).prompt,
        }
      : choice,
  );
  const evidence = collectEvidence(result);
  const method: Turn['method'] =
    result.credit_assessment?.source_mode === 'HYPOTHETICAL'
      ? 'scenario'
      : result.credit_assessment
        ? 'assessment'
        : question.ids?.length
          ? 'selection'
          : 'matched';
  // Keep only operational checks. Prompts, identifiers and retrieved rows
  // have no place in the saved review log.
  const trace = result.trace?.filter((step) =>
    [
      'context_review',
      'scope_review',
      'evidence_review',
      'preview_review',
      'repayment_risk',
      'credit_assessment',
      'compare',
      'handoff',
      'qwen_route',
      'report_phrase',
      'intent_model',
      'report_scope',
      'local_rank',
      'ui_action_parser',
      'pgvector_retrieve',
      'validate',
      'answer',
      'reporting',
      'custom_view',
      'identifier_detect',
      'mcp_router',
      'mcp_tools',
      'introspect_route_llm',
      'introspect_fact_llm',
      'introspection_verdict',
      'gateway',
      'retrieval',
      'squad_plan',
      'agent_primary',
      'agent_backing',
      'squad_merge',
      'decompose',
      'sub_query',
      'prompt_builder',
      'schema_check',
      'oracle_search',
      'query_planner',
      'sql_safety',
      'safe_sql',
      'numeric_grounding',
      'context_integrity',
      'verification_gate',
      'composer',
    ].includes(step.node),
  );
  const { refresh } = question;
  // Clearing is a local layout operation. A reply with omitted scope fields
  // must not discard the selected account, conversation, or reporting date.
  if (!refresh && presentation !== 'clarify' && presentation !== 'confirm' &&
      Array.isArray(result.ui_actions) && result.ui_actions.some((action) => action?.type === 'clear_board')) {
    const count = state.entries.length + Number(!!state.credit);
    const turn: Turn = {
      question: savedQuestion(question, state.context),
      appliedActions: true,
      text: count
        ? count === 1
          ? 'Removed the widget. Your conversation and reporting scope are unchanged.'
          : `Removed all ${count} widgets. Your conversation and reporting scope are unchanged.`
        : 'The canvas is already empty. Ask for a report to add a widget.',
      agent,
      trace,
      audit: result.audit_ref,
      at,
    };
    return { ...state, entries: [], credit: null, previous_metric_ids: [], turns: [...state.turns, turn] };
  }
  const context = { ...emptyWorkspace().context, ...result.context };
  if (context.account_id && context.account_id === state.context.account_id && !context.masked_account) {
    context.masked_account = state.context.masked_account;
  }
  question = savedQuestion(question, context);
  const old = state.context;
  const scopeChanged =
    old.cif !== context.cif ||
    old.rm_id !== context.rm_id ||
    old.account_id !== context.account_id ||
    old.branch_code !== context.branch_code ||
    old.currency !== context.currency;
  const base = scopeChanged ? emptyWorkspace(state.as_of_date) : state;
  const switched = (!!old.cif && old.cif !== context.cif) || (!!old.rm_id && old.rm_id !== context.rm_id);
  const entriesById = Object.entries(result.datasets ?? {});
  // PostgreSQL and JSON object order are not a substitute for the user's selection order.
  const ids = question.ids;
  if (ids?.length) entriesById.sort(([a], [b]) => ids.indexOf(a) - ids.indexOf(b));
  const datasets = new Map(entriesById);
  for (const item of result.custom_widgets ?? [])
    if (item.id && !datasets.has(item.id)) datasets.set(item.id, item);
  // A follow-up such as "sort it" is not enough to reconstruct a filtered
  // report. Retain the complete query without persisting raw account numbers.
  for (const [key, data] of datasets) {
    if (data.view_prompt)
      datasets.set(key, {
        ...data,
        view_prompt: savedQuestion({ prompt: data.view_prompt }, context).prompt,
      });
  }
  function replayQuestion(data: Dataset, fallback: Question): Question {
    if (data.view_prompt && data.metric_id) return { prompt: data.view_prompt, ids: [data.metric_id] };
    if (fallback.ids?.length && fallback.prompt === 'Show dashboard' && data.id)
      return { ...fallback, ids: [data.id], label: data.title };
    return data.replace_previous && data.metric_id ? { ...fallback, ids: [data.metric_id] } : fallback;
  }
  const visual = presentation === 'canvas' || [...datasets.values()].some((data) => data.replace_previous);
  if (refresh && visual) {
    // A saved prompt may describe several reports. Refresh only its own tile,
    // without replaying layout commands or changing the date for new requests.
    const entry = state.entries.find((item) => item.tile === refresh.tile);
    if (!entry) return state;
    const data = datasets.get(entry.id) || [...datasets.values()].find((item) => item.id === entry.id);
    if (scopeChanged || !data || (data.as_of_date || result.as_of_date) !== refresh.date) {
      throw new Error(
        'The refresh returned a different report, context or date. The original report is unchanged.',
      );
    }
    const next = {
      ...entry,
      ...data,
      title: entry.title,
      view: entry.view,
      question: replayQuestion(data, entry.question),
    };
    return {
      ...state,
      entries: state.entries.map((item) => (item === entry ? next : item)),
      turns: [
        ...state.turns,
        {
          question,
          agent,
          choices,
          ...selection,
          trace,
          evidence,
          method,
          audit: result.audit_ref,
          text: result.summary.replace(accountReference, 'account ••••'),
          at,
        },
      ],
    };
  }
  let { entries, background, credit } = base;
  const added: string[] = [];
  if (visual) {
    entries = [...entries];
    if (result.credit_assessment) credit = result.credit_assessment;
    let order = Math.max(0, ...entries.map((entry) => entry.order));
    for (const [key, data] of datasets) {
      const id = data.id || key;
      const tile = id + '/' + (data.as_of_date || result.as_of_date);
      let index = entries.findIndex((item) => item.tile === tile);
      if (index < 0 && data.replace_previous && data.metric_id) {
        for (let i = entries.length - 1; i >= 0; i--) {
          const item = entries[i];
          if (
            (item.metric_id || item.id) === data.metric_id &&
            item.as_of_date === (data.as_of_date || result.as_of_date)
          ) {
            index = i;
            break;
          }
        }
      }
      const previous = entries[index];
      const entry: Entry = {
        ...previous,
        ...data,
        id,
        tile,
        question: replayQuestion({ ...data, id }, question),
        ...reportView({ ...data, id }, question.prompt, overview, previous),
        cardView: !!(previous?.cardView && data.replace_previous && !requestedView(question.prompt)),
        view_prompt: data.view_prompt,
        as_of_date: data.as_of_date || result.as_of_date,
        order: previous?.order ?? ++order,
        collapsed: false,
      };
      if (index < 0) entries.push(entry);
      else entries[index] = entry;
      added.push(tile);
    }
  }
  // An unresolved question cannot also be a successful layout edit.
  const actions = presentation === 'clarify' || presentation === 'confirm' || !Array.isArray(result.ui_actions)
    ? [] : result.ui_actions.filter((action) => action && typeof action.type === 'string');
  const styledIds = new Set<string>();
  let recentTargets: string[] | undefined;
  const displayFeedback: string[] = [];
  const displayOnly = !datasets.size && !result.credit_assessment && actions.every((action) =>
    ['set_chart_type', 'set_all_colors', 'set_widget_color', 'reset_colors', 'set_palette', 'set_gradient'].includes(action.type),
  );
  for (const action of actions) {
    if (action.type === 'set_background' || action.type === 'set_dashboard_background') {
      const color = String(action.color || action.value || '');
      background = /^#[\da-f]{6}$/i.test(color) ? color : undefined;
      continue;
    }
    const solid = action.type === 'set_all_colors' || action.type === 'set_widget_color';
    const colorEdit = solid || ['reset_colors', 'set_palette', 'set_gradient'].includes(action.type);
    const viewEdit = action.type === 'set_chart_type';
    const plural = action.target_kind === 'previous';
    const prior = plural || ((solid || viewEdit) && action.scope === 'latest' && !added.length)
      ? recentTargets ?? earlierTargets(base, plural) : undefined;
    // Resolve all references before applying any changes. An absent, malformed
    // or partly removed group must never select unrelated reports instead.
    const invalid = (viewEdit && !validChartAction(action, entries)) ||
      ((plural || prior !== undefined) && !exactTiles(entries, prior));
    const match = (entry: Entry) => {
      if (invalid) return false;
      if (action.target_kind === 'charts' || action.source_type) {
        const view = viewDescriptor(entry);
        if (action.target_kind === 'charts' && view.display_kind !== 'chart') return false;
        if (action.source_type && view.display_type !== action.source_type) return false;
      }
      if (action.scope === 'widgets') {
        if (viewEdit) return action.target_ids!.includes(entry.tile);
        return tileList(action.target_ids) &&
          action.target_ids.some((id) => [entry.tile, entry.id, entry.metric_id].includes(id));
      }
      if (plural) return !!prior?.includes(entry.tile);
      if (action.scope === 'all' || action.type === 'set_all_colors' || action.type === 'reset_colors')
        return true;
      if (added.length) return added.includes(entry.tile);
      if (prior) return prior.length === 1 && prior[0] === entry.tile;
      return entry.tile === entries.at(-1)?.tile;
    };
    const matchesForView = entries.filter(match);
    const targets = new Set(matchesForView);
    if (viewEdit) {
      for (const entry of matchesForView) {
        if (!supportsView(entry, action.chart_type)) targets.delete(entry);
        else styledIds.add(entry.tile);
      }
      if (displayOnly)
        displayFeedback.push(viewFeedback(action, matchesForView, Array.from(targets), entries.length));
    }
    if (colorEdit) {
      const matches = Array.from(targets);
      for (const entry of matches) styledIds.add(entry.tile);
      const unchanged = solid && matches.every(
        (entry) => entry.colorOverride === action.color && !entry.gradient && !entry.seriesColors,
      );
      if (displayOnly)
        displayFeedback.push(colorFeedback(action, matches, entries.length, unchanged));
    }
    if (viewEdit || colorEdit) recentTargets = Array.from(targets, (entry) => entry.tile);
    entries =
      action.type === 'remove_widget'
        ? entries.filter((entry) => !targets.has(entry))
        : entries.map((entry, idx) => {
            if (!targets.has(entry)) return entry;
            const updated = styled(entry, action, idx);
            // A follow-up like “make that chart blue” should reveal the
            // chart even when the original numeric result opened as a table.
            if (
              updated === entry ||
              action.target_kind === 'charts' ||
              action.target_kind === 'previous' ||
              action.scope === 'all' ||
              !['set_widget_color', 'set_gradient', 'set_series_color', 'set_chart_option'].includes(
                action.type,
              )
            )
              return updated;
            const view = requestedView(
              action.type === 'set_chart_option'
                ? question.prompt.replace(/\bgrid(?: lines?)?\b/gi, '')
                : question.prompt,
            );
            if (!view) return updated;
            const selected = entry.chartTypeOverride ?? entry.view;
            const last = selected && selected !== 'table' ? selected : undefined;
            return {
              ...updated,
              cardView: false,
              chartTypeOverride: view === 'chart' ? (last ?? 'bar') : view,
            };
          });
  }
  const turn: Turn = {
    question,
    ...(presentation === 'clarify' ? { clarification: true } : {}),
    ...(result.requery ? { requery: result.requery } : {}),
    ...(styledIds.size || (actions.length && !displayOnly) ? { appliedActions: true } : {}),
    ...(styledIds.size ? { styledTiles: [...styledIds] } : {}),
    ...(added.length ? { shownTiles: added } : {}),
    agent,
    trace,
    evidence,
    method,
    audit: result.audit_ref,
    choices,
    ...selection,
    text: (displayFeedback.join(' ') || result.summary).replace(accountReference, 'account ••••'),
    at,
    datasets: visual ? undefined : [...datasets.values()],
    credit: visual ? undefined : result.credit_assessment,
    emailDraft: visual ? undefined : result.email_draft || undefined,
  };
  return {
    context,
    entries,
    background,
    credit,
    as_of_date: refresh ? state.as_of_date : result.as_of_date || base.as_of_date,
    previous_metric_ids:
      result.widget_ids?.length &&
      (!result.requery ||
        [...datasets.values()].some((data) => data.source !== 'unsupported' && data.source !== 'unavailable'))
        ? result.widget_ids
        : base.previous_metric_ids,
    turns: [...(switched ? [] : state.turns), turn],
  };
}

export function moveEntry(entries: Entry[], from: number, to: number): Entry[] {
  if (!entries[from] || !entries[to] || from === to) return entries;
  const next = entries.slice();
  next.splice(to, 0, ...next.splice(from, 1));
  return next;
}
