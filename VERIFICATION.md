# What was verified

**Customer 360 staff release 2026.12.24.2 · 24 December 2026**

This record covers offline tests and a local PostgreSQL environment containing generated records. No employee login, customer record, company Oracle server or company network was used. The release contains no preloaded reporting database. Use the acceptance section before a pilot.

## Can staff get the right report?

A report ranked first is a candidate. An exact plan requires the expected desk and version, a successful validation trace, the correct set of report IDs and the correct credit intent. An HTTP check additionally verifies the staff session, report source, selected date, version and audit reference. A grouped custom result is checked against its original metric even when the presentation ID changes.

| Question set | First exact plans | After corrections | What it tests |
| --- | ---: | ---: | --- |
| Desk regressions | 54/96 on the earlier source | 96/96 | Broken English, joined words, ambiguity and scope |
| Independently written questions | 68/94 | 94/94 | Two per report placement, withheld until the first evaluation |
| Later staff-style questions | 25/40 | 40/40 | Five per desk, with qualifiers, currencies and mixed phrasing |
| Catalog-only wording challenge | 57/94 | 94/94 | Two additional authors wrote questions from the report list. The original retriever ranked 83 first. |
| Unsupported scopes | Seven of eight initially selected a related report | 8/8 ask for clarification | Missing denominators, alternate loan definitions, external scores and reporting limits |

The improved scores are **regressions after tuning**. They cannot predict accuracy on questions from the bank. The authors of the 40-question set were familiar with the project. No exact normalised prompt from these 324 supported requests appears in the checked training files. Shared wording, meanings and similar templates still exist. See [retrieval and training](RETRIEVAL.md) for separate model-level results.

The 94-question run exposed routing from an RM portfolio into an individual customer file. A historical repayment question incorrectly triggered an affordability assessment. The later set exposed a false branch filter and unsafe substitutions such as substituting fee totals for fees per employee. These cases now have dedicated checks. The final signed-in replay caught two more problems after planning. A native status split was being aggregated twice and a request in MWK was rejected even though the approved branch profit query already filters for MWK. The corrected implementation preserves native breakdowns and rejects other currencies for that report. A separate regression checked loan position together with repayment trend. Staff need both the balance and payments, even when only one clause names the loan. Six new cases exercise this combination. Filters and entitlements remain separate from language interpretation.

## Release checks

| Check | Result |
| --- | --- |
| Fitted models | Eight intent and eight scope classifiers. 1,360 scope candidates were evaluated in 170 rounds over 41.9 minutes. A repeat training run reproduced the intent artifact byte for byte. |
| Development backend | 959 tests passed. PostgreSQL-enabled core suite, including both approved groupings and compound questions. The launcher suites were run separately. |
| Extracted backend | 623 tests passed. This final run excludes platform launchers. An earlier extraction included the launchers and passed all 647 tests before the final reporting fixes. |
| Staff web app | 100 tests passed. A fresh npm install from the local cache produced an identical production build across the two source trees. |
| Signed-in service | 600/600 distinct requests, including 10 denials, 589 committed audit references and three further private-field checks. This service run used the local Search profile. |
| Signed-in language checks | All 324 supported requests selected and returned the expected report. All eight unsupported requests asked for clarification without a dataset. Checked 332 distinct redacted audit references against a disposable 25,000-row, 24-source PostgreSQL copy. |
| Chart and display parser | 108,754 labelled operations agreed with their generated labels. Checked independently from visual rendering. |
| Browser replay | Chromium passed staff login, the selectable one/all account prompt, follow-up replay, private-purpose verification, blur masking, credit handoff, sign-out and the CEO case below. The browser run matched 22 independent redacted audit references. |
| Frame samples | Headless Chromium averaged 32.3 frame callbacks per second while switching desks and 57.5 while waiting. The respective slowest intervals were 266.7 ms and 66.7 ms. The report picker opened and closed five times. The 50 FPS target was missed during desk changes. Test on the target laptop with its normal display settings. |
| Language and ranking | 155/155 standard language probes, 724 added phrases without mismatches. The active-desk hybrid ranked 123/123 existing probes and 47/47 paraphrase probes first. |
| Local Qwen | One unseen request per desk produced 8/8 expected choices on the local 7B profiles. The expected ID was withheld from the question. This small routing test did not execute the reports. |
| Full model integration | Verified the local 3B explanation model, all 46 BGE-M3 vectors in PostgreSQL and eight Qwen specialist startup probes. The 7B router alone selected the expected ID on 8/8 multi-choice title probes. All eight signed-in Full-profile report checks passed with source, version and audit checks. These clear requests can take deterministic routes. After freezing the classifier files, a second signed-in run confirmed all eight final specialist versions, report choices and audit links. It repeated the vector check. |
| Launchers | PowerShell and Bash tests used command doubles for unavailable host capabilities. Six Compose configurations were rendered. Actual Docker Desktop, native Windows 11, Safari and the bank network still require acceptance. |
| Package | Reviewed build allowlists, dependency locks, model decompression, private-mode defaults, common secret patterns and excluded local state. See SHA256SUMS in the archive for per-file integrity checks. |

### How to reproduce the original CEO issue

1. Choose CEO with a permitted login and populated reporting date. Confirm the overview loads. Ask for the cost-to-income ratio, then say **hi**. The greeting should not discard the previous result.
2. Ask **show all widgets in red**, request the year-over-year P&L report and ask **sure, can u make them yellow now**. Inspect both the table accent and the painted series. Graph-only commands should leave the table alone.
3. Ask **change the graphs to line graphs** and then **change the widgets to line charts**. In the tested four-report layout three existing charts changed first. The second command enabled the fourth eligible result.
4. Ask **switch first and third widgets to bar charts**, **make those lines instead**, then **do not change the graphs to bars**. The last request should preserve the display. Compare values and dates with the starting results.

### Evidence for a staff review

Open **Analysis & evidence**. Check the reporting date and snapshot, desk, selected report, registered tool, scope, data source, row coverage, calculation and stated limits. A staff analyst should compare the amount with the bank’s reconciled report for the same date and currency. A recommendation is a proposed check. Only the bank’s decision process can approve credit.

Match the audit reference to the server-side dashboard audit record. A saved chat or an edited report is not independent proof. In the access tests private details required the appropriate grant and purpose. The browser hid the private view on blur. Never store screenshots containing private values alongside release evidence.

## Earlier scale checks

On a previous build a local PostgreSQL copy exercise transferred **18,100,000 generated rows** from 24 sources in 447 seconds and populated all 60 approved queries. It did not measure Oracle network throughput or the performance of a particular office laptop.

The earlier Search workload covered **15,000,000 distinct generated request combinations**, with 2,400,000 planner evaluations before repeats. The first million reached 999,916 matching plans after corrections. The following 14 million combinations reused 1,400,000 plans for ten scopes each. These figures do not count individual Qwen calls or SQL executions. This revision uses focused reruns. The scale exercise was not repeated. See [the workload method](WORKLOADS.md).

## Acceptance at the bank

- Have the DBA approve the 15 tables and nine views, the column permissions, reporting cutoffs and the read window. Use **8** before **2**. Compare row counts, control totals, data types, currencies and dates. Do not treat a rounded estimate as an exact expected count.
- Withhold fresh questions from bank staff across all eight desks. Score correct answers, safe clarifications and potentially misleading answers separately. Test cross-customer requests with both allowed and denied staff.
- Confirm rules with credit, risk and compliance. Test stress calculations and counterexamples. An internal NPL measure cannot certify a regulatory NPA ratio. Validate policy thresholds independently.
- Build in the approved environment, scan dependency locks and images, verify backups and restore, block external egress, monitor audit retention and confirm local model operation after a disconnected restart.
- Measure actual import time, concurrency, memory, chart responsiveness and latency on target hardware. Verify private HTTPS and identity controls for shared access. Apply the [security checklist](SECURITY.md). These checks provide no certification of bank production readiness.
