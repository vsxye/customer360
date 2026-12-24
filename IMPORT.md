# Importing the bank’s reporting data

**Release 2026.12.24.2 · Oracle or PostgreSQL into local PostgreSQL**

Use this guide after [workstation preparation](START-HERE.md). For a shared Linux installation, use the [server refresh command](AIRGAP.md). Copy only data approved for this device and purpose. The reporting projection includes sensitive customer fields. Protect the Docker disk, exports, host backups and saved conversations accordingly.

## Confirm the source

The importer expects **24 approved relations**, comprising 15 Oracle tables and 9 views. The [column inventory](backend/app/data/oracle_schema_snapshot.json) lists the expected names and types. An export must contain the required reporting objects and columns. The count of tables alone cannot establish compatibility.

Ask the data owner to confirm the source schema, permissions, reporting period, currencies and counts by relation. Because views can repeat source rows, reconcile the total volume copied separately from the number of distinct customers.

**Use an exact count only when reconciled.** If “18.1 million” is a rounded estimate, omit the expected-row option. If the source owner confirms exactly 18,100,000 rows across the 24 relations at the snapshot being read, append `-ExpectedRows 18100000` on Windows or `--expected-rows 18100000` on macOS. A mismatch stops publication. This setting never truncates the import.

Ensure capacity for the existing generation, a new full copy, indexes, transaction logs, temporary sorts and backups. A dump needs its own storage and a temporary restored database as well. Check both the physical disk and Docker's disk allocation. Row count alone cannot predict transfer time or required disk space.

## Oracle on the company network

1. Use the authorised service address and a read-only account with `SELECT` on the approved objects and visibility of their columns through `ALL_TAB_COLUMNS`. Specify the actual owner if the objects belong to another schema. The importer looks up the owner and object names directly.
2. Confirm the Docker reader can resolve and reach Oracle through the approved VPN or network. Coordinate the check with the DBA because counting every view can load the source. Arrange a read window long enough for the full transaction.
3. Select **8**. At the private prompts enter the DSN, usually `host:port/service_name`, then the read-only username, password and optional schema owner. Press Enter for the current schema. Ordinary owner names are normalised to uppercase.
4. Check the source counts and projection result. The reader opens a read-only Oracle transaction, validates the approved reports against empty staging tables in local PostgreSQL and rolls back the staging work. This checks connectivity and schema compatibility without copying customer rows. It cannot establish that every value will convert or that the full transfer will fit.
5. Select **2** when ready to copy. Re-enter the credentials. The reader repeats the checks and streams the approved columns in batches within the same read-only source transaction. Keep the network and computer available until publication and startup complete.

The reader discards its credentials on exit. The normal workstation API connects to local PostgreSQL. The [legacy Windows stack](LOCAL_REPORTING.md) has different credential handling.

| Operation | Windows PowerShell | macOS Terminal |
| --- | --- | --- |
| Check | `.\setup_and_run.bat -Source OracleCheck` | `./setup_and_run.command --source OracleCheck` |
| Copy | `.\setup_and_run.bat -Source Oracle` | `./setup_and_run.command --source Oracle` |
| Set an approved owner | `-SourceSchema REPORT_OWNER` | `--source-schema REPORT_OWNER` |

The owner can also be entered privately. Omit the offline flag for both Oracle operations, including when the bank network has no internet.

## Existing PostgreSQL database

Choose **3** or run `.\setup_and_run.bat -Source PostgreSQL` on Windows or `./setup_and_run.command --source PostgreSQL` on macOS. Enter the source DSN only at the hidden prompt. For a PostgreSQL service running directly on the same Docker Desktop machine, `host.docker.internal` addresses the host from the reader. Follow the bank's connection, certificate and transport requirements.

The reader uses a repeatable-read, read-only source transaction. It rejects a source that would silently filter rows through row-level security. It prefers an existing bank snapshot marker in `oracle_reporting.__snapshot`. Otherwise, automatic discovery needs a single complete, accessible schema. Use the source schema option above if multiple schemas match.

Check leading zeros in text identifiers, exact decimal or integer amounts, and date or wall-clock timestamp fields. Resolve ambiguous case variants and incompatible types before transfer. The owner can supply compatible views for a differently named schema. Extra columns are excluded.

## Trusted PostgreSQL dump on Windows

Choose **4** and provide the file path at the prompt. The launcher accepts a single-database PostgreSQL archive or a plain `.sql` or `.sql.gz` file. Archive extensions include `.dump`, `.backup`, `.tar`, `.pgdump` and `.bak`. The actual file must be compatible with PostgreSQL 17. Oracle Data Pump files require a separate Oracle restore.

A restore can execute SQL from the dump. Confirm its provenance and check required extensions and owner dependencies before proceeding. A custom archive without ownership or grant dependencies is the simplest option. Use a path without commas or line breaks. The launcher mounts the file read-only, restores to a temporary database on an isolated network and passes the approved columns to the PostgreSQL reader. It stops the temporary service afterward. The original file remains on disk.

For macOS, have the database owner restore the approved dump on a compatible PostgreSQL server and use **3**.

## Publication and reconciliation

A refresh stops the web services before copying. PostgreSQL stages the new generation in a single transaction. The importer compares per-relation counts, builds indexes and statistics, validates the approved query projections and publishes the new generation atomically. A matching PostgreSQL export may reuse the existing generation. Older generations can remain on disk. Retire them only through the bank's approved retention process.

After the import, the launcher checks the snapshot and database grants before starting the web services. In an authenticated session, `GET /api/reporting/status` reports the active generation, row total and available dates.

- **Source time** records the source snapshot. For PostgreSQL, the reader uses the source marker or infers a time from the latest dated observation. Windows supports `-AsOf YYYY-MM-DD` for a PostgreSQL source or dump with a verified date. Oracle captures its own timestamp.
- **Import time** records local publication.
- **Reporting date** uses the most recent shared midnight observation across balance and loan feeds when both provide dates. If one feed has dates, its latest midnight observation is used. If a common date is unavailable, confirm coverage with the data owner before using the displayed date.

Before accepting the import, compare customer and account mappings, representative balances, repayments, branch totals and currencies with approved source reports for the same day. Verify an allowed customer and a denied one. Inspect report limits and filters before interpreting totals. Saved answers retain their earlier figures until refreshed. See [offline recovery](OFFLINE.md) if a check or publication fails.
