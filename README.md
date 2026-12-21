# Customer 360 — AI Banking Intelligence Suite

A full-stack, pure-monochrome banking intelligence workbench with an **infinite drag-holdable bento canvas**, live **Oracle ADWHS Thin-mode** querying, safe dynamic read-only SQL generation, **LangGraph** multi-turn orchestration, **Qwen 2.5 7B** + **BGE-M3** semantic search (**pgvector**), **Redis** caching, **Keycloak** OIDC SSO, and **Apache ECharts**.

## Key Features

- **Infinite Bento Canvas & Account Gate**: Safe lookup by CIF or Account Number (customer names alone are rejected). Opens to a clean white infinite canvas with the compact **Account Details** card (top-left: Name, inner bordered CIF / Account dropdown / Date) directly alongside the full monochrome **Customer Profile** panel (Deposits vs Loans bar, KPI strip, Credit Score ring, 3-column Relationship / Contact / Identity grid with Mask/Reveal PII). Generated widgets spread horizontally side-by-side in 4-column bento masonry and can be freely dragged, resized, panned infinitely, and zoomed.
- **Always-Open Multi-Turn Assistant**: Chat stays open on submit and synthesizes natural paragraph answers grounded strictly in live Oracle rows (never fabricates credit scores, rates, or approvals).
- **Full-Schema Safe Dynamic SQL**: Covers all 8 dashboards (`Customer 360`, `CEO`, `CFO`, `RM`, `Head Of Business`, `Marketing`, `Credit Dashboard`, `Agency Banking`) and escalates out-of-scope questions to a strict read-only Oracle SQL builder (`SELECT`/`WITH` only, allowlisted tables, no DDL/DML/comments/stacked queries, row caps, timeouts) that renders live custom widgets.
- **Chat + Inline Graph Customization**: Change colors (`"color loan chart red"`, `"reset colors"`), chart types (`bar`, `horizontal-bar`, `line`, `stacked-bar`, `combo`, `donut`, `table`), labels, legend, gridlines, sorting, top-N limits, series filtering, and smooth/straight lines—either in chat or via the inline `Customize` panel inside every chart widget.
- **Monochrome Design & Accessibility**: Pure neutral light/dark monochrome defaults, High Contrast, Larger Text, Reduce Motion, Privacy/Terms/Cookies modals, and keyboard navigation.

## Quick Setup (Windows — Recommended)

### Option 0: Pure Docker Launcher (`start_docker.bat` — Best for fresh / corporate laptops)
Double-click **`start_docker.bat`** (runs **`start_docker.ps1`**). It needs **only Docker Desktop** — zero local Python, `psycopg`, Node.js, or `npm` required (avoids Windows Application Control DLL blocks and outdated Node versions completely). It prompts for Oracle credentials if missing in `backend\.env`, starts Postgres (`pgvector`), Redis, Keycloak, Backend (`:8002`), and Frontend (`:3000`, auto-switching to `:3001` if `:3000` is occupied), runs Alembic + pgvector catalog seed inside Docker, prints `/api/health`, and opens the browser.

### Option 1: One-Click Hybrid Setup & Launcher (`setup_and_run.bat`)
Double-click **`setup_and_run.bat`** (runs **`setup_and_run.ps1`** — transparent, AV-safe, no unsigned binary blocking). It verifies prerequisites (`Python 3.11+`, `uv`, `Node.js 18+`, `npm`, `Docker`, `Ollama`), offers optional `winget` installation, creates `backend/.env` from `.env.example` (never ships passwords), installs Python & Node dependencies, pulls `qwen2.5:7b` and `bge-m3:latest` if missing, starts Postgres (`pgvector` on `:5433`) / Redis (`:6379`) / Keycloak (`:8082`) via Docker Compose, waits for `pg_isready`, runs Alembic migrations + catalog seeding, launches backend (`:8001`) + frontend (`:5173`), checks `/api/health`, and opens your browser.

To run prerequisite checks only:
```powershell
.\setup_and_run.ps1 -CheckOnly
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
Docker serves the frontend on `http://localhost:3000`, backend on `http://127.0.0.1:8002`, and Keycloak on `http://localhost:8082`.

## Team / Manager Access & First-Time Sign-In

1. **Get the repository**: Clone or download ZIP from `https://github.com/vsxye/customer360` (if private, invite the team member under **Settings → Collaborators** — never share GitHub passwords).
2. **Run setup**: Double-click `setup_and_run.bat`. It creates `backend\.env` from `.env.example`, installs Python/Node packages, pulls `qwen2.5:7b` and `bge-m3:latest`, starts Docker services (`postgres` `:5433`, `redis` `:6379`, `keycloak` `:8082`), migrates & seeds pgvector (skips re-embedding automatically once all 40 rows exist; pass `--force` to refresh), and opens `http://localhost:5173`.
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
   - Return to `http://localhost:5173` and click **Sign in** with that account.
   - *(Local dev option)* Set `AUTH_ENABLED=false` in local `backend\.env` and restart the Backend window to bypass SSO during local testing.

## Testing & Verification

```powershell
cd backend
uv run ruff check app alembic tests scripts
uv run python -m pytest -q
uv run python -m scripts.audit_false_positives
uv run python -m scripts.verify_20k_queries
```

## Notes

- No credentials or `.env` files are stored in git.
- **Windows Application Control (`psycopg` DLL blocked)**: If corporate policy blocks `psycopg-binary` on the host, `setup_and_run.bat` automatically switches to the Linux Docker backend container (`:8002`, full `psycopg3 + pgvector`), and `app/db/session.py` initializes Postgres lazily so the local Flask backend still boots cleanly if Docker isn't running.
- `backend/scripts/discover_core_schema.py` refreshes the read-only Oracle schema metadata snapshot (`backend/app/data/oracle_schema_snapshot.json`).
