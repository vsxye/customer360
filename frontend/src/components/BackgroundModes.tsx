import { useLayoutEffect, useState } from 'react';
import { Check, Layers, Moon, RotateCcw, Square, Sun } from 'lucide-react';
import '../backgrounds.css';

const backgrounds = [
  ['silk', 'Silk wave'],
  ['ribbon', 'Liquid ribbon'],
  ['crest', 'Cobalt tide'],
  ['amber', 'Copper dusk'],
  ['dune', 'Minimal ridge'],
  ['plain', 'Plain'],
] as const;
type Backdrop = (typeof backgrounds)[number][0];
type Preferences = { dark: boolean; glass: boolean; backdrop: Backdrop };
const key = 'customer360.appearance.v1';

function readPreferences(): Preferences {
  const defaults: Preferences = {
    dark: false,
    glass: !window.matchMedia('(prefers-reduced-transparency: reduce)').matches,
    backdrop: 'silk',
  };
  try {
    const saved = JSON.parse(localStorage.getItem(key) ?? 'null');
    if (saved)
      return {
        dark: saved.dark === true,
        glass: typeof saved.glass === 'boolean' ? saved.glass : defaults.glass,
        backdrop: backgrounds.find(([id]) => id === saved.backdrop)?.[0] ?? defaults.backdrop,
      };
  } catch {
    // Some browsers deny storage for offline files and private tabs.
  }
  return defaults;
}

export function initialDarkMode() {
  return readPreferences().dark;
}

// Keep the wallpaper mounted while settings are closed and on the sign-in screen.
export function useAppearance(dark: boolean) {
  const [{ glass, backdrop }, setAppearance] = useState(() => {
    const { glass, backdrop } = readPreferences();
    return { glass, backdrop };
  });
  const [temporary, setTemporary] = useState(false);
  useLayoutEffect(() => {
    const html = document.documentElement;
    html.dataset.surface = glass ? 'glass' : 'solid';
    html.dataset.backdrop = backdrop;
    try {
      // Only local appearance preferences. User and workspace data never enter this record.
      localStorage.setItem(key, JSON.stringify({ dark, glass, backdrop }));
      setTemporary(false);
    } catch {
      setTemporary(true);
    }
    return () => {
      delete html.dataset.surface;
      delete html.dataset.backdrop;
    };
  }, [dark, glass, backdrop]);

  return { glass, backdrop, setAppearance, temporary };
}

export function BackgroundModes({
  dark,
  setDark,
  appearance,
}: {
  dark: boolean;
  setDark: (value: boolean) => void;
  appearance: ReturnType<typeof useAppearance>;
}) {
  const { glass, backdrop, setAppearance, temporary } = appearance;
  return (
    <div className="appearance-settings">
      <fieldset>
        <legend>Theme</legend>
        <div className="appearance-switch">
          <button type="button" aria-pressed={!dark} onClick={() => setDark(false)}>
            <Sun /> Light
          </button>
          <button type="button" aria-pressed={dark} onClick={() => setDark(true)}>
            <Moon /> Dark
          </button>
        </div>
      </fieldset>
      <fieldset>
        <legend>Panels</legend>
        <div className="appearance-switch">
          <button type="button" aria-pressed={glass} onClick={() => setAppearance({ glass: true, backdrop })}>
            <Layers /> Glass
          </button>
          <button
            type="button"
            aria-pressed={!glass}
            onClick={() => setAppearance({ glass: false, backdrop })}
          >
            <Square /> Solid
          </button>
        </div>
      </fieldset>
      <fieldset>
        <legend>Background</legend>
        <div className="backdrop-picker">
          {backgrounds.map(([id, label]) => (
            <button
              type="button"
              key={id}
              aria-pressed={backdrop === id}
              onClick={() => setAppearance({ glass, backdrop: id })}
            >
              <span aria-hidden="true" className={'backdrop-thumb ' + id}>
                {backdrop === id && <Check />}
              </span>
              {label}
            </button>
          ))}
        </div>
      </fieldset>
      {temporary && <small>Browser storage is unavailable. These settings apply to this session.</small>}
      <footer>
        <button
          type="button"
          onClick={() => {
            setDark(false);
            setAppearance({
              glass: !window.matchMedia('(prefers-reduced-transparency: reduce)').matches,
              backdrop: 'silk',
            });
          }}
        >
          <RotateCcw size={14} /> Restore defaults
        </button>
      </footer>
    </div>
  );
}
