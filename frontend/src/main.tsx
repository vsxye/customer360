import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import './styles.css';
import App from './App';

// Fade scrollbars in while any container scrolls and back out when idle.
const scrollTimers = new WeakMap<Element, number>();
document.addEventListener(
  'scroll',
  (event) => {
    const raw = event.target;
    const el = raw === document || raw === window ? document.documentElement : raw;
    if (!(el instanceof Element) || el.classList.contains('dashboard-rail')) return;
    if (!el.classList.contains('ios-scroll')) el.classList.add('ios-scroll');
    el.setAttribute('data-scrolling', 'true');
    const prev = scrollTimers.get(el);
    if (prev !== undefined) window.clearTimeout(prev);
    scrollTimers.set(
      el,
      window.setTimeout(() => {
        el.removeAttribute('data-scrolling');
        scrollTimers.delete(el);
      }, 900),
    );
  },
  { capture: true, passive: true },
);

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>
);
