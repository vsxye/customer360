// Show only statements that apply to this workspace. The offline file has
// neither a staff session nor a server-side conversation store.
export function PolicySections() {
  return (
    <div className="policy-sections">
      <section>
        <h4>Data and privacy</h4>
        <p>
          {__C360_TEST_FIXTURE__
            ? 'Use synthetic records only. Keep customer information out of demo questions.'
            : 'Only access records authorized for your role. Follow your bank’s confidentiality and retention rules.'}
        </p>
        <p>
          {__C360_TEST_FIXTURE__
            ? 'Conversation history stays in this tab and clears on reload.'
            : 'Saved conversations can include questions, identifiers and reports. Enter only what you need.'}
        </p>
      </section>
      <section>
        <h4>Terms of use</h4>
        <p>
          Check the source, reporting date and scope before using an answer. Credit and risk assessments are
          advisory. Lending decisions require an authorized reviewer.
        </p>
      </section>
      <section>
        <h4>Cookies and storage</h4>
        <p>
          {__C360_TEST_FIXTURE__
            ? 'This preview has no staff session.'
            : 'A session cookie keeps you signed in. Log out before leaving a shared device.'}{' '}
          Appearance preferences are saved in this browser when storage is available.
        </p>
      </section>
    </div>
  );
}
