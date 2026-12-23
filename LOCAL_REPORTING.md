# Local PostgreSQL reporting

Build: 2026.12.23.5

## What was imported here

The existing PostgreSQL banking_ai database contains 18,140,560 copied rows from 24 Oracle source tables/views. Each source's count was checked against the number streamed from the same read-only Oracle transaction and against PostgreSQL's stored row count. Only columns referenced by the approved reports and profile lookups were exported. Rows were not limited to one customer or reporting date. The database occupies about 3 GB including indexes.

The active generation and source/import timestamps are stored in oracle_reporting.__snapshot. All eight dashboard tabs and customer, account, history, credit evidence, branch and risk lookups use PostgreSQL when REPORTING_BACKEND=postgres. Existing SSO and customer/report authorization still apply.

No customer records, database dump or credentials are included in the application ZIP. This computer already has the imported data. On another computer, the code ZIP alone cannot recreate customer records without an authorized Oracle connection for the initial import, or a separately managed database migration.

## Run and refresh

Run setup_and_run.bat. Setup reuses the existing PostgreSQL volume and snapshot, validates the application build, and starts the application. The sidebar says PostgreSQL snapshot and shows the source snapshot date. Widget reporting dates are distinct from the import timestamp.

For a refresh while the application is running:

```powershell
docker compose exec -T backend uv run --no-sync python -m app.db.import_reporting
```

Or use the launcher:

```powershell
.\setup_and_run.bat -RefreshData
```

Oracle credentials and network/VPN access are needed for import/refresh. Existing local reports do not require Oracle availability. The /api/reporting/status endpoint requires sign-in and reports the active generation, timestamps, source count and copied row count.

## Integrity and refresh behavior

Imports build and index an isolated schema. A failed import discards only its own incomplete staging schema and leaves the previously published snapshot available. Successful refreshes atomically update the active snapshot pointer. Each application request pins a generation, including parallel widget/evidence queries, so a refresh cannot mix old and new source data within that request. Prior data generations are retained; repeated full refreshes therefore require additional disk space. Existing application tables, audit records and vector embeddings are not replaced.

A report-catalog fingerprint detects when a code update requires a compatible data refresh. Redis report and metadata keys include the snapshot generation, avoiding reuse of an older import's cached figures. Query execution uses read-only PostgreSQL transactions and the existing approved report catalog with bound parameters and statement/row limits. Oracle date functions, integer division and percentage literals are translated and tested against Oracle.

## Validation performed

- 24 source row counts matched: 18,140,560 total rows.
- 54/54 approved reports/lookups matched Oracle for a validation customer and reporting date; bank-wide reports were included.
- All eight actual application dashboard routes returned their complete approved widget sets with PostgreSQL sources and no source-query errors while Oracle reporting access was deliberately blocked in the validation process.
- Credit-history, affordability, branch-RM ranking and customer-summary routes were exercised on the imported database.
- A real isolated small-source import and induced failing refresh verified atomic publication, preservation of the previous snapshot and failed-stage cleanup.
- 84 backend tests, the 20,000-query routing regression, the routing/UI/SQL audit, TypeScript/Vite build and Docker builds passed.

## Coverage limits

A local copy cannot add records that are absent from Oracle. Empty transaction, transfer, payment or credit-score feeds remain empty for the affected customers and dates; that does not prove no real-world activity. The import includes the 24 sources used by the application's approved reports, not every unrelated object in the Oracle schema. Newly approved reports may require another import.

Recorded salary and application income are shown with provenance and remain unverified until currency, frequency, freshness and completeness are established. Historical snapshots are not a complete contractual repayment record or an external credit bureau report. Affordability uses demonstration policy and never approves lending automatically.
