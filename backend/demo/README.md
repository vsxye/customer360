# Synthetic offline banking database

Created in the existing PostgreSQL banking_ai database under demo_reporting only. No banking records or Oracle connection are used by the generator. The banking application's active oracle_reporting snapshot has not been changed.

There are 24 report-compatible source tables, 13 linked domain/fixture tables, and one synthetic snapshot metadata table. All 54 approved reports return results across the demo scenarios. The five customers cover affordable borrowing, a policy breach, missing income, high debt burden, and arrears requiring review. An affordability pass never means loan approval. Scores and their provider are fictional.

## Seed and verify

From the project root, build the backend image containing the seeder, then run:

```powershell
docker compose run --rm --no-deps -T backend uv run --no-sync python -m app.db.seed_demo --verify
```

If this Docker project is named customer360, add -p customer360 after docker compose when running from a different folder. The seed command refuses to replace an existing demo schema unless --reset is supplied. Reset replaces only demo_reporting, transactionally. Use --verify-only to run checks without modifying data. PostgreSQL and the installed Python dependencies are required; Oracle and internet access are not required after installation.

## Restore the portable SQL

The included demo_reporting.sql contains synthetic data only. On a PostgreSQL database where demo_reporting does not already exist:

```powershell
psql -v ON_ERROR_STOP=1 --single-transaction -d banking_ai -f demo_reporting.sql
```

The SQL dump is schema-qualified and contains no Oracle banking data, passwords or staff login credentials.

## Test customers

| CIF | Primary account | Scenario |
|---|---|---|
| DEMO-CIF-001 | DEMO-AC-001-01 | Complete case, three accounts, affordable scenario |
| DEMO-CIF-002 | DEMO-AC-002-01 | FOIR policy breach |
| DEMO-CIF-003 | DEMO-AC-003-01 | Missing income, unknown overdue days |
| DEMO-CIF-004 | DEMO-AC-004-01 | High debt burden, dormant account |
| DEMO-CIF-005 | DEMO-AC-005-01 | Overdue loan, four unpaid schedules, frozen account |

Use reporting date 2025-12-31. Branches are D01/D02/D03, RMs are DEMO-RM-01/02, and segments include Retail/HNI/CIB. Customer 001 has MWK savings, USD current and MWK term-deposit accounts. Historical deposit snapshots include earlier years and monthly 2025 records. Ledger transactions, channels, transfers, payments, facilities, GL income/costs and NIM inputs populate all eight report groups.

## Example SQL

```sql
SELECT * FROM demo_reporting.demo_customers;
SELECT * FROM demo_reporting.demo_accounts WHERE cif = 'DEMO-CIF-001';
SELECT * FROM demo_reporting.demo_scenarios;
SELECT * FROM demo_reporting.demo_scores;
SELECT * FROM demo_reporting.demo_schedules WHERE status = 'OVERDUE';
```

The compatibility tables retain the existing report column names; domain tables have primary/foreign keys for context testing. Demo income verification is explicitly synthetic. The current bank UI is not switched to this schema: the planned demo workspace, new authentication and conversational UI are separate work. Use the SQL tables and offline verifier for now; do not expect demo CIFs to resolve in the banking workspace.
