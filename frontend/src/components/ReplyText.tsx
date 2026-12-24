import { memo, useLayoutEffect, useMemo, useRef } from 'react';
import { ChevronsRight } from 'lucide-react';
import type { Turn } from '../services/workspace';
import { replyParts } from '../services/replyParts';
import '../reply.css';

// Only a freshly completed response may animate. Never store transient state in
// the workspace or retype customer data when switching or reopening a thread.
const arrivals = new WeakMap<Turn, number>();
export function markNewReply(turn?: Turn) {
  if (turn && !turn.error) arrivals.set(turn, performance.now());
}

export function WelcomeQuestion() {
  return (
    <h1 className="welcome-question" aria-label="What would you like to check?">
      What would you like to{' '}
      <span className="typed-accent" aria-hidden="true">
        {'check?'.split('').map((letter, i) => <span key={i}>{letter}</span>)}
      </span>
    </h1>
  );
}

export const ReplyText = memo(function ReplyText({ turn, latest }: { turn: Turn; latest: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  const skip = useRef<() => void>(() => {});
  const arrival = useRef(arrivals.get(turn));
  const paragraphs = useMemo(() => replyParts(turn.text), [turn.text]);
  useLayoutEffect(() => {
    const node = ref.current;
    const start = arrival.current;
    if (!node || !latest || start === undefined || performance.now() - start > 2000) return;
    const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
    const disabled = () => document.documentElement.dataset.motion === 'reduced' || motion.matches || document.hidden;
    if (disabled()) return;
    const words = node.querySelectorAll<HTMLElement>('[data-piece]');
    if (!words.length) return;
    // The backend has already completed validation. All evidence and amounts
    // are final, and the log exposes the full response to screen readers once.
    let frame = 0;
    let revealed = 0;
    const duration = Math.min(1850, Math.max(320, turn.text.length * 12));
    const began = performance.now();
    const finish = () => {
      cancelAnimationFrame(frame);
      delete node.dataset.typing;
      if (revealed) delete words[revealed - 1].dataset.caret;
      arrivals.delete(turn);
    };
    skip.current = finish;
    node.dataset.typing = 'true';
    const tick = (now: number) => {
      if (disabled() || now - began >= duration) {
        finish();
        return;
      }
      const next = Math.max(1, Math.ceil(((now - began) / duration) * words.length));
      if (next > revealed) {
        if (revealed) delete words[revealed - 1].dataset.caret;
        while (revealed < next) words[revealed++].dataset.shown = 'true';
        words[revealed - 1].dataset.caret = 'true';
      }
      frame = requestAnimationFrame(tick);
    };
    tick(began);
    document.addEventListener('visibilitychange', finish);
    motion.addEventListener('change', finish);
    return () => {
      document.removeEventListener('visibilitychange', finish);
      motion.removeEventListener('change', finish);
      finish();
    };
  }, [turn, latest]);
  return (
    <div className="reply-copy" ref={ref} onPointerDown={(event) => {
      if (!(event.target as Element).closest('button')) skip.current();
    }}>
      {paragraphs.map(({heading, chunks}, i) => (
        <div key={i}>
          {heading && <h3>{heading}</h3>}
          <p>{chunks.map((part, j) => <span key={j} data-piece="">{part}</span>)}</p>
        </div>
      ))}
      <button type="button" className="finish-reply" aria-label="Show full reply"
        title="Show full reply" onClick={() => skip.current()}>
        <ChevronsRight size={16} />
      </button>
    </div>
  );
});
