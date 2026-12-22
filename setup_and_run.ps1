# Windows launcher for the Customer 360 workbench.
param(
    [switch]$CheckOnly,
    [switch]$Local,
    [switch]$SkipPrompt,
    [switch]$Update,
    [switch]$NoBrowser
)

$ErrorActionPreference = 'Stop'
$rootEnv = Join-Path $PSScriptRoot '.env'
$backendEnv = Join-Path $PSScriptRoot 'backend\.env'

function Invoke-Compose {
    & docker compose @args
    if ($LASTEXITCODE -ne 0) { throw "Docker Compose $($args[0]) failed. Review the preceding output." }
}

function Get-ComposeConfig {
    $config = & docker compose config --format json 2>$null
    if ($LASTEXITCODE -ne 0) { throw 'Compose could not read the project configuration. Check the Compose file and local .env syntax.' }
    return ($config -join [Environment]::NewLine | ConvertFrom-Json)
}

function Wait-For([string]$Service, [scriptblock]$Probe, [int]$Timeout = 90) {
    $deadline = [DateTime]::UtcNow.AddSeconds($Timeout)
    do {
        try {
            $result = & $Probe
            if ($result) { return $result }
        } catch {}
        Start-Sleep -Seconds 2
    } while ([DateTime]::UtcNow -lt $deadline)
    throw "$Service did not become ready. Check its service logs and run setup again."
}

function Install-Tool([string]$Id) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        throw "WinGet is unavailable. Install $Id through your approved software channel, then run setup again."
    }
    & winget install --id $Id --exact --source winget --accept-source-agreements --accept-package-agreements --disable-interactivity --no-upgrade
    if ($LASTEXITCODE -ne 0) { throw "Installation of $Id failed. Review the WinGet output above." }
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
        [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + $env:Path
}

function Test-Docker {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { return $false }
    try {
        $engine = & docker info --format '{{.OSType}}' 2>$null
        return $LASTEXITCODE -eq 0 -and $engine -eq 'linux'
    } catch { return $false }
}

function Start-Docker {
    if (Test-Docker) { return }
    $locations = @(
        (Join-Path $env:ProgramFiles 'Docker\Docker\Docker Desktop.exe'),
        (Join-Path $env:LOCALAPPDATA 'Programs\DockerDesktop\Docker Desktop.exe')
    )
    $desktop = $locations | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if (-not $desktop -and -not (Get-Command docker -ErrorAction SilentlyContinue)) {
        Install-Tool 'Docker.DockerDesktop'
        $desktop = $locations | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    }
    if (-not $desktop) { throw 'Start the Docker Linux engine or finish initial Docker Desktop setup, then run this launcher again.' }
    if (-not (Get-Process -Name 'Docker Desktop' -ErrorAction SilentlyContinue)) {
        Start-Process -FilePath $desktop -WindowStyle Hidden
    }
    try { $null = Wait-For 'Docker Desktop Linux engine' { Test-Docker } 150 }
    catch { throw 'Complete any Docker Desktop or WSL setup shown by Windows, then run this launcher again.' }
}

function Test-LocalNode {
    return (Get-Command node -ErrorAction SilentlyContinue) -and
        (Get-Command npm.cmd -ErrorAction SilentlyContinue) -and
        ([int](& node -p 'process.versions.node.split(".")[0]') -ge 22)
}

function Get-FrontendPort {
    try {
        $published = & docker compose port frontend 80 2>$null
        if ($LASTEXITCODE -eq 0 -and $published -match ':(3000|3001)$') { return [int]$Matches[1] }
    } catch {}
    foreach ($port in 3000, 3001) {
        if (-not (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue)) { return $port }
    }
    throw 'Ports 3000 and 3001 are in use. Free one of the registered workbench ports and run setup again.'
}

function Set-OracleCredentials($Config) {
    if ($SkipPrompt -or ($Config.ORACLE_USER -and $Config.ORACLE_PASSWORD -and $Config.ORACLE_DSN)) { return }
    $user = Read-Host 'Oracle read-only username (press Enter for demo mode)'
    if (-not $user) { return }
    $secret = Read-Host 'Oracle password' -AsSecureString
    if (-not $secret.Length) { throw 'Enter an Oracle password to configure live reporting.' }
    $dsn = Read-Host 'Oracle DSN from DBeaver (host:port/service_name, Enter keeps the current DSN)'
    if (-not $dsn) { $dsn = $Config.ORACLE_DSN }
    if (-not $dsn) { throw 'Enter the Oracle DSN from DBeaver to configure live reporting.' }

    # The root environment file overrides backend/.env in Compose.
    $path = if (Test-Path -LiteralPath $rootEnv) { $rootEnv } else { $backendEnv }
    $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
    try {
        $settings = [ordered]@{
            ORACLE_USER = $user
            ORACLE_PASSWORD = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer)
            ORACLE_DSN = $dsn
        }
        $lines = @(Get-Content -LiteralPath $path | Where-Object { $_ -notmatch '^\s*(?:export\s+)?ORACLE_(USER|PASSWORD|DSN)\s*=' })
        foreach ($key in $settings.Keys) {
            $lines += "$key='" + $settings[$key].Replace("'", "\'") + "'"
        }
        [System.IO.File]::WriteAllLines($path, [string[]]$lines, (New-Object System.Text.UTF8Encoding($false)))
    } finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
    }
    Write-Host 'Oracle configuration saved locally.'
}

function Initialize-Models($Config) {
    $localLlm = $Config.LLM_BASE_URL -in @('http://host.docker.internal:11434/v1', 'http://ollama:11434/v1')
    $localEmbed = $Config.EMBEDDING_BASE_URL -in @('http://host.docker.internal:11434/api/embed', 'http://ollama:11434/api/embed')
    if (-not ($localLlm -or $localEmbed)) { return }

    $base = 'http://127.0.0.1:11434'
    $managed = & docker compose ps --status running --quiet ollama
    try { $tags = Invoke-RestMethod "$base/api/tags" -TimeoutSec 3 } catch { $tags = $null }

    if (-not $tags -or $managed) {
        if ($Update) { Invoke-Compose pull ollama }
        Invoke-Compose up -d ollama
        if ($localLlm) { $env:LLM_BASE_URL = 'http://ollama:11434/v1' }
        if ($localEmbed) { $env:EMBEDDING_BASE_URL = 'http://ollama:11434/api/embed' }
        $tags = Wait-For 'Ollama' { Invoke-RestMethod "$base/api/tags" -TimeoutSec 3 }
    } else {
        if ($Config.LLM_BASE_URL -eq 'http://ollama:11434/v1') { $env:LLM_BASE_URL = 'http://host.docker.internal:11434/v1' }
        if ($Config.EMBEDDING_BASE_URL -eq 'http://ollama:11434/api/embed') { $env:EMBEDDING_BASE_URL = 'http://host.docker.internal:11434/api/embed' }
    }
    $required = @()
    if ($localLlm) { $required += $Config.LLM_MODEL, $Config.LLM_ANSWER_MODEL }
    if ($localEmbed) { $required += $Config.EMBEDDING_MODEL }
    $installed = @($tags.models | ForEach-Object { $_.name })
    foreach ($model in ($required | Where-Object { $_ } | Select-Object -Unique)) {
        $tag = if ($model -match ':[^/]+$') { $model } else { $model + ':latest' }
        if ($tag -notin $installed) {
            Write-Host "Downloading Ollama model $tag..."
            $body = @{ model = $tag; stream = $false } | ConvertTo-Json -Compress
            $pull = Invoke-RestMethod "$base/api/pull" -Method Post -ContentType 'application/json' -Body $body -TimeoutSec 3600
            if ($pull.status -ne 'success') { throw "Ollama did not install $tag." }
        }
    }
}

$mutex = New-Object System.Threading.Mutex($false, 'Local\Customer360Setup')
$acquired = $false
Push-Location $PSScriptRoot
try {
    try { $acquired = $mutex.WaitOne(0) } catch [System.Threading.AbandonedMutexException] { $acquired = $true }
    if (-not $acquired) { throw 'Customer 360 setup is already running.' }
    Write-Host 'Customer 360 setup'
    if ($CheckOnly) {
        if (-not (Test-Docker)) { throw 'Docker Linux engine is required. Run setup without -CheckOnly to start or install it.' }
        if ($Local -and (-not (Test-LocalNode))) { throw 'Local Vite mode requires Node.js 22 and npm.' }
        Invoke-Compose config --quiet
        Write-Host 'Docker and Compose prerequisites passed.'
        exit 0
    }

    Start-Docker
    if ($Local -and (-not (Test-LocalNode))) {
        Install-Tool 'OpenJS.NodeJS.LTS'
        if (-not (Test-LocalNode)) { throw 'Local Vite mode requires Node.js 22 or newer and npm. Reopen the launcher after Node.js setup.' }
    }
    if (-not (Test-Path -LiteralPath $backendEnv)) {
        $template = Get-Content -LiteralPath '.env.example' | ForEach-Object { $_ -replace '^AUTH_ENABLED=false$', 'AUTH_ENABLED=true' }
        [System.IO.File]::WriteAllLines($backendEnv, [string[]]$template, (New-Object System.Text.UTF8Encoding($false)))
    }
    $config = Get-ComposeConfig
    Set-OracleCredentials $config.services.backend.environment
    $config = Get-ComposeConfig

    $existingRealm = & docker compose ps --all --quiet keycloak
    if ($existingRealm) {
        $mounts = & docker inspect $existingRealm --format '{{json .Mounts}}' | ConvertFrom-Json
        if (-not ($mounts | Where-Object { $_.Destination -eq '/opt/keycloak/data' })) {
            throw 'Keycloak still uses legacy unpersisted storage. Back up and migrate its data as described in the README before updating.'
        }
    }

    Write-Host 'Starting Postgres, Redis, Keycloak, and the model service...'
    if ($Update) { Invoke-Compose pull postgres redis keycloak }
    Invoke-Compose up -d --wait --wait-timeout 120 postgres redis keycloak
    $issuer = $config.services.keycloak.environment.KC_HOSTNAME.TrimEnd('/')
    $null = Wait-For 'Keycloak banking realm' {
        (Invoke-RestMethod "$issuer/realms/banking/.well-known/openid-configuration" -TimeoutSec 4).authorization_endpoint
    }
    Initialize-Models $config.services.backend.environment

    Write-Host 'Building the workbench and preparing the report catalog...'
    $services = @('backend')
    if (-not $Local) {
        $env:FRONTEND_PORT = [string](Get-FrontendPort)
        $services += 'frontend'
    }
    $buildOptions = @()
    if ($Update) { $buildOptions = @('--pull') }
    Invoke-Compose build @buildOptions @services
    Invoke-Compose up -d --no-deps --wait --wait-timeout 90 backend
    Invoke-Compose exec -T backend uv run --no-sync alembic upgrade head
    $seedOptions = @()
    if ($Update) { $seedOptions = @('--force') }
    Invoke-Compose exec -T backend uv run --no-sync python -m app.db.seed_catalog @seedOptions

    if ($Local) {
        $appUrl = 'http://localhost:5173'
        if (-not (Get-NetTCPConnection -State Listen -LocalPort 5173 -ErrorAction SilentlyContinue)) {
            Push-Location (Join-Path $PSScriptRoot 'frontend')
            try {
                & npm.cmd ci
                if ($LASTEXITCODE -ne 0) { throw 'Installing Vite dependencies failed.' }
                $env:VITE_API_PROXY_TARGET = 'http://127.0.0.1:8002'
                Start-Process -FilePath 'npm.cmd' -ArgumentList 'run', 'dev', '--', '--strictPort' -WindowStyle Hidden
            } finally { Pop-Location }
        }
    } else {
        Invoke-Compose up -d --no-deps --wait --wait-timeout 90 frontend
        $appUrl = "http://localhost:$env:FRONTEND_PORT"
    }

    Write-Host 'Verifying the workbench, API, models, and database connections...'
    $null = Wait-For 'Workbench page' {
        (Invoke-WebRequest $appUrl -UseBasicParsing -TimeoutSec 5).Content -match '<title>Customer 360'
    }
    $health = Wait-For 'Workbench API' { Invoke-RestMethod "$appUrl/api/health" -TimeoutSec 10 }
    if ($health.status -ne 'ok' -or $health.services.postgres -notlike 'connected*' -or $health.services.redis -ne 'connected') {
        throw 'The workbench API did not confirm that Postgres and Redis are connected.'
    }
    $null = Wait-For 'Qwen and BGE-M3' {
        $status = Invoke-RestMethod "$appUrl/api/health/model" -TimeoutSec 16
        $status.llm -like 'online*' -and $status.embedding -like 'online*'
    } 40
    if ($health.services.oracle -eq 'not configured') {
        Write-Host 'Demo mode is available. Approved Oracle credentials enable live reports.'
    } elseif ($health.services.oracle -notlike 'connected*') {
        throw 'Oracle is configured but the connection check failed. Check the Oracle credentials, DSN, and network or VPN connection.'
    } else {
        Write-Host 'Live Oracle connection verified.'
    }

    Write-Host "Customer 360 is ready at $appUrl"
    if (-not $NoBrowser) { Start-Process $appUrl }
} catch {
    Write-Host "[ERROR] $($_.Exception.Message)" -ForegroundColor Red
    exit 1
} finally {
    Pop-Location
    if ($acquired) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}
