import { useEffect, useLayoutEffect, useRef, useState, type FormEvent } from 'react';
import { flushSync } from 'react-dom';
import {
  ArrowRight,
  Eye,
  EyeOff,
  Keyboard,
  LockKeyhole,
  UserRound,
} from 'lucide-react';
import wordmark from './assets/rumango-wordmark.png';
import { fetchJson, isStaffSession, type Session } from './services/bankingWorkbenchApi';
import { useAppearance, initialDarkMode } from './components/BackgroundModes';
import { ActivityWave } from './components/LoadingStatus';
import { Welcome } from './components/Welcome';
import { Workbench } from './components/Workbench';
import { SignInKeyboard, type SignInField } from './components/SignInKeyboard';
import { pressKey } from './services/keyInput';
export type { Session } from './services/bankingWorkbenchApi';

// Staff credentials must only travel to this origin, even if an upstream proxy redirects.
const authRequest: RequestInit = {
  mode: 'same-origin',
  credentials: 'same-origin',
  redirect: 'error',
  referrerPolicy: 'origin',
};

function signedOut(): Session {
  return { authenticated: false, auth_enabled: true, mode: 'staff' };
}

function Login({
  onLogin,
  notice,
}: {
  onLogin: (session: Session) => void;
  notice: string;
}) {
  const [dark] = useState(initialDarkMode);
  useAppearance(dark);
  const username = useRef<HTMLInputElement>(null);
  const password = useRef<HTMLInputElement>(null);
  const [keyboard, setKeyboard] = useState(false);
  const [target, setTarget] = useState<SignInField>('username');
  const field = (name: SignInField) => (name === 'password' ? password.current : username.current);

  function selectTarget(name: SignInField) {
    setTarget(name);
    field(name)?.focus({ preventScroll: true });
  }
  function toggleKeyboard() {
    const name = !keyboard && username.current?.value && !password.current?.value ? 'password' : target;
    setShow(false);
    setTarget(name);
    setKeyboard(!keyboard);
    requestAnimationFrame(() => field(name)?.focus({ preventScroll: true }));
  }

  function typeKey(key: string, focusField: boolean) {
    const current = field(target);
    if (!current || busy) return;
    if (focusField) current.focus({ preventScroll: true });
    pressKey(current, key);
  }

  useEffect(() => {
    const html = document.documentElement;
    html.dataset.theme = dark ? 'dark' : 'light';
    return () => {
      delete html.dataset.theme;
    };
  }, [dark]);
  const [busy, setBusy] = useState(false);
  const [show, setShow] = useState(false);
  const [message, setMessage] = useState('');
  const login = useRef<AbortController | null>(null);
  useLayoutEffect(() => () => login.current?.abort(), []);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const controller = new AbortController();
    login.current = controller;
    const data = new FormData(event.currentTarget);
    setShow(false);
    setKeyboard(false);
    setBusy(true);
    setMessage('');
    try {
      const session = await fetchJson<Session>('/auth/login', {
        ...authRequest,
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(20000)]),
        method: 'POST',
        body: JSON.stringify({
          username: String(data.get('username')).trim(),
          password: data.get('password'),
        }),
      });
      if (controller.signal.aborted) return;
      if (!isStaffSession(session) || !session.authenticated) throw new Error('Sign-in failed. Check your credentials.');
      onLogin(session);
    } catch (error) {
      if (controller.signal.aborted) return;
      if (password.current) password.current.value = '';
      // Only show known sign-in messages. Proxy and upstream errors can contain private data.
      const invalid = 'Invalid staff username or password.';
      const throttled = 'Too many sign-in attempts. Try again later.';
      setMessage(
        error instanceof Error && [invalid, throttled].includes(error.message)
          ? error.message
          : 'Unable to sign in. Try again or contact your administrator.',
      );
      requestAnimationFrame(() => password.current?.focus());
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="login">
      <section className={keyboard ? 'access-panel keys-open' : 'access-panel'} aria-labelledby="product">
        <Welcome />
        <form
          className="access-body"
          method="post"
          onSubmit={submit}
          aria-labelledby="sign-in-heading"
          aria-busy={busy}
          onKeyDown={(event) => {
            if (keyboard && event.key === 'Escape') {
              event.preventDefault();
              toggleKeyboard();
            }
          }}
        >
          <div className="sign-in-title">
            <h2 id="sign-in-heading">Staff sign in</h2>
            <button
              type="button"
              className="key-toggle"
              aria-label="On-screen keyboard"
              title="On-screen keyboard"
              aria-expanded={keyboard}
              aria-controls={keyboard ? 'sign-in-keys' : undefined}
              disabled={busy}
              onClick={toggleKeyboard}
            >
              <Keyboard size={20} aria-hidden="true" />
            </button>
          </div>
          <label htmlFor="username">Username</label>
          <div className="staff-field" data-editing={keyboard && target === 'username'}>
            <UserRound aria-hidden="true" />
            <input
              ref={username}
              inputMode={keyboard ? 'none' : undefined}
              onFocus={() => setTarget('username')}
              autoComplete="username"
              id="username"
              name="username"
              autoCapitalize="none"
              spellCheck={false}
              required
              maxLength={80}
              readOnly={busy}
            />
          </div>
          <label htmlFor="password">Password</label>
          <div className="staff-field password" data-editing={keyboard && target === 'password'}>
            <LockKeyhole aria-hidden="true" />
            <input
              ref={password}
              inputMode={keyboard ? 'none' : undefined}
              onFocus={() => setTarget('password')}
              autoComplete="current-password"
              autoCapitalize="none"
              spellCheck={false}
              id="password"
              name="password"
              type={show ? 'text' : 'password'}
              required
              maxLength={256}
              readOnly={busy}
            />
            <button
              type="button"
              aria-label={show ? 'Hide password' : 'Show password'}
              disabled={busy}
              onClick={() => setShow(!show)}
            >
              {show ? <EyeOff /> : <Eye />}
            </button>
          </div>
          {keyboard && (
            <SignInKeyboard target={target} select={selectTarget} typeKey={typeKey} hide={toggleKeyboard} />
          )}
          {(message || notice) && (
            <p role="alert" className="error">
              {message || notice}
            </p>
          )}
          <button className="primary" type="submit" disabled={busy}>
            {busy ? (
              <>
                Signing in… <ActivityWave />
              </>
            ) : (
              <>
                Sign in <ArrowRight size={18} />
              </>
            )}
          </button>
        </form>
        <span className="visually-hidden" role="status">{busy && 'Signing in…'}</span>
      </section>
    </main>
  );
}

// Store one boolean, never a token or staff identifier. An interrupted sign-out
// must not re-open the prior workspace on reload or in a second tab.
const logoutKey = 'customer360.logoutPending';
function logoutPending(update?: boolean) {
  try {
    if (update === true) localStorage.setItem(logoutKey, '1');
    else if (update === false) localStorage.removeItem(logoutKey);
    return localStorage.getItem(logoutKey) === '1';
  } catch {
    // A browser can deny storage. Still lock the current window in memory.
    return false;
  }
}

export default function App() {
  const [session, setSession] = useState<Session | null>(null);
  const [notice, setNotice] = useState('');
  const [attempt, setAttempt] = useState(0);
  const [lock, setLock] = useState<'sending' | 'retry' | null>(() =>
    logoutPending() ? 'retry' : null,
  );
  const channel = useRef<BroadcastChannel | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    const expire = () => {
      controller.abort();
      setSession(signedOut);
      setNotice('Your session ended. Please sign in again.');
    };
    const otherTab = (ending: boolean) => {
      expire();
      setLock(ending ? 'retry' : null);
    };
    const storage = (event: StorageEvent) => {
      if (event.key === logoutKey) otherTab(event.newValue === '1');
    };
    // Remove bank data before the browser freezes a page. A restored page
    // must load the current grants and session again, even before its timeout.
    const suspend = (event: PageTransitionEvent) => {
      if (!event.persisted) return;
      controller.abort();
      flushSync(() => {
        setSession(null);
        setNotice('');
      });
    };
    const restore = (event: PageTransitionEvent) => {
      if (!event.persisted) return;
      suspend(event);
      setAttempt((value) => value + 1);
    };
    window.addEventListener('session-expired', expire);
    window.addEventListener('pagehide', suspend);
    window.addEventListener('pageshow', restore);
    window.addEventListener('storage', storage);
    if ('BroadcastChannel' in window) {
      channel.current = new BroadcastChannel('customer360-session');
      channel.current.onmessage = (event) => otherTab(event.data === 'ending');
    }
    if (logoutPending()) setLock('retry');
    else
      fetchJson<Session>('/auth/me', { ...authRequest, signal: controller.signal })
        .then((data) => {
          if (!controller.signal.aborted) {
            if (!isStaffSession(data)) throw new Error('A verified staff sign-in service is required.');
            setSession(data);
          }
        })
        .catch(() => {
          if (!controller.signal.aborted) setNotice('Unable to reach the sign-in service. Please try again.');
        });
    return () => {
      controller.abort();
      channel.current?.close();
      channel.current = null;
      window.removeEventListener('session-expired', expire);
      window.removeEventListener('pagehide', suspend);
      window.removeEventListener('pageshow', restore);
      window.removeEventListener('storage', storage);
    };
  }, [attempt]);

  async function signOut() {
    const request = { ...authRequest, method: 'POST', body: '{}' };
    setSession(signedOut);
    setNotice('');
    setLock('sending');
    logoutPending(true);
    channel.current?.postMessage('ending');
    try {
      const reply = await fetchJson<{ logged_out: boolean }>('/auth/logout', request);
      if (reply?.logged_out !== true) throw new Error();
    } catch {
      setLock('retry');
      return;
    }
    logoutPending(false);
    channel.current?.postMessage('ended');
    setLock(null);
    if (!session) setAttempt((value) => value + 1);
  }

  useEffect(() => {
    if (!session?.expires_at) return;
    const absolute = session.expires_at;
    let deadline = Math.min(absolute, session.idle_expires_at ?? absolute);
    let timer: ReturnType<typeof setTimeout>;
    const check = () => {
      clearTimeout(timer);
      const remaining = deadline * 1000 - Date.now();
      if (remaining <= 0) window.dispatchEvent(new Event('session-expired'));
      else timer = setTimeout(check, remaining);
    };
    // Only the server can extend a session. Ignore out-of-order response headers.
    const extend = (event: Event) => {
      const until = (event as CustomEvent<number>).detail;
      if (Number.isSafeInteger(until) && until > deadline) {
        deadline = Math.min(absolute, until);
        check();
      }
    };
    check();
    window.addEventListener('session-idle-until', extend);
    document.addEventListener('visibilitychange', check);
    return () => {
      clearTimeout(timer);
      window.removeEventListener('session-idle-until', extend);
      document.removeEventListener('visibilitychange', check);
    };
  }, [session]);

  if (lock)
    return (
      <main className="boot" role="status">
        <img src={wordmark} alt="Rumango" />
        {lock === 'sending' ? (
          <>
            <ActivityWave />
            <span className="visually-hidden">Signing out</span>
          </>
        ) : (
          <>
            <p>Sign-out is unconfirmed. Keep this device locked until you can retry.</p>
            <button className="primary" onClick={() => void signOut()}>
              Retry sign-out
            </button>
          </>
        )}
      </main>
    );
  if (!session)
    return (
      <main className="boot" role="status">
        <img src={wordmark} alt="Rumango" />
        {notice || (
          <>
            <ActivityWave />
            <span className="visually-hidden">Opening workspace</span>
          </>
        )}
        {notice && (
          <button
            className="primary"
            onClick={() => {
              setNotice('');
              setAttempt(attempt + 1);
            }}
          >
            Retry
          </button>
        )}
      </main>
    );
  if (!session.authenticated)
    return (
      <Login
        notice={notice}
        onLogin={(next) => {
          channel.current?.postMessage('changed');
          setNotice('');
          setSession(next);
        }}
      />
    );
  return <Workbench session={session} onLogout={signOut} />;
}
