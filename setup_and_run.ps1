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

$nodeMajor = 0
$nodeVerRaw = ""
if ($hasNode) {
    try {
        $nodeVerRaw = (node -v 2>$null | Out-String).Trim()
        if ($nodeVerRaw -match "^v(\d+)\.") { $nodeMajor = [int]$Matches[1] }
    } catch { $nodeMajor = 0 }
}
$nodeModern = $hasNode -and ($nodeMajor -ge 18)

Write-Host ("  [{0}] Python 3.11+" -f ($(if ($hasPython) { "OK" } else { "MISSING" })))
Write-Host ("  [{0}] uv package manager" -f ($(if ($hasUv) { "OK" } else { "MISSING" })))
if ($nodeModern) {
    Write-Host "  [OK] Node.js $nodeVerRaw (>= 18)"
} elseif ($hasNode) {
    Write-Host "  [OUTDATED] Node.js $nodeVerRaw (Vite 6 needs >= 18; will use Docker frontend or upgrade)"
} else {
    Write-Host "  [MISSING] Node.js 18+"
}
Write-Host ("  [{0}] npm" -f ($(if ($hasNpm) { "OK" } else { "MISSING" })))
Write-Host ("  [{0}] Docker CLI" -f ($(if ($hasDocker) { "OK" } else { "MISSING" })))
Write-Host ("  [{0}] Ollama CLI" -f ($(if ($hasOllama) { "OK" } else { "MISSING" })))
Write-Host ("  [{0}] winget installer" -f ($(if ($hasWinget) { "OK" } else { "MISSING" })))

$ollamaUp = Test-HttpOk "http://127.0.0.1:11434/api/tags" 4
Write-Host ("  [{0}] Ollama service (:11434)" -f ($(if ($ollamaUp) { "OK" } else { "MISSING" })))

if ($CheckOnly) {
    Write-Host "`nCheck-only mode completed."
    if ($hasPython -and ($nodeModern -or $hasDocker)) { exit 0 } else { exit 1 }
}

# Optional winget installation for missing/outdated prerequisites
if ($hasWinget -and (-not $hasPython -or -not $nodeModern -or -not $hasDocker -or -not $hasOllama)) {
    $ans = Read-Host "`nSome prerequisites are missing or outdated. Install/update via winget? [y/N]"
    if ($ans -match "^(y|yes)$") {
        if (-not $hasPython) { winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements }
        if (-not $nodeModern) { winget install -e --id OpenJS.NodeJS.LTS --accept-source-agreements --accept-package-agreements }
        if (-not $hasDocker) { winget install -e --id Docker.DockerDesktop --accept-source-agreements --accept-package-agreements }
        if (-not $hasOllama) { winget install -e --id Ollama.Ollama --accept-source-agreements --accept-package-agreements }
        $hasPython = Test-Cmd "python"
        $hasNode = Test-Cmd "node"
        $hasNpm = Test-Cmd "npm"
        $hasDocker = Test-Cmd "docker"
        $hasOllama = Test-Cmd "ollama"
        if ($hasNode) {
            try {
                $nodeVerRaw = (node -v 2>$null | Out-String).Trim()
                if ($nodeVerRaw -match "^v(\d+)\.") { $nodeMajor = [int]$Matches[1] }
            } catch { $nodeMajor = 0 }
        }
        $nodeModern = $hasNode -and ($nodeMajor -ge 18)
    }
}

$oraclePromptCheck = Test-Path (Join-Path $BackendDir ".env")
if (-not (Test-Path (Join-Path $BackendDir ".env")) -and (Test-Path (Join-Path $Root ".env.example"))) {
    Copy-Item (Join-Path $Root ".env.example") (Join-Path $BackendDir ".env")
    Write-Host "`n[INFO] Created backend\.env from .env.example."
    $oraclePromptCheck = $true
}
if ($oraclePromptCheck) {
    $envLines = Get-Content (Join-Path $BackendDir ".env")
    $hasOracleUser = ($envLines | Where-Object { $_ -match "^ORACLE_USER=.+" }).Count -gt 0
    if (-not $hasOracleUser) {
        Write-Host "`n[INFO] Oracle credentials are not set yet in: $(Join-Path $BackendDir '.env')"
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
            $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
            [System.IO.File]::WriteAllLines((Join-Path $BackendDir ".env"), $updated, $utf8NoBom)
            $oPass = ""
            Write-Host "       [OK] Saved Oracle settings locally to backend\.env (never pushed to git)."
        }
    }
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

# 2. Frontend Node dependencies (only needed if local Node.js >= 18)
Write-Host "`n[2/5] Installing frontend Node dependencies..."
if ($nodeModern -and $hasNpm) {
    Push-Location $FrontendDir
    npm install
    Pop-Location
} else {
    Write-Host "[WARN] Local Node.js ($nodeVerRaw) is missing or older than v18 (Vite 6 requires Node 18+)."
    Write-Host "       Will build & serve the frontend via Docker (node:22-alpine) if Docker is running."
}

# 3. Ollama models
Write-Host "`n[3/5] Checking Ollama models (qwen2.5:7b, bge-m3:latest)..."
if ($hasOllama -and (Test-HttpOk "http://127.0.0.1:11434/api/tags" 4)) {
    try {
        $tags = (Invoke-WebRequest -Uri "http://127.0.0.1:11434/api/tags" -UseBasicParsing -TimeoutSec 6).Content
        if ($tags -notmatch "qwen2\.5:7b") { ollama pull qwen2.5:7b }
        if ($tags -notmatch "bge-m3") { ollama pull bge-m3:latest }
    } catch {
        Write-Host "[WARN] Could not query Ollama tags right now; skipping model pull."
    }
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
$useDockerFrontend = $false
$frontendPort = 5173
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
        if (-not $psycopgOk -or -not $nodeModern) {
            Write-Host "[INFO] Starting backend inside Docker (Linux psycopg3 + pgvector, avoids Windows DLL/Node issues)..."
            docker compose up -d --build --wait backend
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
        if (-not $nodeModern -and $useDockerBackend) {
            $port3000Busy = $null -ne (Get-NetTCPConnection -LocalPort 3000 -State Listen -ErrorAction SilentlyContinue)
            $frontendPort = if ($port3000Busy) { 3001 } else { 3000 }
            $env:FRONTEND_PORT = "$frontendPort"
            Write-Host "[INFO] Starting frontend inside Docker (node:22-alpine -> http://localhost:$frontendPort)..."
            docker compose up -d --build frontend
            if ($LASTEXITCODE -eq 0) { $useDockerFrontend = $true }
        }
    } else {
        Write-Host "[WARN] Docker Desktop is not running. Start Docker Desktop for pgvector/Redis/Keycloak."
    }
    Pop-Location
}

# 5. Launch backend (:8001 local OR :8002 Docker) and frontend (:5173 local OR :3000/:3001 Docker)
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
} elseif ($nodeModern -and $hasNpm) {
    $feCmd = if ($useDockerBackend) {
        'title Customer 360 Frontend (:5173) && set "VITE_API_PROXY_TARGET=http://127.0.0.1:8002" && npm run dev'
    } else {
        "title Customer 360 Frontend (:5173) && npm run dev"
    }
    Start-Process -FilePath "cmd.exe" -ArgumentList "/k", $feCmd -WorkingDirectory $FrontendDir
} else {
    Write-Host "[ERROR] Need either local Node.js 18+ or running Docker Desktop to serve the frontend."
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
Start-Process $frontendUrl
Write-Host "`nCustomer 360 launched! Open $frontendUrl in your browser."
