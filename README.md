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
- **Monochrome Design & Accessibility**: Pure neutral light/dark monochrome defaults, High Contrast, Larger Text, Reduce Motion, Privacy/Terms/Cookies modals, and keyboard navigation.

## Quick Setup (Windows — Recommended)

### Option 1: Single Setup & Launcher (`setup_and_run.bat` — Recommended)
Double-click **`setup_and_run.bat`** (runs **`setup_and_run.ps1`** — transparent, AV-safe, no unsigned binary blocking). It automatically chooses the best mode:
- **When Docker Desktop is running (default):** Runs the **entire stack in Docker** (`postgres` `:5433`, `redis` `:6379`, `keycloak` `:8082`, `backend` `:8002`, `frontend` `:3000` or `:3001` if `:3000` is occupied by Open WebUI) — zero host Python, `psycopg`, Node.js, or `npm` required (immune to Windows Application Control DLL blocks and outdated Node versions). Prompts for Oracle credentials if blank in `backend\.env`, runs Alembic + pgvector seed inside Docker, prints `/api/health`, and opens the browser.
- **When Docker Desktop is stopped (or with `-Local`):** Runs local Python (`:8001`) + Vite (`:5173`), checks prerequisites (`Python 3.11+`, `uv`, `Node.js 18+`, `Ollama`), and offers optional `winget` installation.

Flags:
```powershell
.\setup_and_run.bat -CheckOnly   # Verify prerequisites only
.\setup_and_run.bat -Local       # Force local Python (:8001) + Vite (:5173) dev mode
.\setup_and_run.bat -SkipPrompt  # Skip interactive Oracle credential prompt
```

Optional `.exe` source is included at `launcher\Customer360Setup.cs` if you want to compile and code-sign a binary locally:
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
2. **Run setup**: Double-click **`setup_and_run.bat`** (the single setup file). When Docker Desktop is running, it builds and starts the entire stack in Docker (`postgres` `:5433`, `redis` `:6379`, `keycloak` `26.8.4` on `:8082`, Waitress `backend` `:8002`, and `frontend` on **http://localhost:3000** — or `:3001` only if another app occupies `:3000`) with zero host Python, `psycopg`, or Node.js required. It creates `backend\.env`, prompts for Oracle credentials if blank, checks Ollama models (`qwen2.5:3b`, `qwen2.5:7b`, `bge-m3:latest`), runs Alembic + pgvector seed (`43 × 1024-dim` BGE-M3 embeddings), prints `/api/health`, and opens the browser. *(Pass `-Local` if you want local Python `:8001` + Vite `:5173`.)*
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
   - Return to `http://localhost:3000` and click **Sign in** with that account.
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

## Notes

- No credentials or `.env` files are stored in git.
- **Windows Application Control (`psycopg` DLL blocked)**: If corporate policy blocks `psycopg-binary` on the host, `setup_and_run.bat` automatically switches to the Linux Docker backend container (`:8002`, full `psycopg3 + pgvector`), and `app/db/session.py` initializes Postgres lazily so the local Flask backend still boots cleanly if Docker isn't running.
- `backend/scripts/discover_core_schema.py` refreshes the read-only Oracle schema metadata snapshot (`backend/app/data/oracle_schema_snapshot.json`).
