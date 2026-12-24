import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import {
  Accessibility,
  Contrast,
  LogOut,
  Monitor,
  Settings2,
  ShieldCheck,
  Type,
  UserRound,
  Waves,
} from 'lucide-react';
import type { Session } from '../App';
import type { Agent } from '../services/bankingWorkbenchApi';
import { humanize } from '../services/bankingWorkbenchApi';
import { navigationIndex } from '../services/workspace';
import { BackgroundModes, type useAppearance } from './BackgroundModes';
import { PolicySections } from './LegalModal';
import { Dialog } from './Dialog';

export type Settings = {
  dark: boolean;
  setDark: (value: boolean) => void;
  appearance: ReturnType<typeof useAppearance>;
  contrast: boolean;
  setContrast: (value: boolean) => void;
  large: boolean;
  setLarge: (value: boolean) => void;
  reduced: boolean;
  setReduced: (value: boolean) => void;
};

export function StaffMenu({
  session,
  showSettings,
  logout,
}: {
  session: Session;
  showSettings: () => void;
  logout: () => void;
}) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const menu = useRef<HTMLDivElement>(null);
  const id = useId();
  const first = useRef(0);
  useLayoutEffect(() => {
    if (open) menu.current?.querySelectorAll('button')[first.current]?.focus();
  }, [open]);
  useEffect(() => {
    if (!open) return;
    function outside(event: Event) {
      if (event.target instanceof Node && !root.current?.contains(event.target)) setOpen(false);
    }
    document.addEventListener('pointerdown', outside);
    document.addEventListener('focusin', outside);
    return () => {
      document.removeEventListener('pointerdown', outside);
      document.removeEventListener('focusin', outside);
    };
  }, [open]);
  function close() {
    setOpen(false);
    trigger.current?.focus();
  }
  return (
    <div
      className="staff-menu"
      ref={root}
      onKeyDown={(event) => {
        if (open && event.key === 'Escape') {
          event.preventDefault();
          event.stopPropagation();
          close();
        }
      }}
    >
      <button
        ref={trigger}
        className="avatar"
        aria-label="Profile menu"
        title="Profile menu"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        onClick={() => {
          first.current = 0;
          setOpen(!open);
        }}
        onKeyDown={(event) => {
          if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
          event.preventDefault();
          first.current = event.key === 'ArrowUp' ? 1 : 0;
          setOpen(true);
        }}
      >
        {session.user?.name?.slice(0, 1).toUpperCase() || <UserRound size={17} />}
      </button>
      {open && (
        <div
          id={id}
          role="menu"
          ref={menu}
          aria-label="Profile"
          className="profile-popover"
          onKeyDown={(event) => {
            const items = [...event.currentTarget.querySelectorAll('button')];
            const index = items.indexOf(event.target as HTMLButtonElement);
            const next = navigationIndex(event.key, index, items.length, 'vertical');
            if (next != null) {
              event.preventDefault();
              items[next].focus();
            }
          }}
        >
          <strong>{session.user?.name || 'Staff'}</strong>
          <button
            role="menuitem"
            tabIndex={-1}
            onClick={() => {
              close();
              showSettings();
            }}
          >
            <Settings2 size={17} /> Settings
          </button>
          <button
            role="menuitem"
            tabIndex={-1}
            onClick={() => {
              close();
              logout();
            }}
          >
            <LogOut size={17} /> Log out
          </button>
        </div>
      )}
    </div>
  );
}

const sections = [
  ['Account', UserRound],
  ['Appearance', Monitor],
  ['Accessibility', Accessibility],
  ['Policy', ShieldCheck],
] as const;

export function StaffSettings({
  settings,
  session,
  agent,
  close,
}: {
  settings: Settings;
  session: Session;
  agent?: Agent;
  close: () => void;
}) {
  const [active, setActive] = useState(0);
  const id = useId();
  const current = sections[active][0];
  const { appearance, dark, setDark, contrast, setContrast, large, setLarge, reduced, setReduced } = settings;
  const features = [
    ['High contrast', Contrast, contrast, setContrast],
    ['Larger text', Type, large, setLarge],
    ['Reduce motion', Waves, reduced, setReduced],
  ] as const;
  return (
    <Dialog title="Settings" close={close}>
      <div className="settings-layout">
        <div role="tablist" aria-label="Settings sections" aria-orientation="vertical">
          {sections.map(([label, Icon], index) => (
            <button
              type="button"
              role="tab"
              key={label}
              id={id + '-tab-' + index}
              aria-label={label}
              title={label}
              tabIndex={active === index ? 0 : -1}
              aria-selected={active === index}
              aria-controls={id + '-panel'}
              onClick={() => setActive(index)}
              onKeyDown={(event) => {
                const next = navigationIndex(event.key, index, sections.length, 'vertical');
                if (next == null) return;
                event.preventDefault();
                document.getElementById(id + '-tab-' + next)?.focus();
                setActive(next);
              }}
            >
              <Icon size={17} />
              <span>{label}</span>
            </button>
          ))}
        </div>
        <div role="tabpanel" tabIndex={0} id={id + '-panel'} aria-labelledby={id + '-tab-' + active}>
          <h3>{current}</h3>
          {current === 'Account' && (
            <>
              <dl className="profile-details">
                <div>
                  <dt>Profile</dt>
                  <dd>{session.user?.name || 'Staff'}</dd>
                </div>
                {!__C360_TEST_FIXTURE__ && session.user?.roles.length ? (
                  <div>
                    <dt>Roles</dt>
                    <dd>{session.user.roles.map(humanize).join(', ')}</dd>
                  </div>
                ) : null}
                <div>
                  <dt>Source</dt>
                  <dd>{__C360_TEST_FIXTURE__ ? 'Synthetic data' : 'Banking data'}</dd>
                </div>
                {session.expires_at && !__C360_TEST_FIXTURE__ && (
                  <div>
                    <dt>Session ends</dt>
                    <dd>{new Date(session.expires_at * 1000).toLocaleString()}</dd>
                  </div>
                )}
                {agent && (
                  <div>
                    <dt>Latest specialist</dt>
                    <dd>
                      {agent.name}
                      <small>
                        {agent.model} · {humanize(agent.status)}
                      </small>
                    </dd>
                  </div>
                )}
              </dl>
            </>
          )}
          {current === 'Appearance' && <BackgroundModes {...{ appearance, dark, setDark }} />}
          {current === 'Accessibility' && (
            <div className="preferences">
              {features.map(([label, Icon, value, setValue]) => (
                <label key={label}>
                  <Icon size={17} />
                  {label}
                  <input
                    type="checkbox"
                    checked={value}
                    onChange={(event) => setValue(event.target.checked)}
                  />
                </label>
              ))}
            </div>
          )}
          {current === 'Policy' && <PolicySections />}
        </div>
      </div>
    </Dialog>
  );
}
