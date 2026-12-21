# Customer 360 - Pure Docker Launcher (zero host Python, psycopg, Node, or npm needed)
# Usage: double-click start_docker.bat  OR  .\start_docker.bat [-SkipPrompt]
param(
    [switch]$SkipPrompt
)

$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $Root "backend"
$EnvFile = Join-Path $BackendDir ".env"
$EnvExample = Join-Path $Root ".env.example"

function Test-Cmd([string]$Name) {
    return $null -ne (Get-Command $Name -ErrorAction SilentlyContinue)
}

Write-Host "============================================================"
Write-Host "  Customer 360 - Docker Launcher (No Local Python/Node)"
Write-Host "============================================================"
Write-Host "Project root: $Root`n"

if (-not (Test-Cmd "docker")) {
    Write-Host "[ERROR] Docker CLI not found. Install/start Docker Desktop and re-run."
    exit 1
}

docker info *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] Docker Desktop is not running. Start Docker Desktop, wait until Engine is running, and re-run."
    exit 1
}
Write-Host "[OK] Docker Desktop is running."

# Ensure backend\.env exists (UTF-8 without BOM) and optionally prompt for Oracle credentials
if (-not (Test-Path $EnvFile) -and (Test-Path $EnvExample)) {
    Copy-Item $EnvExample $EnvFile
    Write-Host "[INFO] Created backend\.env from .env.example."
}

if ((Test-Path $EnvFile) -and (-not $SkipPrompt)) {
    $envLines = Get-Content $EnvFile
    $hasOracleUser = ($envLines | Where-Object { $_ -match "^ORACLE_USER=.+" }).Count -gt 0
    if (-not $hasOracleUser) {
        Write-Host "`n[INFO] Oracle credentials are not set yet in: $EnvFile"
        $oUser = Read-Host "       Enter ORACLE_USER now (or press Enter to skip and run Demo mode)"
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
            [System.IO.File]::WriteAllLines($EnvFile, $updated, $utf8NoBom)
            $oPass = ""
            Write-Host "       [OK] Saved Oracle settings locally to backend\.env (never pushed to git)."
        }
    }
}

# Choose frontend port (reuse 3000 if it's already our container or free; switch to 3001 if Open WebUI or another app uses 3000)
$frontendPort = 3000
$ourPorts = (docker ps --filter "name=^banking-react-workbench$" --format "{{.Ports}}" 2>$null | Out-String).Trim()
if ($ourPorts -match ":3000->") {
    $frontendPort = 3000
} elseif ($ourPorts -match ":3001->") {
    $frontendPort = 3001
} else {
    $port3000Busy = $null -ne (Get-NetTCPConnection -LocalPort 3000 -State Listen -ErrorAction SilentlyContinue)
    if ($port3000Busy) {
        $frontendPort = 3001
        Write-Host "[INFO] Port 3000 is in use by another app (e.g. Open WebUI); using port 3001."
    }
}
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

Write-Host "Checking pgvector widget catalog inside Docker backend..."
docker compose exec -T backend uv run --no-sync python -m app.db.seed_catalog
if ($LASTEXITCODE -ne 0) {
    Write-Host "[WARN] Catalog seed skipped (make sure Ollama + bge-m3:latest are running if you need semantic search)."
}

Write-Host "`n[3/4] Building & starting frontend container (banking-react-workbench -> :$frontendPort)..."
docker compose up -d --build frontend
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] Frontend container failed to build or start."
    Pop-Location
    exit 1
}

Pop-Location

Write-Host "`n[4/4] Verifying live API health (http://127.0.0.1:8002/api/health)..."
try {
    $healthJson = (Invoke-WebRequest -Uri "http://127.0.0.1:8002/api/health" -UseBasicParsing -TimeoutSec 10).Content
    Write-Host "[OK] Backend health response:"
    Write-Host $healthJson
} catch {
    Write-Host "[WARN] Could not reach http://127.0.0.1:8002/api/health: $_"
}

$frontendUrl = "http://localhost:$frontendPort"
Write-Host "`nCustomer 360 is running!"
Write-Host "  App UI:         $frontendUrl"
Write-Host "  API Health:     http://127.0.0.1:8002/api/health"
Write-Host "  Keycloak Admin: http://localhost:8082/admin"
Write-Host "  (Do NOT open :6379 Redis or :5433 Postgres in a browser.)"
Start-Process $frontendUrl
