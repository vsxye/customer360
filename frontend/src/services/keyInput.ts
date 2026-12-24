// No input text is kept here. Both the physical keyboard and the on-screen
// keyboard edit the native form controls used by the browser's autofill.
export const digits = '1234567890';
export const letters = ['qwertyuiop', 'asdfghjkl', 'zxcvbnm'];
export const symbols = ['!@#$%^&*', '()-_+=~`', '[]{}|\\:;', '\'",.<>/?'];

export function shuffleDigits() {
  const keys = [...digits];
  const samples = crypto.getRandomValues(new Uint32Array(keys.length));
  for (let i = keys.length - 1; i > 0; i--) {
    const next = samples[i] % (i + 1);
    [keys[i], keys[next]] = [keys[next], keys[i]];
  }
  return keys.join('');
}

function previousCharacter(value: string, position: number) {
  const prefix = value.slice(0, position);
  if (typeof Intl.Segmenter === 'function') {
    const parts = new Intl.Segmenter(undefined, { granularity: 'grapheme' }).segment(prefix);
    return parts.containing(position - 1)?.index ?? 0;
  }
  return position - ([...prefix].at(-1)?.length ?? 0);
}

export function pressKey(field: HTMLInputElement, key: string) {
  if (field.disabled || field.readOnly) return;
  const { value, selectionStart, selectionEnd, maxLength } = field;
  if (selectionStart === null || selectionEnd === null) return;
  let start = selectionStart;
  let end = selectionEnd;
  let insert = key;
  if (key === 'Clear') {
    start = 0;
    end = value.length;
    insert = '';
  } else if (key === 'Backspace') {
    if (start === end) start = previousCharacter(value, start);
    insert = '';
  }
  if (!insert && start === end) return;
  if (maxLength >= 0 && value.length - (end - start) + insert.length > maxLength) return;
  field.setRangeText(insert, start, end, 'end');
  field.dispatchEvent(new Event('input', { bubbles: true }));
}
