import '../loading.css';

// The same mark can live beside a button label or in a polite live region.
// The bars are decorative and never imply a percentage or a completed step.
export function ActivityWave() {
  return (
    <span aria-hidden="true" className="activity-wave">
      <span />
      <span />
      <span />
      <span />
      <span />
    </span>
  );
}

export function LoadingStatus({ label, compact = false }: { label: string; compact?: boolean }) {
  return (
    <span className="loading-status" role="status">
      <ActivityWave />
      <span className={compact ? 'visually-hidden' : undefined}>{label}</span>
    </span>
  );
}
