# Current reporting setup - build 2026.12.23.5

The application now uses a local PostgreSQL copy of the relevant Oracle reporting sources by default. See [LOCAL_REPORTING.md](LOCAL_REPORTING.md) for import, refresh, coverage and portability details. The supplied ZIP contains code only, as requested; customer data remains in the existing local PostgreSQL database.

Run `setup_and_run.bat` from this folder. Setup preserves data volumes, uses an existing compatible snapshot, and imports from the configured Oracle connection if the snapshot is missing or needs a catalog refresh. Use `setup_and_run.bat -RefreshData` for an explicit refresh. The sidebar should show **Build 2026.12.23.5** and **PostgreSQL snapshot**.

The earlier Oracle-specific instructions below apply to the upstream Oracle connection used for imports, or to explicit `REPORTING_BACKEND=oracle` mode. Report commands and the query guide otherwise remain the same.

# Customer 360 — AI Banking Intelligence Suite

A full-stack banking workbench with a pannable canvas, free-size widgets, live Oracle reports, LangGraph orchestration, Qwen, BGE-M3 with pgvector, Redis, Keycloak SSO, and Apache ECharts.

Custom views filter and rank approved query results. Try “Show top 3 deposit inflows as a custom horizontal bar chart with a gradient from navy, teal, amber and #ab3798.” To filter, add conditions such as `where branch is "Head Office" and currency = MWK` to a report that includes both fields. The assistant distinguishes an unavailable field from a valid filter with zero matching rows.

Live report answers show what the Oracle data says, what to check next, and how the evidence supports that step. Offer reviews compare recorded balances, risk, holdings, and servicing indicators before shortlisting a banker-reviewed discussion. Growth reviews use onboarding, deposits, retention, and profitability to propose a measured pilot. Try “What could we offer this customer based on their balances and risk score?” or “How can AI help us grow the bank?”

Production requires SSO and a deployment-specific Flask session key. Configure a Keycloak `allowed_cifs` list for each restricted identity, or authorize bank-wide customer access with the `customer_360_all` role. Assign `bank_reporting` to identities entitled to bank-wide and relationship-manager reports. The local development profile continues to support authenticated unrestricted lookups when the identity has no customer entitlement claim.

`backend/scripts/verify_banking_curriculum.py` runs the offline 100,000-case application regression suite. `backend/scripts/verify_live_e2e.py` runs against the local HTTP stack with Oracle and Redis connected. Use an approved test identity and fixture through `BANKING_SMOKE_USER`, `BANKING_SMOKE_PASSWORD`, and `BANKING_SMOKE_CIF`. The standard live suite runs 100,000 cases. Add `--custom-only` for 50,000 additional custom-view cases, including alternate measures, three simultaneous filters, unsupported requests, valid empty results, and gradients.

The QLoRA pipeline accepts `--examples-per-stage 10000` for ten synthetic router-training stages. For 150,000 training examples, continue that adapter with `--continuation-corpus --examples-per-stage 5000` for a disjoint custom-view pass across the same ten stages. Both passes checkpoint during training and write held-out routing and refusal reports before any deployment decision. The training data uses approved metric names and synthetic requests.

The updated Compose stack persists Keycloak in the `keycloak_data` volume. When upgrading an existing stack that kept its realm in the container filesystem, stop Keycloak and back up its H2 data before recreating the container. Transfer the backup into the new volume and verify sign-in before removing the backup.

## Key Features

- **Infinite Bento Canvas & Account Gate**: Safe lookup by CIF or Account Number (customer names alone are rejected). On `Customer 360`, opens to the compact **Account Details** card alongside the monochrome **Customer Profile** panel (Deposits vs Loans bar, KPI strip, color-coded **Risk rating** 3-bar meter with honest `No bureau score` provenance when Oracle has no numeric score — or `0–850` gauge when present — and 3-column Relationship / Contact / Identity grid with Mask/Reveal PII). Bank-wide and RM tabs hide the single-customer profile card. Generated widgets can be dragged, resized continuously, panned infinitely, zoomed, and filtered without losing filter focus on zero matches.
- **Fast, Grounded Multi-Turn Assistant**: Returns verified live Oracle answers directly in milliseconds (`LLM_NARRATE_ENABLED=false` by default, with Redis caching for snapshots, branch names, and risk ratings, plus `45 s` Ollama circuit breakers and instant banking-concept / AI-decision answers). Natural customer-attribute questions (`whats his tenure`, `whats his credit score`, `whats his risk rating`, `is his KYC verified?`, `who is his RM?`, `how many accounts/products`, `is he delinquent?`, `whats his net worth?`) query live Oracle `CUSTOMER_PROFILE` / `CUSTOMER_PROFILE_FCUBS` and related reports while keeping raw contact/ID fields out of chat and out of the LLM.
- **43 Approved Read-Only Reports Across 8 Scoped Tabs**: Clean scope separation across `Customer 360`, `RM` (including bank-wide `rm-all-performance` comparing all active Relationship Managers, noting `'Retail'` is the pooled retail bucket), `CEO`, `CFO`, `Head of Business`, `Marketing` (including `mkt-dormant-by-branch`), `Credit`, and `Branches & Inflows` (including `agb-inflow-by-account-currency`). Model-written SQL execution is disabled; custom views safely filter and rank approved Oracle datasets (`between`, `!=`, `excluding`, multi-condition thresholds, and custom ranking measures).
- **Natural Gradients, Descriptive/Prescriptive Analysis & Human Decision Boundary**: Supports RGB/RGBA/HSL/HSLA/HEX, named colors, 20 presets (`sunset`, `ocean`, `aurora`, `viridis`, etc.), directions (`horizontal`, `vertical`, `diagonal`), and up to 16 ordered gradient stops, alongside chart types (`bar`, `horizontal-bar`, `line`, `stacked-bar`, `combo`, `donut`, `table`), labels, legend, gridlines, sorting, top-N limits, and series filtering. Adds grounded descriptive analysis (range, median, mean, top-1/top-3 share, period delta) and prescriptive next checks while keeping approvals and credit decisions strictly with authorized reviewers.
- **Unified 2-Card Executive UI & Accessibility**: Dual light/dark silk-wave frosted-glass design with `SF Pro Display`, floating auto-sliding sidebars, a unified slide-down topbar, and matching 2-card draggable layouts across all 8 dashboards (`Customer 360`, `RM`, `CEO`, `CFO`, `Head Of Business`, `Marketing`, `Credit`, and `Branches & Inflows`). Includes inline visual widget row filtering, High Contrast, Larger Text, Reduce Motion, Privacy/Terms/Cookies modals, and keyboard navigation.
- **Date-Conditioned Assistant Queries**: Supports natural reporting dates and ranges (`YYYY-MM-DD`, `DD/MM/YYYY`, `Dec 2025`, `Q1..Q4 YYYY`, `between`, `since`/`after`, `before`, `on`, `last N days`, `YTD`) across SQL binds and row-level date filtering.

## Quick Setup (Windows — Recommended)

### Double-click `setup_and_run.bat`

The launcher opens one workbench page at `http://localhost:3000`, or port `3001` if needed. It checks Docker, starts or installs Docker Desktop when needed, and builds the frontend and backend from the project lockfiles (automatically falling back to `DOCKER_BUILDKIT=0` for OneDrive-synced frontend assets). It starts Postgres with pgvector, Redis and Keycloak, uses a running local Ollama or starts the Ollama container, and downloads missing configured models. It applies Alembic migrations and seeds the BGE-M3 report catalog before verifying the workbench through its API.

Enter the approved read-only Oracle credentials and DBeaver DSN for live reports. Setup stores them in the local environment file. Press Enter at the username prompt to use demo mode on an unconfigured machine.

On first setup, Windows may ask for administrator approval to install or update WSL 2. Docker Desktop may also prompt for initial setup. If Windows requests a restart, restart and double-click the same launcher again. [Docker Desktop for Windows](https://docs.docker.com/desktop/setup/install/windows-install/)

For a custom `FRONTEND_PORT`, register the matching localhost callback and web origin in the Keycloak client before signing in.

Flags:
```powershell
.\setup_and_run.bat -CheckOnly   # Check Docker and Compose prerequisites
.\setup_and_run.bat -Update      # Refresh declared container images and catalog embeddings
.\setup_and_run.bat -Local       # Run Vite on :5173 with the same Docker backend
.\setup_and_run.bat -SkipPrompt  # Use the existing Oracle configuration
.\setup_and_run.bat -NoBrowser   # Complete setup and health checks without opening a tab
.\setup_and_run.bat -DockerOllama # Run the models inside Docker
```

Docker Ollama is reachable from the backend at `ollama:11434`. The Windows Ollama application can run alongside it. To use the container with manual Compose commands, set `LLM_BASE_URL=http://ollama:11434/v1` and `EMBEDDING_BASE_URL=http://ollama:11434/api/embed` in the root `.env` and start the `ai` profile. Use `docker compose exec ollama ollama list` to inspect the container's models.

The optional executable also uses the same setup script. Compile it locally from the project directory.
```powershell
C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe /target:exe /out:Customer360Setup.exe launcher\Customer360Setup.cs
```

### Option 2: Manual Setup (`uv` or `pip` + `requirements.txt`)

1. Copy `.env.example` to `backend/.env` and configure `ORACLE_USER`, `ORACLE_PASSWORD`, and `ORACLE_DSN` (never commit `.env`).
2. Start infrastructure:
   ```powershell
   docker compose up -d postgres redis keycloak
   ```
3. Install backend dependencies (choose `uv` **or** `pip` with `requirements.txt`):
   ```powershell
   cd backend
   uv sync
   # OR using pip:
   python -m venv .venv
   .\.venv\Scripts\activate
   pip install -r requirements.txt
   ```
4. Pull Ollama models (on host):
   ```powershell
   ollama pull qwen2.5:3b
   ollama pull qwen2.5:7b
   ollama pull bge-m3:latest
   ```
5. Migrate database and seed pgvector catalog:
   ```powershell
   uv run alembic upgrade head
   uv run python -m app.db.seed_catalog
   ```
6. Run backend (`:8001`) and frontend (`:5173`):
   ```powershell
   # Terminal 1 (from backend/)
   uv run python -m app.main

   # Terminal 2 (from frontend/)
   npm install
   npm run dev
   ```
   Open `http://localhost:5173`. Set `AUTH_ENABLED=true` in `backend/.env` to enforce Keycloak SSO, or click **Open demo** for synthetic preview data.

### Option 3: Full Docker Compose
```powershell
docker compose up -d --build --wait
docker compose exec -T backend uv run --no-sync alembic upgrade head
docker compose exec -T backend uv run --no-sync python -m app.db.seed_catalog
```
Docker serves the single workbench URL at **http://localhost:3000** (Nginx proxies `/api/*` to the Waitress backend on internal `127.0.0.1:8002`), with Keycloak `26.8.4` on `http://localhost:8082` (persisted in the `keycloak_data` volume), Postgres + pgvector on `127.0.0.1:5433`, and Redis on `127.0.0.1:6379`.

## Team / Manager Access & First-Time Sign-In

1. **Get the repository**: Clone or download ZIP from `https://github.com/vsxye/customer360` (if private, invite the team member under **Settings → Collaborators** — never share GitHub passwords).
2. **Run setup**. Double-click `setup_and_run.bat` and wait for the single workbench page to open.
3. **Oracle live database credentials**:
   - **Never commit Oracle credentials to git.** Share `ORACLE_USER`, `ORACLE_PASSWORD`, and `ORACLE_DSN` securely out-of-band (or use a dedicated read-only account) and enter them into local `backend\.env`.
   - Requires network/VPN access to the Oracle host (`192.168.0.24:1521/OASDV`). Without Oracle access, click **Open demo** on the lookup page to explore with synthetic data.
4. **Keycloak SSO sign-in (local per machine)**:
   - Keycloak runs inside each machine's own Docker container, so users created on one laptop do not exist on another.
   - Open `http://localhost:8082/admin` and sign in with the local bootstrap credentials (`admin` / `admin` unless changed in `.env`).
   - Switch the top-left realm dropdown from **master** to **`banking`**.
   - Go to **Users → Add user** → enter a username/email → **Create**.
   - Open **Credentials → Set password** → toggle **Temporary** **OFF** → **Save**.
   - Open **Role mapping → Assign role** → switch **`Filter by clients`** to **`Filter by realm roles`** → select **`analyst`** (or `executive` / `rm` / `admin`) → **Assign**.
   - Return to the workbench opened by setup and click **Sign in** with that account.
   - *(Local dev option)* Set `AUTH_ENABLED=false` in local `backend\.env` and re-run `setup_and_run.bat` to bypass SSO during local testing.

## Testing & Verification

```powershell
cd backend
uv run ruff check app alembic tests scripts
uv run python -m pytest -q
uv run python -m scripts.audit_false_positives
uv run python -m scripts.verify_20k_queries
uv run python scripts/verify_banking_curriculum.py
```


The application will become a conversation-first banking assistant that helps staff ask questions naturally, establish the correct business context, retrieve verified database results and create dashboards through conversation. It will support all eight business tabs while clearly separating retrieved facts, calculations, suggested review steps and missing information. The following is the finalized implementation plan; implementation of these revised requirements has not started.

Authentication and staff access

Keycloak will be replaced with application-managed staff authentication. The replacement will provide a bank-branded username/password login page, staff accounts and roles in PostgreSQL, password hashing through an established library, server-side sessions, a one-hour maximum session duration, logout and login rate limiting. Backend authorization will remain mandatory. An explicit authorized bank staff role can access all customers, while other roles can retain narrower permissions. Existing Keycloak storage will be preserved until replacement authentication is verified, and staff credentials will be provisioned separately because existing passwords cannot be assumed transferable.

Initial workspace and dashboard navigation

After login, staff will see a blank workspace with conversation history on the left and a centered ChatGPT-style conversation area. A pill-shaped dashboard selector immediately to the right of the logo will show the active tab. Staff can switch among Customer 360, RM, CEO, CFO, Head of Business, Marketing, Credit and Branch/Agency without first entering a CIF.

Staff can immediately ask general questions, explore available capabilities and retrieve authorized portfolio-level metrics. Questions such as “What can I ask?”, “Which metrics are available?” or “Show NPL by branch” will not require customer selection. The assistant will request a CIF, account, RM ID, branch, period or ranking measure only when the requested answer needs it. Available metrics and suggestions will come from the validated report catalog and schema.

Centered chat and transition to the dashboard

Ordinary questions, explanations and analysis will remain in the centered conversation. Submitting a question alone will not open a sidebar or create a widget. Requests to create or display a report, table, chart or widget will activate the canvas and move the conversation into a chat sidebar. Loading skeletons will appear in the planned grid positions, then be replaced by results, informative empty-data states or retryable errors.

Presentation intent will be interpreted contextually: “show me why” can remain conversational, while “show monthly repayments as a chart” activates the canvas. Inline tables may remain in chat; explicit requests for table widgets activate the dashboard. Staff can return to centered conversation without losing widgets, and the chat sidebar closes only manually.

Closed-sidebar conversational pill

When staff close the chat sidebar, a compact conversational pill will appear within the available workspace, containing an expanding text box, Send button and Open Conversation control. In an empty workspace it will be centrally positioned; when widgets exist, it will sit near the bottom center to avoid obscuring results. The text box will grow vertically up to a sensible maximum height, then scroll internally.

Submitting from this pill will keep the chat sidebar closed until staff manually reopen it. Processing status and answers can expand within the same pill, with a Minimize control to return to the compact composer. Long answers will use a bounded, scrollable area. Visual requests will create canvas widgets without reopening the sidebar. Draft text and complete exchanges will be preserved when moving between the pill and full conversation. Enter will send, Shift+Enter will insert a new line, and controls will have accessible labels and keyboard behavior.

Responsive grid and widget behavior

The canvas will use an automatic responsive grid. It will recalculate available space when either sidebar opens or closes, the window changes size, or widgets are added, removed or resized. Opening a sidebar will reflow widgets into fewer columns; closing it will expand the grid. Widget content, order and compatible sizes will be preserved.

Skeletons will reserve their intended positions to reduce movement when results arrive. Charts and tables will resize inside their cards without overlap, and layout changes will not unnecessarily refetch data or reset context. Manual rearrangement and resizing will use grid positions rather than fixed screen coordinates, with a Reset Layout action. Small screens will use drawers and a single-column canvas. Readable contrast, keyboard access and reduced-motion preferences will be supported.

Schema-backed customer and account context

A central context resolver will track the dashboard, customer CIF, selected account, RM or branch, reporting period, currency, reports, filters and presentation preferences. A visible context strip will show the active scope so staff understand which records an answer covers.

CIFs and account numbers entered in chat will be validated against PostgreSQL. An account number will resolve to its customer. A CIF with multiple linked accounts will produce selectable options showing masked account number, product, currency and recorded status, plus All Customer Accounts. Account-specific questions will use the chosen account, while customer-wide questions will explicitly identify their broader scope. Clearly customer-wide requests will not require unnecessary individual account selection.

Introducing another customer will require confirmation before replacing an active customer context. Cancelling preserves the current workspace; confirming establishes the new context and clears incompatible results. Pending requests will be cancelled or invalidated so delayed responses cannot overwrite a newly selected customer or conversation.

Context focus across business tabs

Customer 360 will support customer, account and loan focus. RM will validate an RM ID and offer an RM overview or linked customers, followed by supported customer drill-downs. The existing RM logic, which infers a manager from the selected customer’s RELATIONSHIP_MNGR, will be replaced with a validated RM-ID resolution flow.

Branch/Agency will support branch, business scope, channel, currency and period. Credit will support portfolio, branch, segment, customer, loan and facility focus, keeping affordability, arrears, exposure, repayment history and bureau information distinct. Marketing will support segment, branch, product and clearly defined customer/account populations. CEO, CFO and Head of Business will default to bank-wide scope and offer supported financial and business drill-downs.

Compatible context, such as reporting period, can carry between tabs visibly. Customer context must not accidentally restrict bank-wide reports. Cross-tab questions will offer contextual navigation, such as opening a selected customer in Customer 360. Confirmation is required before replacing an active customer context.

Schema validation and intelligent follow-up questions

Before relying on relationships, validate identifier uniqueness, duplicate reference rows, CIF-to-account mappings, RM ID/name consistency, branch meanings, facility joins, reporting-date coverage, currency definitions and status codes. The schema contains useful candidate fields for these scopes, but matching names alone will not prove a valid relationship. OBIAS/OBIE terminology and its available relationships must be clarified during discovery.

The assistant will distinguish customer home branch from account-booking and transaction branch, account currency from local-currency reporting amounts, outstanding principal from monthly obligations, historical snapshots from payment events, and recorded income from verified monthly income. It will reuse established context and ask the smallest useful follow-up question, preferably through selectable options.

Data availability will guide those questions. The assistant will check which accounts, products, periods and reports contain records for the selected context. If a period is empty, it will explain the gap and offer available periods without silently changing the date. Multiple currencies will be presented separately unless an approved conversion basis exists.

Natural-language understanding and reranking

Query execution will follow a structured flow: understand the request, resolve context, retrieve candidate reports, rerank, validate fields and scope, execute, verify and present. The planner will extract banking intent, identifiers, measures, dimensions, dates, filters, comparisons, ranking criteria, limits, output preferences and styling actions.

Banking synonyms, abbreviations, typo tolerance, grammatical variants, semantic retrieval and context-aware reranking will reduce reliance on fixed phrases. Reports will be ranked using their definitions, available fields, supported dimensions and conversation context. Known commands will retain deterministic routes when the model is unavailable. Ambiguous requests such as “best performing RM” must identify the measure or ask for clarification. Unsupported requests will explain the missing capability rather than substitute an unrelated report.

Filtering, styling and output formats

The assistant will support compound requests combining retrieval, filters and presentation, such as “show dormant MWK accounts in this branch, sort by balance and make the table green.” Supported operations will include text, numeric and date filters, multiple conditions, exclusions, grouping, sorting, top/bottom rankings and period comparisons. Follow-up instructions will modify the relevant previous result. Filters will be applied in the database where practical, and unsupported conditions will never be silently ignored.

Styling commands will distinguish dashboard background, all widgets, individual widgets and chart-series options. Formatting changes will preserve underlying data and context. Singular numeric answers will use a compact table containing metric, value, unit, scope and reporting date. Larger results will respect requested formats, identify row limits and incomplete coverage, and keep long tables scrollable inside their cards.

Analysis and conversation persistence

Descriptive analysis will explain the actual figures, valid comparisons, changes, units, currencies, scope and missing values. Prescriptive analysis will connect suggested review steps to returned evidence without inventing causes, policies, thresholds or lending conclusions. Empty results, unavailable sources and failed queries will have distinct states, and reporting dates will remain separate from snapshot import timestamps.

Each saved conversation will belong to the authenticated staff identity and retain messages, dashboard tab, validated context, filters, widget configuration, layout and snapshot references. Staff can create, rename, search, reopen and delete conversations, with confirmation for deletion. Selecting a conversation will switch the dashboard pill to its saved tab and restore the workspace. Conversations with widgets reopen in canvas mode; those without widgets reopen in centered-chat mode. Access and identifiers will be revalidated, while saved results retain their timestamps and offer an explicit refresh action.

Offline demo and home-development approach

A separate synthetic PostgreSQL environment will support development and testing at home without access to the banking database. Work will begin with one complete, representative use case, rather than one isolated metric. For example, a loan-affordability use case will include related customers, multiple accounts, income, expenses, internal and external obligations, loan terms, schedules and repayment records. It will use the same relevant schema structures, identifiers, relationships, data types and application interfaces as the banking reporting environment.

That first use case will include complete, missing-data, multiple-account, overdue-payment, invalid-input, stressed and policy-breach scenarios. It will test context resolution, follow-up questions, query interpretation, filtering, calculations, tables, widgets and context switching. A versioned set of questions and expected results will guide improvements to synonyms, routing, prompts, reranking and report selection. Model fine-tuning will be considered separately only if a suitable training and evaluation dataset justifies it; one use case cannot establish accuracy across every banking domain.

The demo will then expand to cover all eight tabs through a dedicated demo_reporting schema containing synthetic customer, account, loan, transaction, income, repayment, RM, branch and product fixtures. Fictional credit scores will include provider, scale and assessment date. Setup will seed the fixtures, and an authorized Reset Demo Data action will restore them. Demo conversations, contexts and widgets will remain separate from banking workspaces, and every demo result will be labeled Synthetic Demo Data. Demo records must never replace missing banking records.

Standard demo reports and calculations will work without Oracle or internet access. Broader natural-language interpretation offline will require an installed and running local model. When banking connectivity becomes available, the same interfaces will be validated against authorized real data for schema compatibility, business meaning, coverage, permissions and performance. Semantic-accuracy testing and large-volume performance testing will remain separate: increasing row counts does not automatically improve model accuracy.

PostgreSQL integrity and delivery

The application will preserve the existing PostgreSQL reporting foundation: approved parameterized read-only retrieval, isolated Oracle imports, row-count validation, atomic publication, request-level generation pinning, explicit timestamps and generation-aware caching. Failed refreshes must preserve the previously published snapshot. Additional context fields or sources will be added through the controlled import process after their relationships are validated. Customer data will remain in PostgreSQL and outside the application code ZIP, as requested.

Implementation will proceed through schema/context validation, authentication replacement, centered conversation and canvas transitions, context selection, responsive layout, query understanding and compound actions, saved conversations, progressive offline demo fixtures, and final validation. Release testing will cover routing across all tabs, permissions, account selection, confirmed customer switching, stale responses, sidebar reflow, filtering, styling, tables, history restoration, offline operation, model outages and database failure states. The final delivery will include the updated application ZIP, setup instructions, refresh guidance and a reproducible demo query checklist.

Planning only; no revised-plan implementation has started. Missing source data remains an explicit gap, demo results do not prove production accuracy, and the assistant will not approve loans automatically.

## Notes

- No credentials or `.env` files are stored in git.
- The launcher runs Python and psycopg inside the Linux backend container. The optional `-Local` switch uses host Node.js only for Vite.
- `backend/scripts/discover_core_schema.py` refreshes the read-only Oracle schema metadata snapshot (`backend/app/data/oracle_schema_snapshot.json`).
