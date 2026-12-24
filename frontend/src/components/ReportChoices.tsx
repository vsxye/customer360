import { useEffect, useRef, useState, type KeyboardEvent } from 'react';
import {
  ArrowLeftRight,
  ArrowUpRight,
  ChartNoAxesCombined,
  ChartPie,
  ContactRound,
  HandCoins,
  Landmark,
  Search,
  ShieldCheck,
  WalletCards,
} from 'lucide-react';
import { humanize, type Metric } from '../services/bankingWorkbenchApi';

function reportIcon(id: string) {
  if (/arrears|delinquency|npl|exposure|utilisation/.test(id)) return ShieldCheck;
  if (/loan|repayment|credit/.test(id)) return HandCoins;
  if (/profile|customer|status|dormant/.test(id)) return ContactRound;
  if (/branch|agency/.test(id)) return Landmark;
  if (/mix|revenue|income|pnl|gl-/.test(id)) return ChartPie;
  if (/txn|channels|border|last-30/.test(id)) return ArrowLeftRight;
  if (/trend|performance|growth/.test(id)) return ChartNoAxesCombined;
  return WalletCards;
}

export function ReportChoices({
  metrics,
  busy,
  choose,
}: {
  metrics: Metric[];
  busy: boolean;
  choose: (metric: Metric) => void;
}) {
  const [query, setQuery] = useState('');
  const search = useRef<HTMLInputElement>(null);
  const grid = useRef<HTMLDivElement>(null);
  const words = query.toLowerCase().trim().split(/\s+/);
  const matches = metrics.filter((item) => {
    const text = [item.title, item.description, item.scope].join(' ').toLowerCase();
    return words.every((word) => text.includes(word));
  });

  useEffect(() => {
    // Don't summon a touch keyboard over the choices when the dialog opens.
    if (matchMedia('(pointer:fine)').matches) search.current?.focus({ preventScroll: true });
  }, []);

  function navigate(event: KeyboardEvent) {
    if (event.altKey || event.ctrlKey || event.metaKey || !grid.current || busy) return;
    const buttons = Array.from(grid.current.querySelectorAll('button'));
    const i = buttons.indexOf(event.target as HTMLButtonElement);
    if (i < 0) {
      if (event.key === 'ArrowDown' && buttons.length) {
        event.preventDefault();
        buttons[0].focus();
      } else if (event.key === 'Enter' && matches.length === 1 && !event.nativeEvent.isComposing) {
        event.preventDefault();
        choose(matches[0]);
      }
      return;
    }
    const stride = buttons[1]?.offsetTop === buttons[0].offsetTop ? 2 : 1;
    const target: Record<string, number> = {
      ArrowUp: i - stride,
      ArrowDown: i + stride,
      ArrowLeft: i - 1,
      ArrowRight: i + 1,
      Home: 0,
      End: buttons.length - 1,
    };
    if (!Object.hasOwn(target, event.key)) return;
    event.preventDefault();
    if (target[event.key] < 0) search.current?.focus();
    else buttons[target[event.key]]?.focus();
  }

  return (
    <>
      <label className="search report-search">
        <Search size={16} aria-hidden="true" />
        <input
          ref={search}
          type="search"
          placeholder="Search reports"
          aria-label="Search reports"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          onKeyDown={navigate}
        />
        <small role="status">
          {matches.length} {matches.length === 1 ? 'report' : 'reports'}
        </small>
      </label>
      <div
        className="catalog report-options"
        role="group"
        aria-label="Available reports"
        ref={grid}
        onKeyDown={navigate}
      >
        {matches.map((item) => {
          const Icon = reportIcon(item.id);
          const description = item.description || humanize(item.scope || '');
          return (
            <button
              key={item.id}
              type="button"
              disabled={busy}
              onClick={() => choose(item)}
              title={description}
            >
              <span className="report-symbol" aria-hidden="true">
                <Icon />
              </span>
              <span>
                {item.title}
                {description && <small>{description}</small>}
              </span>
              <ArrowUpRight aria-hidden="true" />
            </button>
          );
        })}
        {!matches.length && <small>No matching reports.</small>}
      </div>
    </>
  );
}
