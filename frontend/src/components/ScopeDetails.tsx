import { useEffect, useState } from 'react';
import { Check, WalletCards } from 'lucide-react';
import { fetchJson, type Choice, type Context } from '../services/bankingWorkbenchApi';
import { eligibleAccounts, type Turn } from '../services/workspace';
import { Dialog } from './Dialog';
import { LoadingStatus } from './LoadingStatus';

type LinkedAccount = {
  account_id: string;
  masked_account: string;
  product: string;
  currency: string;
  status: string;
  kind: string;
};
type Resolved = { demo: boolean; verified: boolean; cust_no: string; accounts: LinkedAccount[] };
type AccountProps = {
  context: Context;
  date: string;
  active?: Turn;
  choose: (choice: Choice) => void;
};

export function AccountPicker({ close, ...props }: AccountProps & { close: () => void }) {
  return (
    <Dialog title="Linked accounts" close={close}>
      <p>
        {__C360_TEST_FIXTURE__ && 'Synthetic Demo Data · '}CIF {props.context.cif} · {props.date}
      </p>
      <AccountOptions {...props} dialog />
    </Dialog>
  );
}

export function AccountOptions({
  context,
  date,
  active,
  choose,
  dialog,
}: AccountProps & { dialog?: boolean }) {
  const [options, setOptions] = useState<LinkedAccount[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const ctrl = new AbortController();
    setOptions(null);
    setFailed(false);
    fetchJson<Resolved>('/context/resolve', {
      signal: ctrl.signal,
      method: 'POST',
      body: JSON.stringify({
        id_type: 'cif', identifier: context.cif, as_of_date: date,
        ...(__C360_TEST_FIXTURE__ ? { demo: true } : {}),
      }),
    })
      .then((record) => {
        if (ctrl.signal.aborted) return;
        if (
          !record.verified ||
          record.demo !== __C360_TEST_FIXTURE__ ||
          record.cust_no !== context.cif ||
          !Array.isArray(record.accounts)
        ) {
          setFailed(true);
          return;
        }
        setOptions(record.accounts);
      })
      .catch(() => {
        if (!ctrl.signal.aborted) setFailed(true);
      });
    return () => ctrl.abort();
  }, [context.cif, date, attempt]);

  const { all, accounts } = eligibleAccounts(options ?? [], active);
  const select = (account_id: string, label: string, fallback: string) => {
    const option = active?.choices?.find((choice) => choice.account_id === account_id);
    choose({ label, account_id, prompt: option?.prompt || fallback, metric_id: option?.metric_id });
  };
  return (
    <div className={dialog ? 'catalog' : 'account-choices'} role="group" aria-label="Linked account choices">
      {failed ? (
        <>
          <small role="alert">Could not verify linked accounts.</small>
          <button onClick={() => setAttempt((n) => n + 1)}>Retry</button>
        </>
      ) : !options ? (
        <LoadingStatus label="Checking accounts…" />
      ) : (
        <>
          {all && (
            <button onClick={() => select('', 'All Customer Accounts', 'Show all customer accounts')}>
              <WalletCards /> All Customer Accounts{!context.account_id && <Check />}
            </button>
          )}
          {accounts.map((account, i) => {
            const masked = /^••••[\w-]{0,4}$/.test(account.masked_account)
              ? account.masked_account
              : 'Account ' + (i + 1);
            const description = [account.product, account.currency, account.status]
              .filter(Boolean)
              .join(' · ');
            const label = [masked, description].filter(Boolean).join(' · ');
            const prompt = account.kind === 'loan' ? 'Show loan position' : 'Show accounts and balances';
            return (
              <button key={account.account_id} onClick={() => select(account.account_id, label, prompt)}>
                <WalletCards />
                <span>
                  {masked}
                  <small>{description}</small>
                </span>
                {context.account_id === account.account_id && <Check />}
              </button>
            );
          })}
          {!all && !accounts.length && <small>No eligible accounts on this date.</small>}
        </>
      )}
    </div>
  );
}
