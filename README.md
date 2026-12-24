# Rumango Customer 360

**Staff workstation · 2026.12.24.2 · 24 December 2026**

Customer 360 lets authorised staff ask questions about customers, loans, deposits and branch performance. It runs on a local PostgreSQL reporting copy. Eight specialists select from 46 reports backed by 60 approved queries, including supporting lookups. The reporting copy is read-only to the report user. The assistant cannot write to core banking, execute model-generated SQL or sanction a loan.

## First installation

Read [START-HERE.md](START-HERE.md) before connecting company data. Extract the entire archive. Double-click **setup_and_run.bat** on Windows 11 or **setup_and_run.command** on macOS. Use a local Docker Desktop Linux engine with Compose v2. Keep the extracted folder private.

| When | Launcher option | Result |
| --- | --- | --- |
| Before provisioning | **5** | Check files, Docker and Compose. |
| On an approved staging network | **7** | Prepare services, create staff access and stage the selected models. No Oracle access required. |
| On the bank network | **8** | Check the Oracle connection, approved projections and counts for the 24 configured sources. No snapshot is published. |
| After sign-off | **2** | Copy Oracle into local PostgreSQL, verify and publish. |
| Returning to a verified snapshot | **1** | Open the workspace without contacting company Oracle. |

For PostgreSQL imports see [IMPORT.md](IMPORT.md). A private Linux deployment uses the separate [air-gap instructions](AIRGAP.md). For a laptop with no internet, have IT prepare the software and model artifacts first. This ZIP contains the application, locked dependencies, training corpora and fitted routing weights. It excludes Docker Desktop, registry images, downloaded Qwen and BGE base weights, credentials, snapshots and records.

After installation, open [the local workspace](http://127.0.0.1:3300) on the same computer and sign in. A local file cannot authenticate staff. There is no guest account or built-in practice dataset. The first import must succeed before staff can query the reporting copy. Always check the displayed snapshot date.

## What to try

- In CEO, ask for the cost-to-income ratio. Type **hi**, then **show all widgets in red**. Ask for the year-over-year profit report, then **can u make them yellow now**. Use **change the graphs to line graphs** for existing charts or **change the widgets to line charts** to include compatible tables.
- Try **switch first and third widgets to bar charts**, then **make those lines instead**. A display edit should preserve source figures, filters and dates. Clear the canvas with **remove all widgets**.
- In Customer 360, select an authorised customer and ask **shw acct bal**. Use the selectable account list or **All accounts** where offered. A vague **loan** should prompt for a report. Distinguish amounts paid from future repayment capacity.
- Open **Analysis & evidence** for the report, source, date, descriptive findings, proposed follow-up, specialist, version and available audit reference. Review eligibility, repayment and sensitivity calculations with a qualified employee. The supplied policy is illustrative and requires bank validation.
- Use the profile menu for **Settings** and **Log out**. Past conversations restore their dashboard. Tools includes financial scenarios, operational checks and report checks. See [all 25 features](FEATURES.md) and the [query guide](QUERY_GUIDE.md).

## How the specialists work

Customer 360, RM, CEO, CFO, Head of Business, Marketing, Credit and Agency Banking have separate report catalogs and fitted intent and scope models. The text interpreter handles acronyms, spelling variants, joined words and follow-ups. A ranking step combines word, character, catalog and classifier evidence. The server validates a selected tool and the caller’s access before reading the snapshot. Unsupported scopes require a supported question or an approved new data mapping.

- **Lite** is the laptop default. It uses Qwen 2.5 3B and BGE-M3.
- **Full** uses Qwen 2.5 7B routing, 3B explanations and BGE-M3.
- **Search** uses the bundled models, report grammar, tools and glossary without generative inference.

The eight local Qwen profiles share the selected base weights. The newly fitted models are separate classifiers. The application does not train on staff prompts or customer records. See [models](MODELS.md), [retrieval and training](RETRIEVAL.md) and [banking terminology](BANKING_VALIDATION.md).

## Staff access and private fields

Read [SECURITY.md](SECURITY.md) before deployment. The private workstation separates one-off maintenance privileges from the ongoing web service. Protect the Docker host, secrets, backups, staff history and all imported data.

| Grant | Access |
| --- | --- |
| `bank_reporting` | All bank reporting desks. Customer files require a separate grant. |
| `rm_reporting`, `ceo_reporting`, `cfo_reporting`, `business_reporting`, `marketing_reporting`, `credit_reporting`, `agency_reporting` | Corresponding dashboard tools, independently assignable |
| `analyst` with explicit CIF grants | Only the granted customers |
| `customer_360_all` | All customer files. Restrict to authorised staff. |
| `private_profile` | Additional permission for a separate, purpose-bound profile request. The caller still needs customer access. |

For **Profile**, select a customer and an approved service, identity verification or compliance purpose. The server validates role, CIF, source, date and result identity. A successful private reveal commits an audit event with staff identity, purpose and a pseudonymous customer reference. When the audit store fails, the server withholds the details. Sensitive fields are excluded from the normal profile response. The view hides them after 60 seconds, when the page loses focus and when the profile closes. The private endpoint has no-store headers. This does not prevent a person who can view the information from copying it.

After a workstation installation, the following is an example of provisioning a tightly scoped staff member through an administrator-controlled local terminal. Supply authorised customer references and a password at the prompts. A role change requires a fresh login. Do not send credentials through chat.

```powershell
docker compose -p customer360-laptop --env-file .laptop.local -f compose.laptop.yml run --rm --no-deps --pull never maintenance /app/.venv/bin/python -m app.db.staff create reviewer --role analyst --prompt-cif --role private_profile
```

Treat the entire reporting copy, staff history, audit store and backups as sensitive. History retains authorised customer references and financial results. The service filters known contact and identity fields on save and read. Free text can still contain sensitive information. Do not enter passwords, PINs or identity documents in chat. Revalidate access after upgrades. Review pre-upgrade cache entries, historical storage and backup retention under bank policy. Before any production rollout, independently validate mappings, controls, role grants, TLS, encryption at rest, lending policy, concurrent use and recovery. [Verification](VERIFICATION.md) distinguishes synthetic checks from outstanding on-site work.

## Verification and operations

- [Release notes](RELEASE_NOTES.md) and [test results](VERIFICATION.md) separate observed outcomes from the acceptance work required at the bank.
- [Test design](WORKLOADS.md) explains the earlier 15 million generated combinations, including which checks shared the same report plan.
- [Offline recovery](OFFLINE.md) covers restart and model availability. [Local reporting](LOCAL_REPORTING.md) covers existing installations.

A read-only report can still disclose sensitive information. Use only a bank-approved device and network, a dedicated source login and a reviewed grant list. Reconcile the source mappings, business definitions and reporting dates with data owners before a pilot. A private deployment needs the bank’s own operational security review.

## Moving the source to another computer or Git host

Transfer the complete ZIP or commit the extracted **customer360** directory as one source tree. Keep **.env.example**, **.gitignore**, both **.dockerignore** files, the three model archives, training files and dependency locks. A browser folder upload may skip hidden files. Check the resulting tree on a fresh checkout before you run setup.

Use a clean private branch. Review the diff against the previous tree and remove superseded test-mode launchers and assets if you are updating an old installation. Keep existing bank data, model volumes and local settings separate. Never upload **.laptop.local**, **.env**, a dump, a connection string, a private key, a model volume or customer records. If Git on Windows loses the Mac launcher's executable permission, restore it with `git update-index --chmod=+x setup_and_run.command` after staging the file.
