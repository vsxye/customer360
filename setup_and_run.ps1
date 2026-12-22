# Customer 360 - Single Unified Setup & Launcher
# Usage:
#   setup_and_run.bat                 -> Auto mode (Full Docker if Docker Desktop is running; local fallback otherwise)
#   setup_and_run.bat -CheckOnly      -> Verify prerequisites without starting services
#   setup_and_run.bat -Local          -> Force local Python (:8001) + Vite (:5173) dev mode
#   setup_and_run.bat -SkipPrompt     -> Skip interactive Oracle credential prompt
param(
    [switch]$CheckOnly,
    [switch]$Local,
    [switch]$SkipPrompt
)

$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $Root "backend"
$FrontendDir = Join-Path $Root "frontend"
$EnvFile = Join-Path $BackendDir ".env"
$EnvExample = Join-Path $Root ".env.example"

function Test-Cmd([string]$Name) {
    return $null -ne (Get-Command $Name -ErrorAction SilentlyContinue)
}

function Test-HttpOk([string]$Url, [int]$TimeoutSec = 3) {
    try {
        $resp = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec $TimeoutSec -ErrorAction Stop
        return ($resp.StatusCode -ge 200 -and $resp.StatusCode -lt 500)
    } catch {
        return $false
    }
}

function Get-NodeInfo {
    $ver = ""
    $major = 0
    if (Test-Cmd "node") {
        try {
            $ver = (node -v 2>$null | Out-String).Trim()
            if ($ver -match "^v(\d+)\.") { $major = [int]$Matches[1] }
        } catch {
            $major = 0
        }
    }
    return @{ Version = $ver; Major = $major; Modern = ($major -ge 18) }
}

function Save-EnvUtf8NoBom([string]$Path, [string[]]$Lines) {
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllLines($Path, $Lines, $utf8NoBom)
}

function Resolve-FrontendDockerPort {
    $ourPorts = (docker ps --filter "name=^banking-react-workbench$" --format "{{.Ports}}" 2>$null | Out-String).Trim()
    if ($ourPorts -match ":3000->") { return 3000 }
    if ($ourPorts -match ":3001->") { return 3001 }
    $port3000Busy = $null -ne (Get-NetTCPConnection -LocalPort 3000 -State Listen -ErrorAction SilentlyContinue)
    if ($port3000Busy) {
        Write-Host "[INFO] Port 3000 is in use by another app (e.g. Open WebUI); using port 3001."
        return 3001
    }
    return 3000
}

function Check-OllamaModels([bool]$HasOllama) {
    Write-Host "`nChecking Ollama models (qwen2.5:3b, qwen2.5:7b, bge-m3:latest)..."
    if ($HasOllama -and (Test-HttpOk "http://127.0.0.1:11434/api/tags" 4)) {
        try {
            $tags = (Invoke-WebRequest -Uri "http://127.0.0.1:11434/api/tags" -UseBasicParsing -TimeoutSec 6).Content
            if ($tags -notmatch "qwen2\.5:3b") { ollama pull qwen2.5:3b }
            if ($tags -notmatch "qwen2\.5:7b") { ollama pull qwen2.5:7b }
            if ($tags -notmatch "bge-m3") { ollama pull bge-m3:latest }
            Write-Host "[OK] Ollama models checked."
        } catch {
            Write-Host "[WARN] Could not query Ollama tags right now; skipping model pull."
        }
    } else {
        Write-Host "[WARN] Ollama not running on :11434. Start Ollama to enable Qwen & BGE embeddings."
    }
}

Write-Host "============================================================"
Write-Host "  Customer 360 Banking Intelligence - Setup & Launcher"
Write-Host "============================================================"
Write-Host "Project root: $Root`n"

$hasPython = Test-Cmd "python"
$hasUv = Test-Cmd "uv"
$hasNode = Test-Cmd "node"
$hasNpm = Test-Cmd "npm"
$hasDocker = Test-Cmd "docker"
$hasOllama = Test-Cmd "ollama"
$hasWinget = Test-Cmd "winget"
$dockerRunning = $false
if ($hasDocker) {
    docker info *> $null
    $dockerRunning = ($LASTEXITCODE -eq 0)
}
$nodeInfo = Get-NodeInfo
$ollamaUp = Test-HttpOk "http://127.0.0.1:11434/api/tags" 2

Write-Host ("  [{0}] Docker CLI" -f ($(if ($hasDocker) { "OK" } else { "MISSING" })))
Write-Host ("  [{0}] Docker Desktop engine" -f ($(if ($dockerRunning) { "OK" } else { "STOPPED" })))
Write-Host ("  [{0}] Python 3.11+" -f ($(if ($hasPython) { "OK" } else { "MISSING" })))
Write-Host ("  [{0}] uv package manager" -f ($(if ($hasUv) { "OK" } else { "MISSING" })))
if ($nodeInfo.Modern) {
    Write-Host ("  [OK] Node.js {0} (>= 18)" -f $nodeInfo.Version)
} elseif ($hasNode) {
    Write-Host ("  [OUTDATED] Node.js {0} (Vite 6 needs >= 18; Docker mode avoids this)" -f $nodeInfo.Version)
} else {
    Write-Host "  [MISSING] Node.js 18+"
}
Write-Host ("  [{0}] npm" -f ($(if ($hasNpm) { "OK" } else { "MISSING" })))
Write-Host ("  [{0}] Ollama CLI" -f ($(if ($hasOllama) { "OK" } else { "MISSING" })))
Write-Host ("  [{0}] Ollama service (:11434)" -f ($(if ($ollamaUp) { "OK" } else { "STOPPED" })))
Write-Host ("  [{0}] winget installer" -f ($(if ($hasWinget) { "OK" } else { "OPTIONAL" })))

if ($CheckOnly) {
    Write-Host "`nCheck-only mode completed."
    if ($dockerRunning -or ($hasPython -and $nodeInfo.Modern -and $hasNpm)) { exit 0 } else { exit 1 }
}

# Ensure backend\.env exists (UTF-8 without BOM) and prompt for Oracle credentials if blank
if (-not (Test-Path $EnvFile) -and (Test-Path $EnvExample)) {
    Copy-Item $EnvExample $EnvFile
    Write-Host "`n[INFO] Created backend\.env from .env.example."
}

if ((Test-Path $EnvFile) -and (-not $SkipPrompt)) {
    $envLines = Get-Content $EnvFile
    $hasOracleUser = ($envLines | Where-Object { $_ -match "^ORACLE_USER=.+" }).Count -gt 0
    if (-not $hasOracleUser) {
        Write-Host "`n[INFO] Oracle credentials are not set yet in: $EnvFile"
        $oUser = Read-Host "       Enter ORACLE_USER now (or press Enter to skip and use Demo mode)"
        if ($oUser) {
            $oPassSec = Read-Host "       Enter ORACLE_PASSWORD" -AsSecureString
            $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($oPassSec)
            $oPass = [Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
            [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
            $oDsn = Read-Host "       Enter ORACLE_DSN [192.168.0.24:1521/OASDV]"
            if (-not $oDsn) { $oDsn = "192.168.0.24:1521/OASDV" }
            $updated = $envLines | ForEach-Object {
                if ($_ -match "^ORACLE_USER=") { "ORACLE_USER=$oUser" }
                elseif ($_ -match "^ORACLE_PASSWORD=") { "ORACLE_PASSWORD=$oPass" }
                elseif ($_ -match "^ORACLE_DSN=") { "ORACLE_DSN=$oDsn" }
                else { $_ }
            }
            Save-EnvUtf8NoBom $EnvFile $updated
            $oPass = ""
            Write-Host "       [OK] Saved Oracle settings locally to backend\.env (never pushed to git)."
        }
    }
}

# ---------------------------------------------------------------------------
# PATH A (Default when Docker Desktop is running): Full Docker Mode
# Avoids Windows psycopg DLL blocks, outdated host Node.js, and missing Python/uv.
# ---------------------------------------------------------------------------
if ($dockerRunning -and (-not $Local)) {
    Write-Host "`n[MODE] Full Docker Mode (zero host Python/psycopg/Node issues)."
    Write-Host "       (Pass -Local to run Python on :8001 + Vite on :5173 instead.)"

    Check-OllamaModels $hasOllama

    $frontendPort = Resolve-FrontendDockerPort
    $env:FRONTEND_PORT = "$frontendPort"

    Push-Location $Root

    Write-Host "`n[1/4] Starting Postgres (pgvector), Redis, and Keycloak..."
    docker compose up -d postgres redis keycloak
    if ($LASTEXITCODE -ne 0) {
        Pop-Location
        Write-Host "[ERROR] Failed to start Postgres/Redis/Keycloak containers."
        exit 1
    }

    Write-Host -NoNewline "Waiting for Postgres readiness"
    $pgReady = $false
    for ($i = 0; $i -lt 30; $i++) {
        docker compose exec -T postgres pg_isready -U banking -d banking_ai *> $null
        if ($LASTEXITCODE -eq 0) { $pgReady = $true; break }
        Write-Host -NoNewline "."
        Start-Sleep -Seconds 1
    }
    Write-Host ""
    if (-not $pgReady) {
        Pop-Location
        Write-Host "[ERROR] Postgres did not become ready in time. Check: docker logs banking-postgres-pgvector"
        exit 1
    }

    Write-Host "`n[2/4] Building & starting backend container (banking-flask-langgraph -> :8002)..."
    docker compose up -d --build --wait backend
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERROR] Backend container failed to build or become healthy."
        Write-Host "        If you are behind a corporate SSL proxy/firewall, check the build error above."
        Write-Host "        Logs: docker logs --tail 60 banking-flask-langgraph"
        Pop-Location
        exit 1
    }

    Write-Host "Running database migrations (alembic) inside Docker backend..."
    docker compose exec -T backend uv run --no-sync alembic upgrade head
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[WARN] Alembic returned a non-zero exit code; check backend logs."
    }

    Write-Host "Checking pgvector widget catalog (43 approved reports) inside Docker backend..."
    docker compose exec -T backend uv run --no-sync python -m app.db.seed_catalog --force
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[WARN] Catalog seed skipped (start Ollama with bge-m3:latest if you need semantic search)."
    }

    Write-Host "`n[3/4] Building & starting frontend container (banking-react-workbench -> :$frontendPort)..."
    docker compose up -d --build frontend
    if ($LASTEXITCODE -ne 0) {
        Pop-Location
        Write-Host "[ERROR] Frontend container failed to build or start."
        exit 1
    }

    Pop-Location

    Write-Host "`n[4/4] Verifying live API health (http://localhost:$frontendPort/api/health)..."
    try {
        $healthJson = (Invoke-WebRequest -Uri "http://localhost:$frontendPort/api/health" -UseBasicParsing -TimeoutSec 10).Content
        Write-Host "[OK] Backend health response:"
        Write-Host $healthJson
    } catch {
        Write-Host "[WARN] Could not reach http://localhost:$frontendPort/api/health: $_"
    }

    $frontendUrl = "http://localhost:$frontendPort"
    Write-Host "`nCustomer 360 is running!"
    Write-Host "  App UI (single link): $frontendUrl"
    Write-Host "  API Health:           $frontendUrl/api/health"
    Write-Host "  Keycloak Admin:       http://localhost:8082/admin"
    Write-Host "  (Do NOT open :6379 Redis or :5433 Postgres in a browser.)"
    Start-Process $frontendUrl
    exit 0
}

# ---------------------------------------------------------------------------
# PATH B (-Local flag, or when Docker Desktop is not running): Local Dev Mode
# ---------------------------------------------------------------------------
Write-Host "`n[MODE] Local Dev Mode."
if (-not $dockerRunning) {
    Write-Host "[INFO] Docker Desktop is not running. Start Docker Desktop for one-step containerized setup (recommended)."
}

if ($hasWinget -and (-not $hasPython -or -not $nodeInfo.Modern -or -not $hasDocker -or -not $hasOllama)) {
    $ans = Read-Host "`nSome prerequisites are missing or outdated. Install/update via winget? [y/N]"
    if ($ans -match "^(y|yes)$") {
        if (-not $hasPython) { winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements }
        if (-not $nodeInfo.Modern) { winget install -e --id OpenJS.NodeJS.LTS --accept-source-agreements --accept-package-agreements }
        if (-not $hasDocker) { winget install -e --id Docker.DockerDesktop --accept-source-agreements --accept-package-agreements }
        if (-not $hasOllama) { winget install -e --id Ollama.Ollama --accept-source-agreements --accept-package-agreements }
        $hasPython = Test-Cmd "python"
        $hasNode = Test-Cmd "node"
        $hasNpm = Test-Cmd "npm"
        $hasDocker = Test-Cmd "docker"
        $hasOllama = Test-Cmd "ollama"
        $nodeInfo = Get-NodeInfo
    }
}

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
    Write-Host "[ERROR] Either start Docker Desktop (recommended) or install Python 3.11+."
    exit 1
}
Pop-Location

Write-Host "`n[2/5] Installing frontend Node dependencies..."
if ($nodeInfo.Modern -and $hasNpm) {
    Push-Location $FrontendDir
    npm install
    Pop-Location
} else {
    Write-Host "[WARN] Local Node.js ($($nodeInfo.Version)) is missing or older than v18 (Vite 6 requires Node 18+)."
    Write-Host "       Start Docker Desktop and re-run setup_and_run.bat, or upgrade Node via: winget upgrade OpenJS.NodeJS.LTS"
}

Check-OllamaModels $hasOllama

# Test whether psycopg binary loads cleanly on this machine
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
    Write-Host "       Start Docker Desktop and re-run setup_and_run.bat without -Local for full Docker mode."
}

$useDockerBackend = $false
$useDockerFrontend = $false
$frontendPort = 5173
Write-Host "`n[4/5] Starting Postgres (pgvector), Redis, and Keycloak..."
if ($dockerRunning) {
    Push-Location $Root
    docker compose up -d postgres redis keycloak
    if ($LASTEXITCODE -eq 0) {
        Write-Host -NoNewline "Waiting for Postgres readiness"
        for ($i = 0; $i -lt 30; $i++) {
            docker compose exec -T postgres pg_isready -U banking -d banking_ai *> $null
            if ($LASTEXITCODE -eq 0) { break }
            Write-Host -NoNewline "."
            Start-Sleep -Seconds 1
        }
        Write-Host ""
        if (-not $psycopgOk -or -not $nodeInfo.Modern) {
            Write-Host "[INFO] Switching backend to Docker container to bypass local DLL/Node issues..."
            docker compose up -d --build --wait backend
            if ($LASTEXITCODE -eq 0) {
                $useDockerBackend = $true
                docker compose exec -T backend uv run --no-sync alembic upgrade head
                docker compose exec -T backend uv run --no-sync python -m app.db.seed_catalog --force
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
        if (-not $nodeInfo.Modern -and $useDockerBackend) {
            $frontendPort = Resolve-FrontendDockerPort
            $env:FRONTEND_PORT = "$frontendPort"
            Write-Host "[INFO] Switching frontend to Docker container (http://localhost:$frontendPort)..."
            docker compose up -d --build frontend
            if ($LASTEXITCODE -eq 0) { $useDockerFrontend = $true }
        }
    }
    Pop-Location
} else {
    Write-Host "[WARN] Docker Desktop is not running; pgvector, Redis, and Keycloak will be unavailable."
}

$backendPort = if ($useDockerBackend) { 8002 } else { 8001 }
$frontendUrl = "http://localhost:$frontendPort"
Write-Host "`n[5/5] Launching Customer 360 backend (:$backendPort) and frontend (:$frontendPort)..."
if (-not $useDockerBackend) {
    $backendStart = if ($hasUv) { "title Customer 360 Backend (:8001) && uv run python -m app.main" } else { "title Customer 360 Backend (:8001) && .venv\Scripts\python.exe -m app.main" }
    Start-Process -FilePath "cmd.exe" -ArgumentList "/k", $backendStart -WorkingDirectory $BackendDir
} else {
    Write-Host "[OK] Backend is running inside Docker container banking-flask-langgraph (:$backendPort)."
}
if ($useDockerFrontend) {
    Write-Host "[OK] Frontend is running inside Docker container banking-react-workbench ($frontendUrl)."
} elseif ($nodeInfo.Modern -and $hasNpm) {
    $feCmd = if ($useDockerBackend) {
        'title Customer 360 Frontend (:5173) && set "VITE_API_PROXY_TARGET=http://127.0.0.1:8002" && npm run dev'
    } else {
        "title Customer 360 Frontend (:5173) && npm run dev"
    }
    Start-Process -FilePath "cmd.exe" -ArgumentList "/k", $feCmd -WorkingDirectory $FrontendDir
} else {
    Write-Host "[ERROR] Need either Docker Desktop running or local Node.js 18+ to serve the frontend."
    exit 1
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
if ($healthy) {
    Write-Host "[OK] Backend API is live on http://127.0.0.1:$backendPort"
    try {
        Write-Host (Invoke-WebRequest -Uri "http://127.0.0.1:$backendPort/api/health" -UseBasicParsing -TimeoutSec 5).Content
    } catch {}
} else {
    Write-Host "[INFO] Backend is still starting; check the Backend terminal window."
}
Start-Process $frontendUrl
Write-Host "`nCustomer 360 launched! Open $frontendUrl in your browser."
