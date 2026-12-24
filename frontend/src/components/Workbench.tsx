import { applyRowFilters } from '../services/filters';
import { markNewReply } from './ReplyText';
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import {
  Bot,
  ChevronDown,
  FlaskConical,
  LayoutGrid,
  LoaderCircle,
  MessageSquare,
  MessagesSquare,
  PanelLeft,
  PanelLeftClose,
  PencilLine,
  Search,
  SquarePen,
  Trash2,
  X,
} from 'lucide-react';
import wordmark from '../assets/rumango-wordmark.png';
import type { Session } from '../App';
import type { DashboardId } from '../types/dashboard';
import {
  canRevealProfile,
  isStaffResult,
  fetchJson,
  streamAssistantQuery,
  type StreamStage,
  type Choice,
  type Dataset,
  type Metric,
  type QueryResult,
} from '../services/bankingWorkbenchApi';
import { draft, History, reason, type Summary } from '../services/history';
import {
  applyResult,
  choiceQuestion,
  pendingAccountTurn,
  resultSelection,
  selectionFor,
  permittedDashboards,
  dashboards,
  emptyWorkspace,
  expectsVisual,
  handoff,
  reportDestination,
  queryHistory,
  resumeQuestion,
  savedQuestion,
  type Question,
  type Turn,
  type Workspace,
} from '../services/workspace';
import { Canvas } from './Canvas';
import { LoadingStatus } from './LoadingStatus';
import { BoardHeader, DashboardNav } from './DashboardHome';
import { initialDarkMode, useAppearance } from './BackgroundModes';
import { overviewIds } from '../services/scorecards';
import { Conversation } from './Conversation';
import { Dialog } from './Dialog';
import { StaffMenu, StaffSettings, type Settings } from './StaffMenu';
import { AccountPicker } from './ScopeDetails';
import { AgentDetails } from './Specialists';
import { viewDescriptor } from '../services/reportDisplay';
import { checkAccess } from '../services/serviceCheck';
import { CustomerProfilePanel } from './CustomerProfilePanel';

type Props = { session: Session; onLogout: () => Promise<void>; fixtureHistory?: History };
type Modal = 'accounts' | 'agents' | 'settings' | 'profile' | 'date' | null;
type View = 'center' | 'side' | 'pill';

export function Workbench(props: Props) {
  const [dark, setDark] = useState(initialDarkMode);
  const appearance = useAppearance(dark);
  const [contrast, setContrast] = useState(false);
  const [large, setLarge] = useState(false);
  const [reduced, setReduced] = useState(false);
  const history = useMemo(
    () => (__C360_TEST_FIXTURE__ && props.fixtureHistory) || new History(),
    [props.session.user?.id, props.fixtureHistory],
  );
  useLayoutEffect(() => history.attach(), [history]);
  useEffect(() => {
    const html = document.documentElement;
    html.dataset.theme = dark ? 'dark' : 'light';
    html.dataset.contrast = contrast ? 'high' : 'normal';
    html.dataset.textSize = large ? 'large' : 'normal';
    html.dataset.motion = reduced ? 'reduced' : 'full';
    return () => {
      for (const name of ['theme', 'contrast', 'textSize', 'motion']) delete html.dataset[name];
    };
  }, [dark, contrast, large, reduced]);
  const available = useMemo(
    () => permittedDashboards(props.session.user?.dashboard_ids),
    [props.session.user?.dashboard_ids],
  );
  const [accessError, setAccessError] = useState('');
  if (!available.length)
    return (
      <main className="boot">
        <img src={wordmark} alt="Rumango" />
        <p role="alert">
          {accessError || 'No dashboards are assigned to your account. Contact your administrator.'}
        </p>
        <button onClick={() => void props.onLogout().catch((error) => setAccessError(reason(error)))}>
          Sign out
        </button>
      </main>
    );
  return (
    <Scope
      available={available}
      key={props.session.user?.id}
      {...props}
      history={history}
      settings={{ appearance, dark, setDark, contrast, setContrast, large, setLarge, reduced, setReduced }}
    />
  );
}

type ScopeProps = Props & {
  available: DashboardId[];
  history: History;
  settings: Settings;
};

function Scope({ available, session, onLogout, history, settings }: ScopeProps) {
  const [dashboard, setDashboard] = useState<DashboardId>(available[0]);
  const [state, setState] = useState(() =>
    emptyWorkspace(__C360_TEST_FIXTURE__ ? undefined : (session.reporting_date ?? new Date().toISOString().slice(0, 10))),
  );
  const latest = useRef(state);
  const documentRef = useRef(draft());
  const boards = useRef(
    new Map<DashboardId, { workspace: Workspace; doc: ReturnType<typeof draft>; text: string; view: View }>(),
  );
  const fixtureIdentity = useRef(__C360_TEST_FIXTURE__ ? { cif: 'DEMO-CIF-001', rm_id: 'DEMO-RM-01' } : { cif: '', rm_id: '' });
  const [quiet, setQuiet] = useState(false);
  const request = useRef<AbortController | null>(null);
  const [pending, setPending] = useState<Question | null>(null);
  const [liveStages, setLiveStages] = useState<StreamStage[]>([]);
  const [liveText, setLiveText] = useState('');
  const [confirm, setConfirm] = useState<{ question: Question; text: string; editing?: Turn } | null>(null);
  const [draftText, setDraft] = useState('');
  const [view, setView] = useState<View>(__C360_TEST_FIXTURE__ ? 'pill' : 'center');
  const [compact, setCompact] = useState(() => window.matchMedia('(max-width: 860px)').matches);
  const [nav, setNav] = useState(!compact);
  const [records, setRecords] = useState<Summary[]>([]);
  const datedRecords = useMemo(() => {
    if (!records.length) return [];
    const formatter = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' });
    return records.map((record) => {
      const date = new Date(record.updated_at);
      return { record, day: Number.isFinite(date.getTime()) ? formatter.format(date) : '' };
    });
  }, [records]);
  const [query, setQuery] = useState('');
  const [revision, setRevision] = useState(0);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState('');
  const [opening, setOpening] = useState(false);
  const [edit, setEdit] = useState<{ record: Summary; remove: boolean } | null>(null);
  const [modal, setModal] = useState<Modal>(null);
  const [catalog, setCatalog] = useState<Partial<Record<DashboardId, Metric[]>>>({});
  const [catalogLoading, setCatalogLoading] = useState(true);
  const metrics = catalog[dashboard] ?? [];
  const requestedOverview = useRef<DashboardId | null>(null);
  const [working, setWorking] = useState(false);
  const { context, as_of_date: date } = state;
  const accountTurn = pendingAccountTurn(state);
  const { dark, setDark, setContrast, setReduced } = settings;
  const hasResults = !!(state.entries.length || state.credit);
  const visualRequest = pending && !pending.refresh && expectsVisual(pending);
  // Local overview data is resolved in the same event loop. Keep the inline
  // status but avoid mounting and immediately destroying four loading tiles.
  const localOverview =
    __C360_TEST_FIXTURE__ && quiet && !hasResults && pending?.prompt === 'Show dashboard';
  const mode = view === 'center' && visualRequest ? 'side' : view;
  const mobileChat = compact && mode === 'side';
  const hasCanvas = mode !== 'center';
  const selected = documentRef.current.summary;
  const agent = state.turns.at(-1)?.agent;
  const scope =
    [
      context.cif && 'CIF ' + context.cif,
      context.account_id ? context.masked_account || 'Selected account' : context.cif && 'All accounts',
      context.rm_id && 'RM ' + context.rm_id,
      context.branch_code && 'Branch ' + context.branch_code,
      context.currency,
    ]
      .filter(Boolean)
      .join(' · ') || (dashboard === 'customer-360' ? 'No customer selected' : 'Bank-wide');

  useEffect(() => {
    if (__C360_TEST_FIXTURE__) openDashboard(available[0], true);
    const media = window.matchMedia('(max-width: 860px)');
    function changed() {
      setCompact(media.matches);
      setNav(!media.matches);
    }
    media.addEventListener('change', changed);
    const onPinWidget = (ev: Event) => {
      const detail = (ev as CustomEvent<{ dataset?: Dataset; title?: string; target?: 'same' | 'new'; summary?: string }>).detail;
      const ds = detail?.dataset;
      if (!ds) return;
      const wid = ds.id || 'calc-' + Date.now();
      const targetMode = detail?.target === 'new' ? 'new' : 'same';
      const cur = latest.current;
      const baseWs = targetMode === 'new' ? { ...emptyWorkspace(date), context: { ...cur.context } } : cur;
      const entry = {
        ...ds,
        id: wid,
        metric_id: ds.metric_id || wid,
        tile: wid + '-' + Date.now(),
        question: { prompt: ds.view_prompt || detail?.title || ds.title, label: ds.title },
        order: baseWs.entries.length,
      };
      if (targetMode === 'new') documentRef.current = draft();
      display({
        ...baseWs,
        entries: [...baseWs.entries.filter((e) => e.id !== wid), entry],
        turns:
          ds.tool === 'financial-calculator' || detail?.summary
            ? [
                ...baseWs.turns,
                {
                  question: { prompt: 'Calculate ' + (detail?.title || ds.title), label: detail?.title || ds.title },
                  text: (detail?.summary || ds.description || ds.title) + (ds.scope_note ? '\n' + ds.scope_note : ''),
                  datasets: [ds],
                  at: new Date().toISOString(),
                  method: 'scenario' as const,
                },
              ]
            : baseWs.turns,
        previous_metric_ids: [wid],
      });
      setView('side');
    };
    window.addEventListener('c360:pin-widget', onPinWidget);
    return () => {
      media.removeEventListener('change', changed);
      window.removeEventListener('c360:pin-widget', onPinWidget);
      request.current?.abort();
    };
  }, []);
  useEffect(() => {
    // Synthetic catalogs are immutable for this session. Bank grants and
    // report metadata are checked again whenever staff change dashboards.
    if (__C360_TEST_FIXTURE__ && catalog[dashboard]) {
      setCatalogLoading(false);
      return;
    }
    setCatalogLoading(true);
    const ctrl = new AbortController();
    fetchJson<{ metrics: Metric[] }>('/dashboards/' + dashboard + '/metrics', {
      signal: ctrl.signal,
    })
      .then((data) => {
        if (ctrl.signal.aborted) return;
        setCatalog((previous) => ({ ...(__C360_TEST_FIXTURE__ ? previous : {}), [dashboard]: data.metrics }));
        // A dashboard click requests its overview. Wait for current grants,
        // and never overwrite an incoming saved chat or a newer question.
        if (requestedOverview.current === dashboard) {
          requestedOverview.current = null;
          const allowed = new Set(data.metrics.filter((m) => m.scope === 'bank').map((m) => m.id));
          const ids = overviewIds[dashboard].filter((id) => allowed.has(id));
          if (ids.length && !latest.current.turns.length && !request.current)
            void ask({ prompt: 'Show dashboard', ids, label: dashboards[dashboard] + ' overview' }, false, dashboard, 'overview');
        }
      })
      .catch((error) => {
        if (!ctrl.signal.aborted) setMessage(reason(error));
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setCatalogLoading(false);
      });
    return () => ctrl.abort();
  }, [dashboard]);
  useEffect(() => {
    const ctrl = new AbortController();
    const timer = setTimeout(
      () => {
        history
          .list(ctrl.signal, query)
          .then((items) => {
            if (!ctrl.signal.aborted)
              setRecords(items.filter((item) => available.includes(item.dashboard_id)));
          })
          .catch((error) => {
            if (!ctrl.signal.aborted) setMessage(reason(error));
          });
      },
      query ? 200 : 0,
    );
    return () => {
      ctrl.abort();
      clearTimeout(timer);
    };
  }, [available, history, query, revision]);

  function stop() {
    requestedOverview.current = null;
    request.current?.abort();
    request.current = null;
    setOpening(false);
    setPending(null);
    setLiveStages([]);
    setLiveText('');
    setQuiet(false);
  }
  function display(next: Workspace) {
    latest.current = next;
    setState(next);
  }
  function navigate(target: DashboardId, next: Workspace, item?: Summary, keepBoards = false) {
    stop();
    if (!keepBoards) boards.current.clear();
    setMessage('');
    setConfirm(null);
    setModal(null);
    setDraft('');
    setSaving(false);
    setDashboard(target);
    documentRef.current = draft(item);
    display(next);
    setView(next.entries.length || next.credit ? 'side' : 'center');
    if (compact) setNav(false);
  }
  function openDashboard(target: DashboardId, initialize = false) {
    if (!available.includes(target)) return;
    if (target === dashboard && !initialize) {
      if (opening) stop();
      setView('center');
      if (compact) setNav(false);
      return;
    }
    if (__C360_TEST_FIXTURE__ && target !== dashboard && !(quiet && pending && !hasResults))
      boards.current.set(dashboard, {
        workspace: latest.current,
        doc: documentRef.current,
        text: draftText,
        view,
      });
    const existing = boards.current.get(target);
    boards.current.delete(target);
    if (existing && target !== dashboard) {
      navigate(target, existing.workspace, undefined, true);
      documentRef.current = existing.doc;
      setDraft(existing.text);
      setView(existing.workspace.entries.length || existing.workspace.credit ? 'pill' : existing.view);
      return;
    }
    const initial = emptyWorkspace(date);
    if (target === dashboard) initial.context = { ...context };
    if (__C360_TEST_FIXTURE__ && target === 'customer-360' && !initial.context.cif)
      initial.context.cif = fixtureIdentity.current.cif;
    if (__C360_TEST_FIXTURE__ && target === 'rm' && !initial.context.rm_id) initial.context.rm_id = fixtureIdentity.current.rm_id;
    navigate(target, initial, undefined, true);
    // Open chat-first on every tab click — never show an empty canvas with a minimized pill.
    setView('center');
    if (__C360_TEST_FIXTURE__)
      void ask(
        { prompt: 'Show dashboard', ids: overviewIds[target], label: dashboards[target] + ' overview' },
        false,
        target,
        'overview',
      );
  }
  function update(next: Workspace, target = dashboard) {
    display(next);
    if (!next.turns.length) return;
    const doc = documentRef.current;
    setSaving(true);
    void history
      .save(doc, target, next)
      .then(() => {
        setRevision((v) => v + 1);
      })
      .catch((error) => setMessage('Conversation not saved. ' + reason(error)))
      .finally(() => {
        if (doc === documentRef.current) setSaving(false);
      });
  }
  async function open(id: string) {
    stop();
    const ctrl = new AbortController();
    request.current = ctrl;
    setOpening(true);
    if (compact) setNav(false);
    try {
      await documentRef.current.running;
      const record = await history.open(id, ctrl.signal);
      if (ctrl.signal.aborted) return;
      if (!available.includes(record.dashboard_id)) throw new Error('Access to this dashboard has changed.');
      if (__C360_TEST_FIXTURE__) {
        const { cif, rm_id } = record.workspace.context;
        if (cif) fixtureIdentity.current.cif = cif;
        if (rm_id) fixtureIdentity.current.rm_id = rm_id;
      }
      navigate(record.dashboard_id, record.workspace, record);
    } catch (error) {
      if (!ctrl.signal.aborted) setMessage(reason(error));
    } finally {
      if (request.current === ctrl) stop();
    }
  }
  async function editRecord(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!edit || working) return;
    const { record, remove } = edit;
    const title = String(new FormData(event.currentTarget).get('title') ?? '').trim();
    if (!remove && !title) return;
    setWorking(true);
    boards.current.clear();
    try {
      if (remove) {
        await history.remove(record);
        if (selected?.id === record.id) navigate(dashboard, emptyWorkspace(date));
      } else {
        const changed = await history.rename(record, title);
        if (selected?.id === record.id) documentRef.current.summary = changed;
      }
      setRevision((v) => v + 1);
    } catch (error) {
      setMessage(reason(error));
    } finally {
      setEdit(null);
      setWorking(false);
    }
  }
  async function ask(
    question: Question,
    confirmSwitch = false,
    destination?: DashboardId,
    source: 'chat' | 'overview' | 'picker' = 'chat',
    editing?: Turn,
  ) {
    if (request.current || !question.prompt.trim()) return;
    requestedOverview.current = null;
    if (editing && latest.current.turns.at(-1) !== editing) return;
    const target = destination ?? dashboard;
    if (!available.includes(target)) {
      setMessage('Access to this dashboard requires an additional staff grant.');
      return;
    }
    if (target !== dashboard && source !== 'overview')
      navigate(target, handoff(state, target, question.prompt));
    const active = latest.current;
    if (!editing && source === 'chat' && !question.refresh && !confirmSwitch) {
      if (question.prompt === draftText.trim()) setDraft('');
      question = resumeQuestion(question, active.turns.at(-1));
    }
    const ctrl = new AbortController();
    request.current = ctrl;
    setQuiet(source !== 'chat' || !!question.refresh);
    setPending(savedQuestion(question));
    setLiveStages([]);
    setLiveText('');
    setMessage('');
    setConfirm(null);
    if (compact) setNav(false);
    try {
      const { cif, account_id, rm_id, branch_code, currency } = active.context;
      const reqBody = {
        prompt: question.prompt,
        metric_ids: question.ids ?? [],
        dashboard_id: target,
        cif,
        account_id: question.account_id ?? account_id,
        rm_id,
        branch_code,
        currency,
        ...(__C360_TEST_FIXTURE__ ? { demo: true } : {}),
        confirm_switch: confirmSwitch,
        as_of_date: question.refresh?.date ?? active.as_of_date,
        thread_id: documentRef.current.key,
        previous_metric_ids: active.previous_metric_ids,
        active_widgets: active.entries.slice(-60).map((entry) => ({
          id: entry.id,
          title: entry.title,
          metric_id: entry.metric_id ?? entry.id,
          tile_id: entry.tile,
          ...viewDescriptor(entry),
          as_of_date: entry.as_of_date,
          view_prompt: entry.view_prompt ?? '',
        })),
        report_widgets: /\b(?:e-?mail|mail|pdf|export|report)\b/i.test(question.prompt) ? active.entries.slice(-16).map(entry => ({
          id: entry.id,
          title: entry.title,
          source: entry.source,
          tool: entry.tool || '',
          chart_type: String(entry.chartTypeOverride || entry.view || 'auto'),
          as_of_date: entry.as_of_date,
          description: (entry.description || entry.scope_note || '').slice(0, 4000),
          rows: applyRowFilters(entry.rows, entry.rowFilters ?? [], entry.rowSearch ?? '').slice(0, 100),
        })) : [],
        conversation_history: queryHistory(active.turns, editing),
      };
      const result = __C360_TEST_FIXTURE__
        ? await fetchJson<QueryResult>('/assistant/demo', {
            method: 'POST',
            signal: ctrl.signal,
            body: JSON.stringify(reqBody),
          })
        : await streamAssistantQuery<QueryResult>(
            reqBody,
            ctrl.signal,
            (stage) => setLiveStages((prev) => [...prev.slice(-39), stage]),
            (token) => setLiveText((prev) => prev + token),
          );
      if (ctrl.signal.aborted) return;
      if (__C360_TEST_FIXTURE__ ? result.demo !== true : !isStaffResult(result))
        throw new Error('Report source mismatch. The workspace has not been changed.');
      if (
        question.refresh &&
        result.presentation === 'clarify' &&
        resultSelection(result).account_selection
      ) {
        question = { ...question, refresh: undefined };
      }
      if (question.refresh && result.presentation !== 'canvas') {
        setMessage('The report could not be refreshed. Verify the selected scope and date.');
        return;
      }
      if (result.presentation === 'confirm') {
        setConfirm({ question, text: result.summary, editing });
        return;
      }
      const now = new Date().toISOString();
      const destinationReport =
        source === 'chat' && target !== 'all-scope'
          ? reportDestination(target, result, question, available)
          : null;
      const next = applyResult(
        destinationReport ? emptyWorkspace(active.as_of_date) : latest.current,
        destinationReport ? { ...result, context: destinationReport.context } : result,
        question,
        now,
        source === 'overview',
      );
      if (source === 'chat' && !question.refresh) markNewReply(next.turns.at(-1));
      if (destinationReport) {
        // Preserve the source conversation and keep the target's report
        // and date together. Do not run the destination overview on top.
        if (__C360_TEST_FIXTURE__)
          boards.current.set(target, { workspace: latest.current, doc: documentRef.current, text: '', view });
        boards.current.delete(destinationReport.owner);
        documentRef.current = draft();
        setDashboard(destinationReport.owner);
        setModal((open) => (open === 'profile' ? null : open));
      }
      if (__C360_TEST_FIXTURE__) {
        for (const key of ['cif', 'rm_id'] as const) {
          const verified = next.context[key];
          if (!verified || verified === fixtureIdentity.current[key]) continue;
          fixtureIdentity.current[key] = verified;
          for (const [id, board] of boards.current) {
            const cached = board.workspace.context[key];
            if (
              (cached && cached !== verified) ||
              (key === 'cif' && id === 'customer-360') ||
              (key === 'rm_id' && id === 'rm')
            )
              boards.current.delete(id);
          }
        }
      }
      // Keep the old customer or manager conversation separate on a switch.
      if (
        !destinationReport &&
        ((active.context.cif && next.context.cif !== active.context.cif) ||
          (active.context.rm_id && next.context.rm_id !== active.context.rm_id))
      ) {
        documentRef.current = draft();
        setModal((open) => (open === 'profile' ? null : open));
        setDraft('');
      }
      // A question and an action occasionally arrive together. A clarification
      // must keep the canvas, theme and dashboard unchanged until resolved.
      const actions =
        result.presentation === 'clarify' || !Array.isArray(result.ui_actions)
          ? []
          : result.ui_actions.filter((action) => action && typeof action.type === 'string');
      const lastTurn = next.turns.at(-1);
      if (lastTurn?.styledTiles?.length) {
        setView((prev) => compact ? 'pill' : prev === 'center' ? 'side' : prev);
      } else if (actions.some((action) => action.type === 'set_all_colors' || action.type === 'set_widget_color')) {
        setView(next.entries.length ? 'side' : 'center');
      } else if (!question.refresh && actions.some((action) => action.type === 'clear_board'))
        setView('center');
      else if (result.presentation === 'canvas')
        setView((prev) => (prev === 'pill' && !(source === 'chat' && result.requery) ? 'pill' : 'side'));
      if (result.presentation !== 'canvas' && source !== 'overview' && !actions.length) {
        if (source === 'picker') setView('side');
        else setView((prev) => (prev === 'pill' ? (next.entries.length ? 'side' : 'center') : prev));
      }
      if (source === 'overview') display(next);
      else update(next, destinationReport?.owner ?? target);
      for (const action of actions) {
        if (action.type === 'set_theme') setDark(action.value === 'dark');
        if (action.type === 'set_accessibility') {
          if (action.key === 'highContrast') setContrast(!!action.value);
          if (action.key === 'reducedMotion') setReduced(!!action.value);
        }
        if (action.type === 'set_pii_mask' && action.value === true)
          setModal((open) => (open === 'profile' ? null : open));
        if (
          action.type === 'switch_dashboard' &&
          available.includes(action.dashboard_id as DashboardId) &&
          action.dashboard_id !== target
        ) {
          openDashboard(action.dashboard_id as DashboardId);
        }
      }
    } catch (error) {
      if (ctrl.signal.aborted) return;
      const text =
        error instanceof DOMException && error.name === 'TimeoutError'
          ? 'The request timed out. Try a shorter period or one report.'
          : reason(error);
      const current = latest.current;
      const selection = selectionFor({}, text);
      if (question.refresh && !selection.account_selection) {
        setMessage(text);
        return;
      }
      if (source !== 'chat' && !selection.account_selection) setMessage(text);
      else setView((prev) => (prev === 'pill' ? 'center' : prev));
      const safe = savedQuestion(question);
      display({
        ...current,
        turns: [
          ...current.turns,
          {
            question: safe,
            ...selection,
            clarification: !!selection.account_selection,
            error: true,
            text,
            needsIdentifier: safe !== question && !selection.account_selection,
            at: new Date().toISOString(),
          },
        ],
      });
    } finally {
      if (request.current === ctrl) stop();
    }
  }
  function choose(choice: Choice) {
    const target = choice.dashboard_id ?? dashboard;
    if (!available.includes(target)) {
      setMessage('Access to this dashboard requires an additional staff grant.');
      return;
    }
    if (!choice.prompt) {
      openDashboard(target);
      return;
    }
    void ask(
      choiceQuestion(choice, choice.account_id !== undefined ? accountTurn : state.turns.at(-1)),
      false,
      target,
    );
  }

  return (
    <div
      className="app"
      onKeyDown={(event) => {
        if (event.key !== 'Escape' || event.nativeEvent.isComposing || modal || edit || confirm) return;
        if ((event.target as Element).closest('dialog')) return;
        if (compact && nav) setNav(false);
        else if (mode === 'side') setView('pill');
      }}
    >
      <header className="topbar">
        <button
          className="icon history-toggle"
          aria-label={nav ? 'Hide history' : 'Show history'}
          aria-expanded={nav}
          onClick={() => setNav(!nav)}
        >
          {nav ? <PanelLeftClose /> : <PanelLeft />}
        </button>
        <div className="workspace-nav" data-loading={catalogLoading || !!(visualRequest && !hasResults)}>
          <img className="wordmark" src={wordmark} alt="Rumango" />
          <DashboardNav active={dashboard} select={openDashboard} available={available} />
        </div>
        <div className="view-switch topbar-view-switch" role="group" aria-label="Workspace view">
          <button
            type="button"
            onClick={() => setView('center')}
            aria-label="Conversation view"
            aria-pressed={!hasCanvas}
          >
            <MessagesSquare />
            <span>Chat</span>
          </button>
          <button
            type="button"
            onClick={() => setView(view === 'pill' ? 'pill' : 'side')}
            aria-label="Canvas view"
            aria-pressed={hasCanvas}
          >
            <LayoutGrid />
            <span>Canvas</span>
            {hasResults && <b>{state.entries.length + Number(!!state.credit)}</b>}
          </button>
        </div>
        <div className="workspace-user">
          {__C360_TEST_FIXTURE__ && (
            <span className="demo-only">
              <FlaskConical size={16} />
              Synthetic data
            </span>
          )}
          <button
            className="icon"
            aria-label="Dashboard specialists"
            title="Dashboard specialists"
            onClick={() => setModal('agents')}
          >
            <Bot />
          </button>
          <StaffMenu
            session={session}
            showSettings={() => setModal('settings')}
            logout={() => {
              stop();
              void onLogout().catch((error) => setMessage(reason(error)));
            }}
          />
        </div>
      </header>
      <div className="main-row">
        {nav && (
          <>
            {compact && <button className="scrim" aria-label="Close history" onClick={() => setNav(false)} />}
            <aside className="history" aria-label="Past conversations">
              <button
                type="button"
                className="new-chat sidebar-new-chat"
                aria-label="New conversation"
                title="New conversation"
                onClick={() => {
                  setQuery('');
                  navigate(dashboard, emptyWorkspace(date));
                }}
              >
                <SquarePen size={15} />
                <span>New chat</span>
              </button>
              <div className="history-title">
                <h2>Past conversations</h2>
                {saving && (
                  <small role="status" aria-label="Saving">
                    <LoaderCircle size={14} className="progress-ring" />
                  </small>
                )}
              </div>
              <label className="search">
                <Search size={16} />
                <input
                  type="search"
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                  aria-label="Search conversations"
                  placeholder="Search"
                  maxLength={160}
                />
              </label>
              <div className="records">
                {!records.length && (
                  <div className="empty-history">
                    <MessageSquare size={21} />
                    <p>{query ? 'No matching conversations.' : 'No conversations yet.'}</p>
                  </div>
                )}
                {datedRecords.map(({ record, day }) => (
                  <div key={record.id} className={'record' + (record.id === selected?.id ? ' active' : '')}>
                    <button
                      className="record-name"
                      aria-current={record.id === selected?.id ? 'true' : undefined}
                      onClick={() => void open(record.id)}
                      title={record.title}
                    >
                      <span>{record.title}</span>
                      <small>
                        {dashboards[record.dashboard_id]}{day && ' · ' + day}
                      </small>
                    </button>
                    <button
                      className="icon"
                      title="Rename"
                      aria-label={'Rename ' + record.title}
                      disabled={saving || !!pending}
                      onClick={() => setEdit({ record, remove: false })}
                    >
                      <PencilLine />
                    </button>
                    <button
                      className="icon"
                      title="Delete"
                      aria-label={'Delete ' + record.title}
                      disabled={saving || !!pending}
                      onClick={() => setEdit({ record, remove: true })}
                    >
                      <Trash2 />
                    </button>
                  </div>
                ))}
              </div>
              {__C360_TEST_FIXTURE__ && <small>History clears on reload.</small>}
            </aside>
          </>
        )}
        <main className="workspace" inert={compact && nav}>
          {(context.cif || context.rm_id || context.branch_code || context.currency) && (
            <div className="context" aria-label="Active context">
              <div className="context-info">
                <span>{scope}</span>
                {context.cif && (
                  <button disabled={!!pending} onClick={() => setModal('accounts')}>
                    Accounts <ChevronDown size={12} />
                  </button>
                )}
                {context.cif && !__C360_TEST_FIXTURE__ && <button onClick={() => setModal('profile')}>Profile</button>}
                <button
                  aria-label="Clear context"
                  title="Clear context"
                  onClick={() => navigate(dashboard, emptyWorkspace(date))}
                >
                  <X size={14} />
                </button>
              </div>
            </div>
          )}
          {message && (
            <div className="notice" role="alert">
              <span>{message}</span>
              <button aria-label="Dismiss" onClick={() => setMessage('')}>
                <X size={16} />
              </button>
            </div>
          )}
          {opening && (
            <div className="notice">
              <LoadingStatus label="Opening conversation…" />
              <button onClick={stop}>Cancel</button>
            </div>
          )}
          <div className="workspace-content">
            {hasCanvas && (
              <div className="board-region" key={'board-' + documentRef.current.key} inert={mobileChat}>
                <Canvas
                  header={(controls, reveal) => (
                    <BoardHeader
                      controls={controls}
                      reveal={reveal}
                      state={state}
                      dashboard={dashboard}
                      metrics={metrics}
                      busy={!!pending || opening || catalogLoading}
                      add={(question) => void ask(question, false, dashboard, 'picker')}
                      assess={(prompt) => void ask({ prompt })}
                      blank={() => {
                        navigate(dashboard, { ...emptyWorkspace(date), context: { ...context } });
                        setView('pill');
                      }}
                    />
                  )}
                  state={state}
                  update={update}
                  dark={dark}
                  busy={!!pending || opening}
                  submit={(question) => void ask(question)}
                  refreshing={pending?.refresh?.tile}
                  skeleton={visualRequest && !localOverview ? pending.ids?.length || 1 : 0}
                />
              </div>
            )}
            {mobileChat && (
              <button
                className="chat-scrim"
                onClick={() => setView('pill')}
                aria-label="Dismiss conversation"
              />
            )}
            <Conversation
              key={'chat-' + documentRef.current.key}
              mode={mode}
              accountTurn={modal === 'accounts' ? undefined : accountTurn}
              state={state}
              dashboard={dashboard}
              metrics={metrics}
              catalogLoading={catalogLoading}
              pending={pending}
              liveStages={liveStages}
              liveText={liveText}
              draft={draftText}
              setDraft={setDraft}
              submit={(question, editing) => void ask(question, false, dashboard, 'chat', editing)}
              choose={choose}
              stop={stop}
              open={() => setView('side')}
              close={() => setView('pill')}
              center={() => setView('center')}
              dark={dark}
              onOpenDate={() => setModal('date')}
            />
          </div>
        </main>
      </div>

      {confirm && (
        <Dialog title="Switch customer?" close={() => setConfirm(null)}>
          <p>{confirm.text}</p>
          <p>The current conversation stays in history. A new one will open for the selected customer.</p>
          <footer>
            <button onClick={() => setConfirm(null)}>Cancel</button>
            <button
              className="primary"
              onClick={() => void ask(confirm.question, true, dashboard, 'chat', confirm.editing)}
            >
              Confirm switch
            </button>
          </footer>
        </Dialog>
      )}
      {edit && (
        <Dialog
          title={edit.remove ? 'Delete conversation?' : 'Rename conversation'}
          close={() => setEdit(null)}
        >
          <form onSubmit={editRecord}>
            {edit.remove ? (
              <p>Delete “{edit.record.title}” and all its saved reports? This cannot be undone.</p>
            ) : (
              <input
                autoFocus
                aria-label="Conversation title"
                name="title"
                defaultValue={edit.record.title}
                maxLength={160}
                required
              />
            )}
            <footer>
              <button type="button" disabled={working} onClick={() => setEdit(null)}>
                Cancel
              </button>
              <button className={edit.remove ? 'danger' : 'primary'} disabled={working}>
                {edit.remove ? 'Delete' : 'Save'}
              </button>
            </footer>
          </form>
        </Dialog>
      )}
      {modal === 'date' && (
        <Dialog title="Reporting date" close={() => setModal(null)}>
          <p>This date applies to your next question. Existing reports keep their original dates.</p>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              stop();
              const as_of_date = String(new FormData(event.currentTarget).get('date'));
              update({ ...state, as_of_date });
              setModal(null);
            }}
          >
            <input name="date" type="date" required aria-label="Reporting date" defaultValue={date} />
            <footer>
              <button className="primary">Apply date</button>
            </footer>
          </form>
        </Dialog>
      )}
      {modal === 'settings' && (
        <StaffSettings
          settings={settings}
          session={session}
          agent={agent}
          close={() => setModal(null)}
        />
      )}
      {modal === 'accounts' && context.cif && (
        <AccountPicker
          key={JSON.stringify([context.cif, date])}
          active={accountTurn}
          context={context}
          date={date}
          close={() => setModal(null)}
          choose={(choice) => {
            setModal(null);
            choose(choice);
          }}
        />
      )}
      {modal === 'agents' && (
        <AgentDetails
          dashboard={dashboard}
          available={available}
          openDashboard={openDashboard}
          latest={agent}
          access={checkAccess(session, __C360_TEST_FIXTURE__)}
          date={date}
          close={() => setModal(null)}
        />
      )}
      {modal === 'profile' && context.cif && !__C360_TEST_FIXTURE__ && (
        <Dialog title="Customer profile" close={() => setModal(null)} large>
          <CustomerProfilePanel
            key={JSON.stringify([session.user?.id, context.cif, date, canRevealProfile(session, __C360_TEST_FIXTURE__)])}
            customer={{ cif: context.cif, date }}
            allowed={canRevealProfile(session, __C360_TEST_FIXTURE__)}
          />
        </Dialog>
      )}
    </div>
  );
}
