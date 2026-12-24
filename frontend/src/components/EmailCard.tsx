import { useRef, useState, type FormEvent } from 'react';
import { createPortal } from 'react-dom';
import {
  Check,
  Copy,
  Download,
  Eye,
  FileText,
  Layers,
  Loader2,
  Mail,
  Paperclip,
  RefreshCw,
  Upload,
  X,
} from 'lucide-react';
import type { EmailDraft } from '../services/bankingWorkbenchApi';

type Phase = 'select_widgets' | 'ask_email' | 'compose' | 'sending' | 'tick' | 'sent' | 'error';
type Tone = 'executive' | 'concise' | 'formal' | 'friendly';

const TONES: { id: Tone; label: string }[] = [
  { id: 'executive', label: 'Executive' },
  { id: 'concise', label: 'Concise' },
  { id: 'formal', label: 'Formal' },
  { id: 'friendly', label: 'Friendly' },
];

export function EmailCard({
  draft: initialDraft,
  autoOpen = false,
  onClose,
}: {
  draft: EmailDraft;
  autoOpen?: boolean;
  onClose?: () => void;
}) {
  const [draft, setDraft] = useState<EmailDraft>(initialDraft);
  const [open, setOpen] = useState(autoOpen);
  const [phase, setPhase] = useState<Phase>(
    initialDraft.widget_selection_required
      ? 'select_widgets'
      : initialDraft.recipient
        ? 'compose'
        : 'ask_email',
  );
  const [selectedIds, setSelectedIds] = useState<string[]>(
    initialDraft.selected_widget_ids?.length
      ? initialDraft.selected_widget_ids
      : initialDraft.widget_selection_required
        ? []
        : (initialDraft.available_widgets ?? []).map((w) => w.id),
  );
  const [tone, setTone] = useState<Tone>(initialDraft.tone || 'executive');
  const [recipient, setRecipient] = useState(initialDraft.recipient || '');
  const [cc, setCc] = useState(initialDraft.cc || '');
  const [subject, setSubject] = useState(initialDraft.subject || 'Banking Report');
  const [body, setBody] = useState(initialDraft.body || '');
  const [uploadedFile, setUploadedFile] = useState<File | null>(null);
  const [errorMsg, setErrorMsg] = useState('');
  const [sentNote, setSentNote] = useState('');
  const [copied, setCopied] = useState(false);
  const [building, setBuilding] = useState(false);
  const [showPreview, setShowPreview] = useState(Boolean(initialDraft.view_url));
  const [showWidgetEditor, setShowWidgetEditor] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const availWidgets = draft.available_widgets ?? [];
  const isValidEmail = /^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,24}$/.test(recipient.trim());

  function closeModal() {
    setOpen(false);
    onClose?.();
  }

  function toggleWidget(id: string) {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  }

  async function rebuildBundle(nextTone: Tone = tone, ids: string[] = selectedIds) {
    setBuilding(true);
    setErrorMsg('');
    try {
      const resp = await fetch('/api/email/compose-bundle', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          cif: draft.cif || '',
          prompt: draft.prompt_context || draft.subject || 'Prepare banking report email',
          recipient: recipient.trim(),
          tone: nextTone,
          widgets: availWidgets,
          selected_widget_ids: ids,
        }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || !data.ok || !data.draft) {
        setErrorMsg(data.message || 'Could not rebuild PDF and email draft.');
        return;
      }
      const next = data.draft as EmailDraft;
      setDraft(next);
      setSubject(next.subject);
      setBody(next.body);
      setTone(nextTone);
      setSelectedIds(next.selected_widget_ids || ids);
      setShowWidgetEditor(false);
      setShowPreview(Boolean(next.view_url));
      setUploadedFile(null);
      setPhase(recipient.trim() ? 'compose' : 'ask_email');
    } catch {
      setErrorMsg('Network error while rebuilding PDF and draft.');
    } finally {
      setBuilding(false);
    }
  }

  function handleAskContinue(event: FormEvent) {
    event.preventDefault();
    if (!isValidEmail) {
      setErrorMsg('Enter a valid email address (for example analyst@bank.mw).');
      return;
    }
    setErrorMsg('');
    setPhase('compose');
  }

  async function handleConfirm() {
    if (!isValidEmail) {
      setErrorMsg('Enter a valid recipient email address.');
      return;
    }
    if (!draft.report_id && !uploadedFile) {
      setErrorMsg('A PDF attachment is required for every email. Build or upload a PDF first.');
      return;
    }
    setErrorMsg('');
    setPhase('sending');
    try {
      const form = new FormData();
      form.append('to_email', recipient.trim());
      if (cc.trim()) form.append('cc_emails', cc.trim());
      form.append('subject', subject.trim());
      form.append('body', body.trim());
      form.append('report_id', draft.report_id || '');
      form.append('confirmed', 'true');
      if (uploadedFile) form.append('pdf', uploadedFile);

      const resp = await fetch('/api/email/send', {
        method: 'POST',
        credentials: 'same-origin',
        body: form,
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || !data.ok) {
        setPhase('error');
        setErrorMsg(data.message || 'Could not dispatch email.');
        return;
      }
      setSentNote(
        data.delivery_mode === 'sent_smtp'
          ? `Email sent to ${data.recipient}${data.cc?.length ? ` (CC: ${data.cc.join(', ')})` : ''}`
          : `Email queued in local outbox for ${data.recipient} with ${data.attachment || 'PDF'} (configure .smtp.local for external SMTP)`,
      );
      setPhase('tick');
      window.setTimeout(() => setPhase('sent'), 650);
    } catch {
      setPhase('error');
      setErrorMsg('Network error while sending email.');
    }
  }

  function copyEmailText() {
    void navigator.clipboard?.writeText(`Subject: ${subject}\n\n${body}`).then(() => {
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    });
  }

  const isMorphing = phase === 'sending' || phase === 'tick' || phase === 'sent';

  // Compact launcher button anchored inside the chat bubble
  const launcher = (
    <div className="email-launcher-pill">
      <div className="email-launcher-meta">
        <Mail size={15} />
        <div>
          <strong>
            {phase === 'sent'
              ? 'Email Sent'
              : draft.widget_selection_required
                ? `Select widgets for PDF (${availWidgets.length} available)`
                : draft.filename || 'Email Review Card'}
          </strong>
          <small>
            {draft.cif ? `CIF ${draft.cif} · ` : ''}
            {draft.size_bytes ? `${Math.max(1, Math.round(draft.size_bytes / 1024))} KB PDF` : 'PDF required'}
            {draft.verification ? ` · ${draft.verification.verdict === 'PASS' ? 'Verified' : draft.verification.verdict}` : ''}
          </small>
        </div>
      </div>
      <div className="email-launcher-actions">
        {draft.download_url && (
          <a href={draft.download_url} download={draft.filename || 'report.pdf'} className="email-dl-btn">
            <Download size={13} /> PDF
          </a>
        )}
        <button type="button" className="primary" onClick={() => setOpen(true)}>
          <Eye size={13} /> {phase === 'sent' ? 'View receipt' : 'Open Email Card'}
        </button>
      </div>
    </div>
  );

  if (!open) return launcher;

  const modal = (
    <div
      className="email-overlay"
      role="dialog"
      aria-modal="true"
      aria-label="Email review and PDF studio"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget && phase !== 'sending') closeModal();
      }}
    >
      <section className={'email-card email-card-modal phase-' + phase}>
        {/* Header Bar */}
        <header className="email-card-head">
          <div className="email-card-title">
            <Mail size={17} />
            <div>
              <strong>
                {draft.cif ? `Customer Email Review · CIF ${draft.cif}` : 'Email Review & PDF Studio'}
              </strong>
              <small>
                {draft.filename || (draft.widget_selection_required ? 'Choose widgets to build PDF' : 'Mandatory PDF')}
                {draft.size_bytes ? ` · ${Math.max(1, Math.round(draft.size_bytes / 1024))} KB` : ''}
                {draft.reports_included?.length ? ` · ${draft.reports_included.length} widget(s)` : ''}
              </small>
            </div>
          </div>
          <div className="email-pdf-actions">
            {draft.verification && (
              <span className={'email-verify-badge is-' + draft.verification.verdict.toLowerCase()}>
                {draft.verification.verdict === 'PASS' ? 'Verified' : draft.verification.verdict}
              </span>
            )}
            {availWidgets.length > 0 && phase !== 'select_widgets' && !isMorphing && (
              <button type="button" onClick={() => setShowWidgetEditor((v) => !v)}>
                <Layers size={14} />
                <span>{showWidgetEditor ? 'Hide widgets' : 'Edit widgets'}</span>
              </button>
            )}
            {draft.view_url && (
              <button type="button" onClick={() => setShowPreview((v) => !v)} aria-pressed={showPreview}>
                <Eye size={14} />
                <span>{showPreview ? 'Hide PDF' : 'View PDF'}</span>
              </button>
            )}
            {draft.download_url && (
              <a className="email-dl-btn" href={draft.download_url} download={draft.filename || 'report.pdf'}>
                <Download size={14} />
                <span>Download PDF</span>
              </a>
            )}
            <button type="button" className="icon" aria-label="Close email review" onClick={closeModal}>
              <X size={16} />
            </button>
          </div>
        </header>

        {/* Verification Checklist */}
        {draft.verification && draft.verification.checks?.length > 0 && !isMorphing && (
          <details className="email-verify-bar">
            <summary>
              {draft.drafted_by ? `Drafted by ${draft.drafted_by} · ` : ''}
              Verified by {draft.verification.verified_by || 'mcp-email-verifier'} ({draft.verification.checks.length} checks)
            </summary>
            <ul className="email-verify-list">
              {draft.verification.checks.map((chk, idx) => (
                <li key={idx} className={'is-' + chk.status}>
                  <strong>{chk.name}:</strong> {chk.detail}
                </li>
              ))}
            </ul>
          </details>
        )}

        {/* Multi-select Widget Picker (Ambiguous request OR Edit widgets) */}
        {(phase === 'select_widgets' || showWidgetEditor) && !isMorphing && (
          <div className="email-widget-picker">
            <div className="email-picker-head">
              <strong>Select widgets to include in the PDF (charts + tables)</strong>
              <div>
                <button type="button" onClick={() => setSelectedIds(availWidgets.map((w) => w.id))}>Select all</button>
                <button type="button" onClick={() => setSelectedIds([])}>Clear</button>
              </div>
            </div>
            <div className="email-widget-grid">
              {availWidgets.map((w) => {
                const checked = selectedIds.includes(w.id);
                return (
                  <label key={w.id} className={'email-widget-opt' + (checked ? ' is-checked' : '')}>
                    <input type="checkbox" checked={checked} onChange={() => toggleWidget(w.id)} />
                    <div>
                      <strong>{w.title}</strong>
                      <small>
                        {w.chart_type && w.chart_type !== 'auto' ? `${w.chart_type} chart · ` : ''}
                        {w.row_count ?? 0} row(s)
                        {w.tool === 'financial-calculator' ? ' · Calculator' : ''}
                      </small>
                    </div>
                  </label>
                );
              })}
            </div>
            <div className="email-picker-foot">
              <small>{selectedIds.length === 0 ? '0 selected → builds an Executive Brief PDF' : `${selectedIds.length} widget(s) selected → each gets a vector graph + table in the PDF`}</small>
              <button
                type="button"
                className="primary"
                disabled={building}
                onClick={() => void rebuildBundle(tone, selectedIds)}
              >
                {building ? (
                  <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                    <Loader2 size={14} className="email-spin" /> Building PDF…
                  </span>
                ) : (
                  <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                    <FileText size={14} /> Build PDF &amp; Draft Email
                  </span>
                )}
              </button>
            </div>
          </div>
        )}

        {/* Main Review Split Grid (Left: Email Composer | Right: Live PDF Preview) */}
        {phase !== 'select_widgets' && !isMorphing && (
          <div className={'email-studio-grid' + (showPreview && draft.view_url ? ' has-preview' : '')}>
            <div className="email-studio-left">
              {phase === 'ask_email' && (
                <form className="email-ask-form" onSubmit={handleAskContinue}>
                  <label>
                    <span>Recipient email address</span>
                    <input
                      type="email"
                      required
                      autoFocus
                      placeholder="name@bank.mw"
                      value={recipient}
                      onChange={(e) => setRecipient(e.target.value)}
                    />
                  </label>
                  {errorMsg && <p className="email-err" role="alert">{errorMsg}</p>}
                  <div className="email-footer">
                    <button type="button" onClick={closeModal}>Cancel</button>
                    <button type="submit" className="primary">Open email composer</button>
                  </div>
                </form>
              )}

              {(phase === 'compose' || phase === 'error') && (
                <div className="email-compose">
                  <div className="email-row-2">
                    <label>
                      <span>To</span>
                      <input
                        type="email"
                        value={recipient}
                        onChange={(e) => setRecipient(e.target.value)}
                        placeholder="name@bank.mw"
                      />
                    </label>
                    <label>
                      <span>CC (optional)</span>
                      <input
                        type="text"
                        value={cc}
                        onChange={(e) => setCc(e.target.value)}
                        placeholder="boss@bank.mw, risk@bank.mw"
                      />
                    </label>
                  </div>
                  <label>
                    <span>Subject</span>
                    <input type="text" value={subject} onChange={(e) => setSubject(e.target.value)} />
                  </label>

                  {/* Tone switcher + Regenerate draft */}
                  <div className="email-tone-bar">
                    <div className="email-tone-tabs" role="tablist" aria-label="Email tone">
                      {TONES.map((t) => (
                        <button
                          key={t.id}
                          type="button"
                          role="tab"
                          aria-selected={tone === t.id}
                          className={tone === t.id ? 'is-active' : ''}
                          disabled={building}
                          onClick={() => void rebuildBundle(t.id, selectedIds)}
                        >
                          {t.label}
                        </button>
                      ))}
                    </div>
                    <div className="email-tool-btns">
                      <button type="button" onClick={copyEmailText} title="Copy subject & message">
                        {copied ? <Check size={13} /> : <Copy size={13} />}
                        <span>{copied ? 'Copied' : 'Copy'}</span>
                      </button>
                      <button
                        type="button"
                        disabled={building}
                        onClick={() => void rebuildBundle(tone, selectedIds)}
                        title="Regenerate draft with mcp-email-writer"
                      >
                        <RefreshCw size={13} className={building ? 'email-spin' : ''} />
                        <span>Redraft</span>
                      </button>
                    </div>
                  </div>

                  <label>
                    <span>Message</span>
                    <textarea rows={9} value={body} onChange={(e) => setBody(e.target.value)} />
                  </label>

                  <div className="email-attach-row">
                    <span className="email-attach-pill">
                      <Paperclip size={13} />
                      {uploadedFile ? uploadedFile.name : draft.filename || 'PDF required'}
                    </span>
                    <input
                      ref={fileRef}
                      type="file"
                      accept="application/pdf"
                      hidden
                      onChange={(e) => {
                        const f = e.target.files?.[0] || null;
                        if (f && f.size > 10 * 1024 * 1024) {
                          setErrorMsg('PDF attachment must be under 10 MB.');
                          return;
                        }
                        setErrorMsg('');
                        setUploadedFile(f);
                      }}
                    />
                    <button type="button" className="email-upload-btn" onClick={() => fileRef.current?.click()}>
                      <Upload size={13} />
                      <span>{uploadedFile ? 'Replace PDF' : 'Upload PDF'}</span>
                    </button>
                  </div>

                  <small className="email-mode-note">
                    {draft.smtp_configured
                      ? 'SMTP configured — confirming sends externally with the PDF attached.'
                      : 'Local outbox mode — confirming saves the RFC-2822 .eml + PDF to the audited local outbox (add .smtp.local for external SMTP).'}
                  </small>
                  {errorMsg && <p className="email-err" role="alert">{errorMsg}</p>}
                  <div className="email-footer">
                    <button type="button" onClick={closeModal}>Cancel</button>
                    <button type="button" className="primary" onClick={() => void handleConfirm()}>
                      Confirm &amp; Send
                    </button>
                  </div>
                </div>
              )}
            </div>

            {showPreview && draft.view_url && (
              <div className="email-studio-right">
                <iframe src={draft.view_url} title="Generated PDF report preview with graphs" />
              </div>
            )}
          </div>
        )}

        {/* Dynamic Morphing Status Box */}
        {isMorphing && (
          <div className="email-morph-wrap" role="status" aria-live="polite">
            <div className={'email-morph-box is-' + phase}>
              {phase === 'sending' && (
                <>
                  <Loader2 size={18} className="email-spin" />
                  <span>Sending…</span>
                </>
              )}
              {phase === 'tick' && (
                <span className="email-tick-circle" aria-label="Sent">
                  <Check size={20} />
                </span>
              )}
              {phase === 'sent' && (
                <>
                  <span className="email-tick-circle is-small" aria-hidden="true">
                    <Check size={15} />
                  </span>
                  <span className="email-sent-text">{sentNote || 'The email was sent.'}</span>
                  <button type="button" className="email-close-btn" onClick={closeModal}>
                    <X size={14} />
                    <span>Close</span>
                  </button>
                </>
              )}
            </div>
          </div>
        )}
      </section>
    </div>
  );

  return (
    <>
      {launcher}
      {createPortal(modal, document.body)}
    </>
  );
}
