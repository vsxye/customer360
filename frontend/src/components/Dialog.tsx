import { useId, useLayoutEffect, useRef, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { ArrowLeft, X } from 'lucide-react';
import '../dialogs.css';

export function Dialog({
  title,
  close,
  back,
  children,
  large = false,
}: {
  title: string;
  close: () => void;
  back?: () => void;
  children: ReactNode;
  large?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  const exit = useRef<Animation | null>(null);
  function dismiss() {
    const el = ref.current;
    if (!el || exit.current) return;
    if (
      document.documentElement.dataset.motion === 'reduced' ||
      window.matchMedia('(prefers-reduced-motion: reduce)').matches ||
      !el.animate
    ) {
      close();
      return;
    }
    // Keep the modal focus boundary until the card and scrim finish fading.
    el.dataset.closing = 'true';
    const fade = el.animate(
      [
        { opacity: 1, transform: 'none' },
        { opacity: 0, transform: 'translateY(6px) scale(.985)' },
      ],
      { duration: 125, easing: 'ease-in', fill: 'forwards' },
    );
    exit.current = fade;
    fade.onfinish = close;
  }
  // Close while the dialog is still connected so the browser restores the opener.
  useLayoutEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => {
      exit.current?.cancel();
      exit.current = null;
      el.close();
    };
  }, []);
  // Floating surfaces may be transformed or non-interactive. Keep native
  // modal targeting outside them, including when the composer is minimized.
  return createPortal(
    <dialog
      ref={ref}
      className={large ? 'workspace-dialog large' : 'workspace-dialog'}
      aria-labelledby={id}
      onKeyDown={(event) => {
        // Native search fields can consume Escape before the dialog receives cancel.
        if (event.key === 'Escape' && !event.nativeEvent.isComposing) {
          event.preventDefault();
          event.stopPropagation();
          dismiss();
        }
      }}
      onCancel={(event) => {
        event.preventDefault();
        dismiss();
      }}
      onClick={(event) => {
        if (event.target === ref.current) dismiss();
      }}
    >
      <div className="dialog-inner">
        <header>
          {back && (
            <button type="button" autoFocus onClick={back}>
              <ArrowLeft size={17} aria-hidden="true" /> Back
            </button>
          )}
          <h2 id={id}>{title}</h2>
          <button type="button" aria-label="Close dialog" onClick={dismiss}>
            <X size={18} />
          </button>
        </header>
        <div className="dialog-body">{children}</div>
      </div>
    </dialog>,
    document.body,
  );
}
