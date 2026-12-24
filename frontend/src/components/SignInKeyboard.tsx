import { useState, type KeyboardEvent } from 'react';
import { ArrowBigUp, Delete, KeyboardOff, Shuffle } from 'lucide-react';
import { digits, letters, shuffleDigits, symbols } from '../services/keyInput';
import '../sign-in-keyboard.css';

export type SignInField = 'username' | 'password';

export function SignInKeyboard({
  target,
  select,
  typeKey,
  hide,
}: {
  target: SignInField;
  select: (field: SignInField) => void;
  typeKey: (key: string, focusField: boolean) => void;
  hide: () => void;
}) {
  const [caps, setCaps] = useState(false);
  const [marks, setMarks] = useState(false);
  const [numbers, setNumbers] = useState(digits);
  const [cursor, setCursor] = useState(0);
  const rows = marks ? symbols : [numbers, ...letters];
  const keys = rows.join('');

  // One tab stop for the character grid. Arrow keys move inside it.
  function navigate(event: KeyboardEvent<HTMLDivElement>) {
    if (event.altKey || event.ctrlKey || event.metaKey) return;
    const grid = event.currentTarget;
    const buttons = Array.from(grid.querySelectorAll('button'));
    const index = buttons.indexOf(event.target as HTMLButtonElement);
    if (index < 0) return;
    const offsets = rows.map((_, i) => rows.slice(0, i).join('').length);
    const line = offsets.filter((n) => n <= index).length - 1;
    const col = index - offsets[line];
    let next: number;
    switch (event.key) {
      case 'ArrowRight':
        next = (index + 1) % keys.length;
        break;
      case 'ArrowLeft':
        next = (index + keys.length - 1) % keys.length;
        break;
      case 'ArrowUp':
      case 'ArrowDown': {
        const row = (line + (event.key === 'ArrowUp' ? -1 : 1) + rows.length) % rows.length;
        next = offsets[row] + Math.min(col, rows[row].length - 1);
        break;
      }
      case 'Home':
        next = offsets[line];
        break;
      case 'End':
        next = offsets[line] + rows[line].length - 1;
        break;
      default:
        return;
    }
    event.preventDefault();
    buttons[next].focus();
  }

  return (
    <div className="sign-in-keys" id="sign-in-keys" role="group" aria-label="On-screen keyboard">
      <div className="key-tools">
        {(['username', 'password'] as const).map((name) => (
          <button type="button" key={name} aria-pressed={target === name} onClick={() => select(name)}>
            {name === 'username' ? 'Username' : 'Password'}
          </button>
        ))}
        <button
          type="button"
          aria-label="Shuffle digits"
          title="Shuffle digits"
          aria-pressed={numbers !== digits}
          disabled={marks}
          onClick={() => setNumbers(numbers === digits ? shuffleDigits() : digits)}
        >
          <Shuffle size={16} />
        </button>
        <button type="button" aria-label="Hide keyboard" title="Hide keyboard" onClick={hide}>
          <KeyboardOff size={17} />
        </button>
      </div>
      <div role="toolbar" aria-label="Character keys" onKeyDown={navigate}>
        {rows.map((row, i) => (
          <div className="key-row" key={i}>
            {[...row].map((key) => {
              const value = caps ? key.toUpperCase() : key;
              const index = keys.indexOf(key);
              return (
                <button
                  type="button"
                  key={key}
                  tabIndex={index === cursor ? 0 : -1}
                  onFocus={() => setCursor(index)}
                  onClick={(event) => typeKey(value, event.detail > 0)}
                >
                  {value}
                </button>
              );
            })}
          </div>
        ))}
      </div>
      <div className="key-tools key-actions">
        <button
          type="button"
          aria-label="Caps lock"
          aria-pressed={caps}
          disabled={marks}
          title="Caps lock"
          onClick={() => setCaps(!caps)}
        >
          <ArrowBigUp size={19} />
        </button>
        <button
          type="button"
          aria-label={marks ? 'Letters' : 'Symbols'}
          onClick={() => {
            setMarks(!marks);
            setCursor(0);
          }}
        >
          {marks ? 'ABC' : '#+='}
        </button>
        <button type="button" onClick={(event) => typeKey(' ', event.detail > 0)}>
          Space
        </button>
        <button type="button" onClick={(event) => typeKey('Clear', event.detail > 0)}>
          Clear
        </button>
        <button
          type="button"
          aria-label="Backspace"
          title="Backspace"
          onClick={(event) => typeKey('Backspace', event.detail > 0)}
        >
          <Delete size={18} />
        </button>
      </div>
    </div>
  );
}
