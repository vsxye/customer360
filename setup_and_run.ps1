param(
    [switch]$CheckOnly
)

$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $Root "backend"
$FrontendDir = Join-Path $Root "frontend"

Write-Host "============================================================"
Write-Host "  Customer 360 Banking Intelligence - Setup & Launcher"
Write-Host "============================================================"
Write-Host "Project root: $Root`n"

function Test-Cmd($Name) {
    return $null -ne (Get-Command $Name -ErrorAction SilentlyContinue)
}

function Test-HttpOk($Url, $TimeoutSec = 3) {
    try {
        $resp = Invoke-WebRequest -Uri $Url -TimeoutSec $TimeoutSec -UseBasicParsing -ErrorAction Stop
        return ($resp.StatusCode -ge 200 -and $resp.StatusCode -lt 300)
    } catch {
        return $false
    }
}

$hasPython = Test-Cmd "python"
$hasUv = Test-Cmd "uv"
$hasNode = Test-Cmd "node"
$hasNpm = Test-Cmd "npm"
$hasDocker = Test-Cmd "docker"
$hasOllama = Test-Cmd "ollama"
$hasWinget = Test-Cmd "winget"

Write-Host ("  [{0}] Python 3.11+" -f ($(if ($hasPython) { "OK" } else { "MISSING" })))
Write-Host ("  [{0}] uv package manager" -f ($(if ($hasUv) { "OK" } else { "MISSING" })))
Write-Host ("  [{0}] Node.js 18+" -f ($(if ($hasNode) { "OK" } else { "MISSING" })))
Write-Host ("  [{0}] npm" -f ($(if ($hasNpm) { "OK" } else { "MISSING" })))
Write-Host ("  [{0}] Docker CLI" -f ($(if ($hasDocker) { "OK" } else { "MISSING" })))
Write-Host ("  [{0}] Ollama CLI" -f ($(if ($hasOllama) { "OK" } else { "MISSING" })))
Write-Host ("  [{0}] winget installer" -f ($(if ($hasWinget) { "OK" } else { "MISSING" })))

$ollamaUp = Test-HttpOk "http://127.0.0.1:11434/api/tags" 4
Write-Host ("  [{0}] Ollama service (:11434)" -f ($(if ($ollamaUp) { "OK" } else { "MISSING" })))

if ($CheckOnly) {
    Write-Host "`nCheck-only mode completed."
    if ($hasPython -and $hasNode -and $hasNpm) { exit 0 } else { exit 1 }
}

# Optional winget installation for missing prerequisites
if ($hasWinget -and (-not $hasPython -or -not $hasNode -or -not $hasDocker -or -not $hasOllama)) {
    $ans = Read-Host "`nSome prerequisites are missing. Install/update via winget? [y/N]"
    if ($ans -match "^(y|yes)$") {
        if (-not $hasPython) { winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements }
        if (-not $hasNode) { winget install -e --id OpenJS.NodeJS.LTS --accept-source-agreements --accept-package-agreements }
        if (-not $hasDocker) { winget install -e --id Docker.DockerDesktop --accept-source-agreements --accept-package-agreements }
        if (-not $hasOllama) { winget install -e --id Ollama.Ollama --accept-source-agreements --accept-package-agreements }
        $hasPython = Test-Cmd "python"
        $hasNode = Test-Cmd "node"
        $hasNpm = Test-Cmd "npm"
        $hasDocker = Test-Cmd "docker"
        $hasOllama = Test-Cmd "ollama"
    }
}

# Ensure backend/.env exists from .env.example (never ships real credentials)
$envExample = Join-Path $Root ".env.example"
$backendEnv = Join-Path $BackendDir ".env"
if (-not (Test-Path $backendEnv) -and (Test-Path $envExample)) {
    Copy-Item $envExample $backendEnv
    Write-Host "`n[INFO] Created backend\.env from .env.example."
    Write-Host "       Fill in ORACLE_USER, ORACLE_PASSWORD, and ORACLE_DSN for live Oracle queries."
}

# 1. Backend Python dependencies
Write-Host "`n[1/5] Syncing Python backend dependencies..."
Push-Location $BackendDir
if ($hasUv) {
    uv sync
} elseif ($hasPython) {
    if (-not (Test-Path ".venv\Scripts\python.exe")) { python -m venv .venv }
    .\.venv\Scripts\python.exe -m pip install --upgrade pip
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
} else {
    Pop-Location
    Write-Host "[ERROR] Python 3.11+ is required."
    exit 1
}
Pop-Location

# 2. Frontend Node dependencies
Write-Host "`n[2/5] Installing frontend Node dependencies..."
if ($hasNpm) {
    Push-Location $FrontendDir
    npm install
    Pop-Location
}

# 3. Ollama models
Write-Host "`n[3/5] Checking Ollama models (qwen2.5:7b, bge-m3:latest)..."
if ($hasOllama -and (Test-HttpOk "http://127.0.0.1:11434/api/tags" 4)) {
    $tags = (Invoke-WebRequest -Uri "http://127.0.0.1:11434/api/tags" -UseBasicParsing).Content
    if ($tags -notmatch "qwen2\.5:7b") { ollama pull qwen2.5:7b }
    if ($tags -notmatch "bge-m3") { ollama pull bge-m3:latest }
} else {
    Write-Host "[WARN] Ollama not running on :11434. Start Ollama to enable Qwen & BGE embeddings."
}

# Test whether psycopg binary loads cleanly on this machine (corporate WDAC/AppLocker can block psycopg-binary DLLs)
$pyExe = if ($hasUv) { "uv" } elseif (Test-Path (Join-Path $BackendDir ".venv\Scripts\python.exe")) { Join-Path $BackendDir ".venv\Scripts\python.exe" } else { "python" }
$psycopgOk = $false
Push-Location $BackendDir
try {
    if ($hasUv) {
        uv run --no-sync python -c "import psycopg" *> $null
    } else {
        & $pyExe -c "import psycopg" *> $null
    }
    $psycopgOk = ($LASTEXITCODE -eq 0)
} catch {
    $psycopgOk = $false
}
Pop-Location
if (-not $psycopgOk) {
    Write-Host "[WARN] Local psycopg DLL could not load (often blocked by Windows Application Control)."
    Write-Host "       Will prefer the Linux Docker backend container if Docker is running."
}

# 4. Docker infrastructure (Postgres+pgvector, Redis, Keycloak) + migrations + catalog seed
$useDockerBackend = $false
Write-Host "`n[4/5] Starting Postgres (pgvector), Redis, and Keycloak..."
if ($hasDocker) {
    Push-Location $Root
    docker compose up -d postgres redis keycloak
    if ($LASTEXITCODE -eq 0) {
        Write-Host -NoNewline "Waiting for Postgres readiness"
        for ($i = 0; $i -lt 25; $i++) {
            docker compose exec -T postgres pg_isready -U banking -d banking_ai *> $null
            if ($LASTEXITCODE -eq 0) { break }
            Write-Host -NoNewline "."
            Start-Sleep -Seconds 1
        }
        Write-Host ""
        if (-not $psycopgOk) {
            Write-Host "[INFO] Starting backend inside Docker (bypasses Windows psycopg DLL block cleanly)..."
            docker compose up -d --build backend
            if ($LASTEXITCODE -eq 0) {
                $useDockerBackend = $true
                Write-Host "Running database migrations inside Docker backend..."
                docker compose exec -T backend uv run --no-sync alembic upgrade head
                Write-Host "Checking pgvector widget catalog inside Docker backend..."
                docker compose exec -T backend uv run --no-sync python -m app.db.seed_catalog
            }
        } else {
            Push-Location $BackendDir
            Write-Host "Running database migrations (alembic)..."
            if ($hasUv) {
                uv run alembic upgrade head
                Write-Host "Checking pgvector widget catalog..."
                uv run python -m app.db.seed_catalog
            } else {
                .\.venv\Scripts\python.exe -m alembic upgrade head
                Write-Host "Checking pgvector widget catalog..."
                .\.venv\Scripts\python.exe -m app.db.seed_catalog
            }
            Pop-Location
        }
    } else {
        Write-Host "[WARN] Docker Desktop is not running. Start Docker Desktop for pgvector/Redis/Keycloak."
    }
    Pop-Location
}

# 5. Launch backend (:8001 local OR :8002 Docker) and frontend (:5173)
$backendPort = if ($useDockerBackend) { 8002 } else { 8001 }
Write-Host "`n[5/5] Launching Customer 360 backend (:$backendPort) and frontend (:5173)..."
if (-not $useDockerBackend) {
    $backendStart = if ($hasUv) { "title Customer 360 Backend (:8001) && uv run python -m app.main" } else { "title Customer 360 Backend (:8001) && .venv\Scripts\python.exe -m app.main" }
    Start-Process -FilePath "cmd.exe" -ArgumentList "/k", $backendStart -WorkingDirectory $BackendDir
} else {
    Write-Host "[OK] Backend is running inside Docker container banking-flask-langgraph (:8002)."
}
if ($hasNpm) {
    $feCmd = if ($useDockerBackend) {
        "title Customer 360 Frontend (:5173) && set VITE_API_PROXY_TARGET=http://127.0.0.1:8002 && npm run dev"
    } else {
        "title Customer 360 Frontend (:5173) && npm run dev"
    }
    Start-Process -FilePath "cmd.exe" -ArgumentList "/k", $feCmd -WorkingDirectory $FrontendDir
}

Write-Host -NoNewline "Waiting for API health check"
$healthy = $false
for ($i = 0; $i -lt 25; $i++) {
    if (Test-HttpOk "http://127.0.0.1:$backendPort/api/health" 2) {
        $healthy = $true
        break
    }
    Write-Host -NoNewline "."
    Start-Sleep -Seconds 1
}
Write-Host ""
Write-Host ($(if ($healthy) { "[OK] Backend API is live on http://127.0.0.1:$backendPort" } else { "[INFO] Backend is still starting; check the Backend terminal window." }))
Start-Process "http://localhost:5173"
Write-Host "`nCustomer 360 launched! Open http://localhost:5173 in your browser."
