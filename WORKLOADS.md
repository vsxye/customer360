# How the synthetic request tests work

These are historical tests of earlier builds. The [verification record](VERIFICATION.md) separates current checks from those workloads. New runs require a controlled test machine and sufficient storage.

## What each number measures

| Phase | Full texts | Planner evaluations | Coverage |
| --- | ---: | ---: | --- |
| Initial run | 1,000,000 | 1,000,000 | Ten categories of 100,000 including 100,000 actions that must be refused |
| Combinations | 14,000,000 | 1,400,000 | 14,000 wordings × 100 dates × 10 fictional identifiers |
| Total, excluding repeat runs | 15,000,000 | 2,400,000 | The first million uses 2021–2025 and no generated identifier suffix. The second phase uses 2023 dates with labelled references. |

These figures measure structured combinations. A different reporting date or complete reference creates a distinct user request. The templates share vocabulary and wording. Real staff can ask questions outside this distribution. Scores here cannot estimate real-world accuracy, risk of a wrong financial decision, concurrency or live system throughput.

### First million

The seeded generator excludes normalized duplicates and training prompts. Requests cover direct lookup, shorthand, alternative wording, cross-desk handoffs, two reports, previous-report context, credit intent, ambiguous numbers, visual controls and read-only boundaries. The evaluation checks specialist trace and version, validation, report IDs and intent. The label for a blocked action requires no report or visual action. An ambiguous reference requires a clarification with choices. A visual-control prompt requires an action. Test the exact rendering separately.

The first routing pass and revised scope pass are preserved. The revised pass recomputes all initially failed cases, all questions handled by the new scope path and a deterministic control sample. It carries forward the rest. The last 84 misses are reviewed individually during the integrity check. No second full million was run. Results after tuning describe known questions. The repeat counts do not increase the 15 million total.

### Combinations and tab context

For each full text the test constructs a request, parses the literal date, prepares the turn and verifies the exact labelled CIF, RM ID or branch code. It checks positive and negative access with synthetic in-memory staff identities and exercises the customer grant when a CIF is present. The graph receives one clean prompt per date and wording. A group may share the plan only after equality of the clean prompt, board, previous context and expected binding is checked. The comparison is in the test harness. The application never uses this grouping to share actual customer data.

The 14 families consist of eight desk-specific groups, handoffs, paired reports, controls, credit and repayment review, follow-ups and prohibited writes. The separate optional 30-million tab workload was cancelled before it began. The completed workload covers all eight desks. The browser and API checks cover the interactive edit, cancellation and continuation.

These large runs use the offline **Search** profile. They exclude generation, HTTP, SQL execution, row filtering, account ownership verification against a real ledger and transaction posting. A branch-code parsing success does not mean a specific report supports branch filtering. Separate authenticated PostgreSQL, browser, inference and access tests cover selected paths. This release includes no customer self-service account or capability to change bank records.

## Earlier wording challenge

Two separate evaluators received only report titles and dashboard assignments. They wrote one formal and one abbreviated question for each of 47 report placements. The exposure report appears on two desks, giving 46 unique report IDs. The first result was 61 exact reports, 15 clarifications, 16 other reports and 2 requests with no selected report. After correcting scope, coordination and abbreviation rules, all 94 matched on repeat. This last figure describes known examples.

The 14-million run uses its original frozen planner. The update check compares the old and revised scope resolver on every prepared question, replays every changed plan with all its identifiers and retains the original records for comparison. The report-position, reference and period helpers run in the API and portable preview. The large standalone planner tests do not exercise these API helpers. See `tests/test_query_focus.py`, `tests/test_demo_postgres.py` and `scripts/verify_preview.py` for coverage.

## Reproduce on a test workstation

Use a clean source checkout, a disposable environment and the package lock. From the backend directory, activate the project environment and set the following variables. New local runs use separate directories to protect the evidence. The evidence folders are `million-staff`, `million-final`, `matrix-release` and `matrix-revision`. An example in Windows PowerShell follows.

```powershell
uv sync --locked
$env:AGENT_LLM_ENABLED="false"
$env:LLM_NARRATE_ENABLED="false"
$env:AUTH_ENABLED="true"
$env:PYTHONHASHSEED="42"
uv run python -m scripts.verify_million --out ..\..\repeat --workers 4
uv run python -m scripts.verify_staff_matrix matrix --out ..\..\matrix-local --workers 4
```

For a quick check add `--count 1000` to a fresh million run or `--stems 10 --days 2 --scopes 3` to the matrix command. Exact reproduction requires the same code, model versions, Python dependencies and default sizes. Use a fresh output directory. Only use `--resume` with a matching interrupted million run. Each matrix batch is written atomically and validated before reuse. A change in the source digest or workload definition requires a new directory.

The historical run logs are separate from the staff installer. Running a new matrix produces new evidence for the current code and weight versions. A short check can detect a regression in the sampled requests but cannot establish performance at production concurrency.

## Current language checks

Use the command in [RETRIEVAL.md](RETRIEVAL.md) to compare ranked candidates and complete validated plans. A correct ranking can still lead to a clarification or a different plan. The first pass on newly written prompts is recorded separately from results after fixes.

Keep all test work separate from the real bank service. The offline language checks require no account, customer data or Oracle credentials.
