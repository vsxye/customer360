# Release 2026.12.23.5 - local PostgreSQL reporting

The running application on this computer now reads the existing local PostgreSQL reporting snapshot. The code ZIP excludes customer data and credentials, as requested. Other computers must import from their authorized Oracle connection or receive a separately managed database copy. See LOCAL_REPORTING.md and QUERY_GUIDE.md.

## Changed

- Imported all rows of the 24 source tables/views needed by the approved reports: 18,140,560 rows, counted and validated.
- All eight tabs, customer/account resolution, summaries, credit evidence, history, branch names and NBS risk lookups now use local reporting by default.
- Added read-only report translation, explicit snapshot labels/timestamps, generation-aware caching, request pinning, atomic refresh publication, prior-generation retention and catalog-compatibility checks.
- Setup reuses compatible snapshots, imports when missing, and supports -RefreshData. Persistent volumes and unrelated Compose projects are preserved.
- Preserved the one-hour authenticated-session cap, manual assistant closure, credit assessment widget, RM branch leaderboard and detailed source-grounded analysis.
- Both legacy and current graph imports now use one maintained routing implementation.

## Verification

84 backend tests passed. All 54 approved reports/lookups matched Oracle in the comparison run. Every dashboard route was exercised against PostgreSQL with Oracle reporting deliberately unavailable; all returned their approved widgets without source-query errors. Source counts, failed-refresh preservation, cache namespaces, model-unavailable routing, access control, the 20,000-query routing regression, lint, frontend build and Docker builds were checked.

## Limits

Source-data gaps remain gaps. The current credit policy is demonstrative; recorded income is not automatically verified monthly income, and no autonomous loan approval is made. Refreshes retain prior data generations, so disk usage grows until an administrator removes obsolete generations. Full interactive browser regression and installation on the other computer were not run. The existing chart chunk-size warning remains. Changes are published on the codex/reporting-and-synthetic-demo branch of vsxye/customer360.

## Synthetic offline database

Added an isolated demo_reporting schema with 24 compatible reporting tables, 13 linked domain tables and snapshot metadata. Five fictional customer scenarios cover affordability, policy breach, missing income, high burden and arrears. Includes a synthetic SQL restore file, seeder and verifier; all 54 approved queries return demo results. Backend suite now contains 86 passing tests. The banking UI is not yet connected to the demo schema; authentication and chat redesign remain planned.
