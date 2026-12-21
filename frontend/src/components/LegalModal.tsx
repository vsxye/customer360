import { useEffect } from 'react';
import { X } from 'lucide-react';

export type LegalDocType = 'privacy' | 'terms' | 'cookies';

interface Props {
  doc: LegalDocType;
  onClose: () => void;
}

export function LegalModal({ doc, onClose }: Props) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  const content: Record<LegalDocType, { title: string; subtitle: string; sections: { heading: string; body: string }[] }> = {
    privacy: {
      title: 'Privacy Policy',
      subtitle: 'Data minimization & protection',
      sections: [
        {
          heading: '1. Only necessary data',
          body: 'This workspace requests only the minimum identifiers needed to load an account view (CIF or Account No and reporting date). Sensitive fields are masked by default.',
        },
        {
          heading: '2. Zero third-party tracking',
          body: 'No external analytics scripts, advertising pixels, third-party fonts, or social embeds are loaded by this application.',
        },
        {
          heading: '3. Banking confidentiality & read-only scope',
          body: 'All live database access executes strictly in read-only mode against Oracle ADWHS with row caps and timeouts. Demo records are synthetic placeholders.',
        },
      ],
    },
    terms: {
      title: 'Terms & Conditions',
      subtitle: 'Authorized use notice',
      sections: [
        {
          heading: '1. Authorized personnel only',
          body: 'Access to customer balances, loan positions, and portfolio analytics is restricted to authorized banking staff acting within assigned permissions.',
        },
        {
          heading: '2. AI-generated insights & verification',
          body: 'Responses are grounded directly in verified Oracle query outputs. Credit eligibility and underwriting decisions always require formal review and external bureau verification.',
        },
        {
          heading: '3. Safe dynamic querying',
          body: 'Out-of-scope database queries are parsed through a strict read-only SQL allowlist blocking all mutating, DDL, PL/SQL, and cross-schema statements.',
        },
      ],
    },
    cookies: {
      title: 'Cookie Policy',
      subtitle: 'Essential session storage only',
      sections: [
        {
          heading: '1. Strictly necessary session cookie',
          body: 'When Keycloak (Authlib) SSO is enabled, the backend uses a single HTTP-only session cookie required strictly for login state and CSRF protection.',
        },
        {
          heading: '2. No marketing or tracking cookies',
          body: 'This platform does not set tracking cookies, cross-site identifiers, or advertising profiles.',
        },
      ],
    },
  };

  const active = content[doc];

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="legal-modal-title" onClick={onClose}>
      <div className="modal-card reveal-card" onClick={e => e.stopPropagation()}>
        <header className="modal-header">
          <div>
            <p className="modal-sub">{active.subtitle}</p>
            <h3 id="legal-modal-title">{active.title}</h3>
          </div>
          <button type="button" className="icon-button quiet" aria-label={`Close ${active.title}`} onClick={onClose}>
            <X size={16} />
          </button>
        </header>
        <div className="modal-body">
          {active.sections.map(s => (
            <div key={s.heading} className="legal-section">
              <h4>{s.heading}</h4>
              <p>{s.body}</p>
            </div>
          ))}
        </div>
        <footer className="modal-footer">
          <button type="button" className="primary" onClick={onClose}>Close</button>
        </footer>
      </div>
    </div>
  );
}
