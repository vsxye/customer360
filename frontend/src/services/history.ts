import { fetchJson } from './bankingWorkbenchApi.ts';
import type { DashboardId } from '../types/dashboard';
import type { Workspace } from './workspace';

export type Summary = {
  id: string;
  title: string;
  version: number;
  dashboard_id: DashboardId;
  demo: boolean;
  updated_at: string;
};
export type Conversation = Summary & { workspace: Workspace };
export type ConversationBody = Pick<Conversation, 'title' | 'dashboard_id' | 'workspace'> & { version?: number };
export type Draft = { key: string; summary?: Summary; pending?: Workspace; running?: Promise<void> };
export const draft = (summary?: Summary): Draft => ({
  key:
    crypto.randomUUID?.() ??
    Array.from(crypto.getRandomValues(new Uint8Array(16)), (n) => n.toString(16).padStart(2, '0')).join(''),
  summary,
});
export const reason = (error: unknown) =>
  error instanceof Error ? error.message : 'Request unsuccessful. Try again.';

// Server versions guard against other sessions. Serialize rapid edits in this tab,
// keeping only the newest layout while a previous save is still in flight.
export class History {
  private writes = new AbortController();
  // React may remount an effect during development. Never reuse a cancelled
  // signal, and never let an older queue inherit a fresh session's signal.
  attach() {
    if (this.writes.signal.aborted) this.writes = new AbortController();
    const session = this.writes;
    return () => session.abort();
  }
  private writeSignal() {
    this.writes.signal.throwIfAborted();
    return AbortSignal.any([this.writes.signal, AbortSignal.timeout(20000)]);
  }
  private path(id: string) {
    return '/conversations/' + encodeURIComponent(id);
  }
  async list(signal: AbortSignal, query: string) {
    const data = await fetchJson<{ conversations: Summary[] }>(
      query ? '/conversations/search' : '/conversations',
      query ? { signal, method: 'POST', body: JSON.stringify({ q: query }) } : { signal },
    );
    return data.conversations.filter((record) => record.demo === false);
  }
  async open(id: string, signal: AbortSignal) {
    const record = await fetchJson<Conversation>(this.path(id), { signal });
    if (
      !record ||
      record.demo !== false ||
      !record.workspace?.context ||
      !Array.isArray(record.workspace?.entries) ||
      !Array.isArray(record.workspace?.turns) ||
      record.workspace.credit?.source_mode === 'SYNTHETIC_DEMO' ||
      record.workspace.entries.some((item) => ['demo', 'demo-reporting'].includes(item.source)) ||
      record.workspace.turns.some((turn) =>
        turn.credit?.source_mode === 'SYNTHETIC_DEMO' ||
        turn.datasets?.some((item) => ['demo', 'demo-reporting'].includes(item.source)),
      )
    )
      throw new Error('Cannot open this conversation in the current workspace.');
    return record;
  }
  async remove(record: Summary) {
    const signal = this.writeSignal();
    await fetchJson(this.path(record.id), {
      signal,
      method: 'DELETE',
      body: JSON.stringify({ version: record.version }),
    });
  }
  async rename(record: Summary, title: string): Promise<Summary> {
    const saved = await fetchJson<Summary>(this.path(record.id), {
      signal: this.writeSignal(),
      method: 'PATCH',
      body: JSON.stringify({ version: record.version, title }),
    });
    if (saved.demo !== false) throw new Error('Invalid conversation source.');
    return saved;
  }
  protected async persist(doc: Draft, body: ConversationBody): Promise<Summary> {
    const prior = doc.summary;
    const saved = await fetchJson<Summary>(prior ? this.path(prior.id) : '/conversations', {
      signal: this.writeSignal(),
      method: prior ? 'PATCH' : 'POST',
      body: JSON.stringify(body),
    });
    this.writes.signal.throwIfAborted();
    if (saved.demo !== false) throw new Error('Invalid conversation source.');
    return saved;
  }
  async save(doc: Draft, dashboard_id: DashboardId, workspace: Workspace) {
    const lifetime = this.writes.signal;
    lifetime.throwIfAborted();
    doc.pending = workspace;
    if (doc.running) return doc.running;
    const write = async () => {
      while (doc.pending) {
        lifetime.throwIfAborted();
        const state = doc.pending;
        doc.pending = undefined;
        const prior = doc.summary;
        // An automatically loaded overview is a poor title when the next
        // turn is the first user question. Use the already masked question.
        const first = state.turns.find((turn) => turn.question.prompt !== 'Show dashboard') ?? state.turns[0];
        const title =
          prior?.title ||
          first?.question.label?.slice(0, 80) ||
          first?.question.prompt.slice(0, 80) ||
          'New conversation';
        const body = { title, dashboard_id, workspace: state, version: prior?.version };
        const saved = await this.persist(doc, body);
        lifetime.throwIfAborted();
        doc.summary = saved;
      }
    };
    try {
      doc.running = Promise.resolve().then(write);
      await doc.running;
    } finally {
      if (lifetime.aborted) doc.pending = undefined;
      doc.running = undefined;
    }
  }
}
