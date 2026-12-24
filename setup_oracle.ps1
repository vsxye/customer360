# Windows launcher for the Customer 360 workbench.
param(
    [switch]$CheckOnly,
    [switch]$Local,
    [switch]$SkipPrompt,
    [switch]$Update,
    [switch]$RefreshData,
    [switch]$NoBrowser,
    [switch]$WithModels,
    [switch]$DockerOllama
)

$ErrorActionPreference = 'Stop'
$rootEnv = Join-Path $PSScriptRoot '.env'
$backendEnv = Join-Path $PSScriptRoot 'backend\.env'

function Invoke-Compose {
    & docker compose @args
    if ($LASTEXITCODE -ne 0) { throw "Docker Compose $($args[0]) failed. Review the preceding output." }
}

function Get-ComposeConfig {
    try {
        $config = & docker compose config --format json 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $config) { throw 'Missing Compose configuration.' }
        return ($config -join [Environment]::NewLine | ConvertFrom-Json -ErrorAction Stop)
    } catch {
        # A parser or CLI error can contain a whole line from the credentials file.
        throw 'Compose could not read the project configuration. Check the local settings privately.'
    }
}

. (Join-Path $PSScriptRoot 'windows_engine.ps1')

function Test-LocalNode {
    return (Get-Command node -ErrorAction SilentlyContinue) -and
        (Get-Command npm.cmd -ErrorAction SilentlyContinue) -and
        ([int](& node -p 'process.versions.node.split(".")[0]') -ge 22)
}

function Get-FrontendPort([int]$ConfiguredPort) {
    try {
        $published = & docker compose port frontend 80 2>$null
        if ($LASTEXITCODE -eq 0 -and $published -match ':(\d+)$') {
            $runningPort = [int]$Matches[1]
            if ($runningPort -eq $ConfiguredPort -or ($ConfiguredPort -eq 3000 -and $runningPort -eq 3001)) {
                return $runningPort
            }
        }
    } catch {}
    $candidates = if ($ConfiguredPort -eq 3000) { 3000, 3001 } else { $ConfiguredPort }
    foreach ($port in $candidates) {
        if (-not (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue)) { return $port }
    }
    throw "Configured workbench ports are in use ($($candidates -join ', ')). Free a port and run setup again."
}

function Normalize-OracleDsn([string]$Raw) {
    $val = $Raw.Trim().Trim("'").Trim('"')
    $val = $val -replace '^(?i)jdbc:oracle:thin:@//', ''
    $val = $val -replace '^(?i)jdbc:oracle:thin:@', ''
    $val = $val -replace '^//', ''
    return $val.Trim()
}

function Read-OraclePrivateValue([string]$Prompt) {
    $secret = Read-Host $Prompt -AsSecureString
    $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
    try {
        return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer)
    } finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
        $secret.Dispose()
    }
}

function Format-EnvValue([string]$Value) {
    if ($Value -match '[\r\n\x00]') { throw 'Use single-line Oracle settings.' }
    if ($Value -match '[\s\$#"'']') {
        return "'" + $Value.Replace("'", "\'") + "'"
    }
    return $Value
}

function Test-OracleTcp([string]$Dsn) {
    $clean = Normalize-OracleDsn $Dsn
    if ($clean -match '^([^:/\s]+):(\d+)') {
        $oracleHost = $Matches[1]
        $oraclePort = [int]$Matches[2]
        $client = New-Object System.Net.Sockets.TcpClient
        try {
            $iar = $client.BeginConnect($oracleHost, $oraclePort, $null, $null)
            $ok = $iar.AsyncWaitHandle.WaitOne(3000, $false)
            if ($ok -and $client.Connected) {
                $client.EndConnect($iar)
                return @{ Ok = $true; Target = "${oracleHost}:${oraclePort}" }
            }
            return @{ Ok = $false; Target = "${oracleHost}:${oraclePort}" }
        } catch {
            return @{ Ok = $false; Target = "${oracleHost}:${oraclePort}" }
        } finally {
            $client.Close()
        }
    }
    return @{ Ok = $false; Target = '(unparsed DSN)' }
}

function Invoke-FrontendBuild($ProjectName, [string[]]$BuildOptions) {
    $assetsDir = Join-Path $PSScriptRoot 'frontend\src\assets'
    $hasReparse = $false
    if (Test-Path -LiteralPath $assetsDir) {
        $hasReparse = [bool](Get-ChildItem -LiteralPath $assetsDir -Recurse -Force -ErrorAction SilentlyContinue |
            Where-Object { $_.Attributes -band [System.IO.FileAttributes]::ReparsePoint } |
            Select-Object -First 1)
    }
    if (-not $hasReparse) {
        try {
            Invoke-Compose build @BuildOptions frontend
            return
        } catch {
            Write-Host '[WARN] BuildKit frontend build failed; retrying with legacy builder...'
        }
    } else {
        Write-Host '[INFO] OneDrive/reparse-point assets detected; building frontend with DOCKER_BUILDKIT=0.'
    }
    $prevBuildKit = $env:DOCKER_BUILDKIT
    $env:DOCKER_BUILDKIT = '0'
    try {
        $imageTag = "${ProjectName}-frontend:latest"
        $flags = @('-t', $imageTag)
        if ($BuildOptions -contains '--pull') { $flags += '--pull' }
        & docker build @flags (Join-Path $PSScriptRoot 'frontend')
        if ($LASTEXITCODE -ne 0) { throw 'Frontend Docker build failed. Review the preceding output.' }
    } finally {
        if ($null -eq $prevBuildKit) { Remove-Item Env:DOCKER_BUILDKIT -ErrorAction SilentlyContinue }
        else { $env:DOCKER_BUILDKIT = $prevBuildKit }
    }
}

function Set-OracleCredentials($Config, [switch]$Force) {
    if ($SkipPrompt) { return $false }
    if (-not $Force -and $Config.ORACLE_USER -and $Config.ORACLE_PASSWORD -and $Config.ORACLE_DSN) { return $false }
    $user = (Read-OraclePrivateValue 'Oracle read-only username (Enter to keep the existing PostgreSQL snapshot)').Trim()
    if (-not $user) { return $false }
    $password = Read-OraclePrivateValue 'Oracle password'
    if (-not $password) { throw 'Enter an Oracle password to configure live reporting.' }
    $existingDsn = Normalize-OracleDsn ([string]$Config.ORACLE_DSN)
    $promptDsn = if ($existingDsn) { 'Oracle DSN (Enter to keep the saved address)' } else { 'Oracle DSN (host:port/service_name or JDBC URL)' }
    $dsnRaw = Read-OraclePrivateValue $promptDsn
    $dsn = Normalize-OracleDsn $(if ($dsnRaw) { $dsnRaw } else { $existingDsn })
    if (-not $dsn) { throw 'Enter the Oracle DSN from DBeaver to configure live reporting.' }

    $settings = [ordered]@{ ORACLE_USER=$user; ORACLE_PASSWORD=$password; ORACLE_DSN=$dsn }
    $lines = @()
    if (Test-Path -LiteralPath $backendEnv) {
        $lines = @(Get-Content -LiteralPath $backendEnv -Encoding UTF8 | Where-Object { $_ -notmatch '^\s*(?:export\s+)?ORACLE_(USER|PASSWORD|DSN)\s*=' })
    }
    foreach ($key in $settings.Keys) {
        $lines += "$key=$(Format-EnvValue $settings[$key])"
    }
    Write-WorkstationSettings -Path $backendEnv -Lines $lines
    if (Test-Path -LiteralPath $rootEnv) {
        $stale = @(Get-Content -LiteralPath $rootEnv -Encoding UTF8 | Where-Object { $_ -match '^\s*(?:export\s+)?ORACLE_(USER|PASSWORD|DSN)\s*=' })
        if ($stale.Count -gt 0) {
            Write-Host '[WARN] Both settings files contain Oracle keys. Compose uses backend\.env. Remove obsolete credentials from the root .env.'
        }
    }
    Write-Host 'Oracle configuration saved to backend\.env with access restricted to this user.'
    return $true
}

function Initialize-Models($Config) {
    $localLlm = $DockerOllama -or $Config.LLM_BASE_URL -in @('http://host.docker.internal:11434/v1', 'http://ollama:11434/v1')
    $localEmbed = $DockerOllama -or $Config.EMBEDDING_BASE_URL -in @('http://host.docker.internal:11434/api/embed', 'http://ollama:11434/api/embed')
    if (-not ($localLlm -or $localEmbed)) { return }

    $base = 'http://127.0.0.1:11434'
    $managed = ($DockerOllama -or $Config.LLM_BASE_URL -eq 'http://ollama:11434/v1' -or
        $Config.EMBEDDING_BASE_URL -eq 'http://ollama:11434/api/embed' -or
        [bool](& docker compose ps --status running --quiet ollama))
    if (-not $managed) {
        try { $tags = Invoke-RestMethod "$base/api/tags" -TimeoutSec 3 } catch { $managed = $true }
    }

    if ($managed) {
        if ($Update) { Invoke-Compose pull ollama }
        Invoke-Compose up -d ollama
        if ($localLlm) { $env:LLM_BASE_URL = 'http://ollama:11434/v1' }
        if ($localEmbed) { $env:EMBEDDING_BASE_URL = 'http://ollama:11434/api/embed' }
        $list = Wait-For 'Container Ollama' {
            $output = & docker compose exec -T ollama ollama list 2>$null
            if ($LASTEXITCODE -eq 0) { $output }
        }
        $installed = @($list | Select-Object -Skip 1 | ForEach-Object { ($_ -split '\s+')[0] })
    } else {
        $installed = @($tags.models | ForEach-Object { $_.name })
    }
    $required = @()
    if ($localLlm) { $required += $Config.LLM_MODEL, $Config.LLM_ANSWER_MODEL }
    if ($localEmbed) { $required += $Config.EMBEDDING_MODEL }
    foreach ($model in ($required | Where-Object { $_ } | Select-Object -Unique)) {
        $tag = if ($model -match ':[^/]+$') { $model } else { $model + ':latest' }
        if ($tag -notin $installed) {
            Write-Host "Downloading Ollama model $tag..."
            if ($managed) {
                Invoke-Compose exec -T ollama ollama pull $tag
                continue
            }
            $body = @{ model = $tag; stream = $false } | ConvertTo-Json -Compress
            $pull = Invoke-RestMethod "$base/api/pull" -Method Post -ContentType 'application/json' -Body $body -TimeoutSec 3600
            if ($pull.status -ne 'success') { throw "Ollama did not install $tag." }
        }
    }
}

$mutexName = 'Local\Customer360Setup'
if ($env:COMPOSE_PROJECT_NAME -cmatch '^[a-z0-9][a-z0-9_-]{0,62}$') {
    $mutexName += '-' + $env:COMPOSE_PROJECT_NAME
}
$mutex = if ([Environment]::OSVersion.Platform -eq 'Win32NT') {
    New-Object System.Threading.Mutex($false, $mutexName)
} else {
    New-Object System.Threading.Mutex($false)
}
$acquired = $false
Push-Location $PSScriptRoot
try {
    try { $acquired = $mutex.WaitOne(0) } catch [System.Threading.AbandonedMutexException] { $acquired = $true }
    if (-not $acquired) { throw 'Customer 360 setup is already running.' }
    Write-Host 'Customer 360 setup'
    Write-Warning 'Legacy setup saves the Oracle username, password and DSN in plain text in backend\.env. The backend container and Docker administrators can read them. Use option 2 in the main launcher for a one-time import without saved Oracle credentials.'
    foreach ($part in @('backend/app/data/retrieval-v3.json.gz','backend/app/agents/intent-models.json.gz','backend/app/agents/scope-models.json.gz')) {
        if (-not (Test-Path -LiteralPath $part -PathType Leaf) -or (Get-Item -LiteralPath $part).Length -eq 0) {
            throw "Extract the entire project. Missing or empty $part"
        }
    }
    if ($CheckOnly) {
        if (-not (Test-Docker)) { throw 'Docker Linux engine is required. Run setup without -CheckOnly to start or install it.' }
        if ($Local -and (-not (Test-LocalNode))) { throw 'Local Vite mode requires Node.js 22 and npm.' }
        Assert-LocalDocker
        $null = Get-ComposeConfig
        Write-Host 'Docker and Compose prerequisites passed.'
        exit 0
    }

    foreach ($settingsPath in @($rootEnv,$backendEnv)) {
        if (Test-Path -LiteralPath $settingsPath) { Protect-WorkstationSettings $settingsPath }
    }
    Start-Docker
    Assert-LocalDocker
    if ($Local -and (-not (Test-LocalNode))) {
        Install-Tool 'OpenJS.NodeJS.LTS'
        if (-not (Test-LocalNode)) { throw 'Local Vite mode requires Node.js 22 or newer and npm. Reopen the launcher after Node.js setup.' }
    }
    $config = Get-ComposeConfig
    # Preserve credentials inherited from .env. Persist only missing settings
    # in the higher-priority local override to keep account tokens stable.
    $configuredKey = [string]$config.services.backend.environment.FLASK_SECRET_KEY
    if ($configuredKey.Length -lt 32) {
        $sessionKey = [Guid]::NewGuid().ToString('N') + [Guid]::NewGuid().ToString('N')
        $existing = @()
        if (Test-Path -LiteralPath $backendEnv) {
            $existing = @(Get-Content -LiteralPath $backendEnv -Encoding UTF8 | Where-Object { $_ -notmatch '^\s*(?:export\s+)?FLASK_SECRET_KEY\s*=' })
        }
        Write-WorkstationSettings -Path $backendEnv -Lines ($existing + "FLASK_SECRET_KEY=$sessionKey")
        $config = Get-ComposeConfig
    }
    [void](Set-OracleCredentials $config.services.backend.environment)
    $config = Get-ComposeConfig
    if ($config.services.backend.environment.ORACLE_DSN) {
        $tcp = Test-OracleTcp ([string]$config.services.backend.environment.ORACLE_DSN)
        if ($tcp.Ok) {
            Write-Host '[OK] The Oracle listener is reachable.'
        } else {
            Write-Host '[WARN] Could not confirm the Oracle listener. Check VPN or network access.'
        }
    }

    $existingBackendDir = $null
    $existingBackendLabels = & {
        $ErrorActionPreference = 'Continue'
        & docker inspect banking-flask-langgraph --format '{{json .Config.Labels}}' 2>$null
    }
    if ($LASTEXITCODE -eq 0 -and $existingBackendLabels) {
        $existingBackendDir = ($existingBackendLabels | ConvertFrom-Json).'com.docker.compose.project.working_dir'
    }

    if ($existingBackendDir -and ($existingBackendDir.TrimEnd('\') -ine $PSScriptRoot.TrimEnd('\'))) {
        $existingProject = ($existingBackendLabels | ConvertFrom-Json).'com.docker.compose.project'
        if ($existingProject -ne $config.name) {
            if ($existingProject -notin @('customer360', 'customer360-main')) {
                throw "Another Compose project owns the backend container in $existingBackendDir. Stop it there before starting this copy; its containers and volumes were preserved."
            }
            # Reuse legacy app project identity so extraction into a new folder keeps its volumes.
            $env:COMPOSE_PROJECT_NAME = $existingProject
            $config = Get-ComposeConfig
            Write-Host "Reusing Customer 360 project $existingProject and its existing data volumes."
        }
        Write-Host "Replacing this project's previous copy from $existingBackendDir; persistent volumes are preserved."
    }

    # The legacy identity volume and any unpersisted realm container are intentionally untouched.
    if ($Update) { Invoke-Compose pull postgres redis }
    Invoke-Compose up -d --wait --wait-timeout 120 postgres redis
    $enableModels = $WithModels -or $DockerOllama -or ($config.services.backend.environment.AGENT_LLM_ENABLED -eq 'true')
    if ($enableModels) {
        $env:AGENT_LLM_ENABLED = 'true'
        try { Initialize-Models $config.services.backend.environment }
        catch { Write-Host '[WARN] Optional language models unavailable. Using the eight local retrieval models.' }
    }

    Write-Host 'Building the workbench and preparing the report catalog...'
    if (-not $Local) {
        $configuredPort = ($config.services.frontend.ports | Where-Object { $_.target -eq 80 } | Select-Object -First 1).published
        $env:FRONTEND_PORT = [string](Get-FrontendPort $configuredPort)
    }
    $buildOptions = @()
    if ($Update) { $buildOptions = @('--pull') }
    Invoke-Compose build @buildOptions backend
    if (-not $Local) {
        $projectName = if ($config.name) { ([string]$config.name).ToLowerInvariant() } else { (Split-Path -Leaf $PSScriptRoot).ToLowerInvariant() }
        Invoke-FrontendBuild $projectName $buildOptions
    }
    Invoke-Compose up -d --no-deps --wait --wait-timeout 90 backend
    Invoke-Compose exec -T backend uv run --no-sync alembic upgrade head
    Invoke-Compose exec -T backend .venv/bin/python -m app.agents.deploy
    $hasStaff = & docker compose exec -T backend .venv/bin/python -c "from app.db.session import SessionLocal; from app.db.staff_models import Staff; print('READY' if SessionLocal().query(Staff.id).first() else 'EMPTY')"
    if ($LASTEXITCODE -ne 0) { throw 'Staff storage is unavailable.' }
    if (($hasStaff -join '') -notmatch 'READY') {
        if ($SkipPrompt) {
            Write-Host '[WARN] No accounts yet. Provision staff with the app.db.staff command in README.md.'
        } else {
            # Use the same explicit, least-privilege account prompts as the laptop installer.
            Invoke-Compose exec backend .venv/bin/python -c "from app.db.laptop_setup import first_user; first_user()"
        }
    }
    $oracleConfigured = $config.services.backend.environment.ORACLE_USER -and $config.services.backend.environment.ORACLE_PASSWORD -and $config.services.backend.environment.ORACLE_DSN
    if ($RefreshData -and -not $oracleConfigured) { throw 'An explicit refresh requires an Oracle source. The existing snapshot has been preserved.' }
    if ($config.services.backend.environment.REPORTING_BACKEND -eq 'postgres') {
        $snapshotReady = & docker compose exec -T backend uv run --no-sync python -c "from app.services.reporting_store import reporting_status; print('READY' if reporting_status().get('available') else 'MISSING')"
        if ($LASTEXITCODE -ne 0) { throw 'Could not check the local reporting snapshot.' }
        if (($snapshotReady -join '') -notmatch 'READY' -and -not $oracleConfigured) {
            throw 'No approved data source or existing snapshot. Configure Oracle or use the laptop setup to import an approved PostgreSQL export.'
        } elseif ($RefreshData -or ($snapshotReady -join '') -notmatch 'READY') {
            Write-Host 'Importing the Oracle reporting sources into local PostgreSQL; all rows are copied and counted before publishing...'
            Invoke-Compose exec -T backend uv run --no-sync python -m app.db.import_reporting
        } else {
            Write-Host 'Using the existing local reporting snapshot. Use -RefreshData to replace it from Oracle.'
        }
    }
    if ($enableModels) {
        try {
            if (-not $config.services.backend.environment.AGENT_LLM_MODELS) {
                Invoke-Compose exec -T backend .venv/bin/python -m app.agents.deploy --ollama
            }
        } catch { Write-Host '[WARN] Could not install optional Ollama tags. Local models remain available.' }
        $seedOptions = @()
        if ($Update) { $seedOptions = @('--force') }
        try {
            Invoke-Compose exec -T backend uv run --no-sync python -m app.db.seed_catalog @seedOptions
        } catch {
            Write-Host '[WARN] Catalog seed skipped (check that Ollama is running with bge-m3:latest for semantic fallback).'
        }

    }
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
    $session = Wait-For 'Staff sign-in' { Invoke-RestMethod "$appUrl/api/auth/me" -TimeoutSec 10 }
    if (-not $session.auth_enabled -or $session.demo_enabled -ne $false -or $session.demo_only -ne $false) {
        throw 'Expected a staff-only sign-in. Check the Compose project before continuing.'
    }
    $health = Wait-For 'Workbench API' { Invoke-RestMethod "$appUrl/api/health" -TimeoutSec 10 }
    if ($health.release -ne '2026.12.24.2') {
        throw 'The workbench URL is serving an older API. Check the Compose project and frontend port, then rerun setup from this extracted folder.'
    }
    if ($health.status -ne 'ok' -or $health.services.postgres -notlike 'connected*' -or $health.services.redis -ne 'connected') {
        throw 'The workbench API did not confirm that Postgres and Redis are connected.'
    }
    if ($enableModels) {
    try {
        $null = Wait-For 'Qwen and BGE-M3' {
            $status = & docker compose exec -T backend .venv/bin/python -c "from app.services.model_service import check_embedding_health,check_llm_health;print(check_llm_health().startswith('online') and check_embedding_health().startswith('online'))"
            $LASTEXITCODE -eq 0 -and ($status -join '') -match 'True'
        } 40
    } catch {
        Write-Host '[WARN] Model check timed out; approved reporting queries and deterministic concept Q&A still work.'
    }
    }
    if ($health.services.reporting_backend -eq 'postgres') {
        if ($health.services.reporting -notlike 'connected*') {
            throw 'No reporting snapshot is available. Check the approved Oracle connection and run -RefreshData.'
        } else {
            Write-Host "Local PostgreSQL reporting is ready. Snapshot: $($health.services.snapshot_at)."
        }
    } elseif ($health.services.oracle -eq 'not configured') {
        throw 'Live reporting needs an approved read-only Oracle account. Configure it before starting the workbench.'
    } elseif ($health.services.oracle -notlike 'connected*') {
        Write-Host '[WARN] Oracle did not confirm connectivity.'
        if ($health.services.oracle -match 'ORA-01017') {
            Write-Host "       ORACLE_USER or ORACLE_PASSWORD in $backendEnv was rejected by Oracle."
        } elseif ($health.services.oracle -match 'ORA-12514|ORA-12541|DPY-6005') {
            Write-Host '       Check ORACLE_DSN (host:port/service_name) and VPN/network access.'
        }
        if (-not $SkipPrompt) {
            $retry = Read-Host 'Update Oracle credentials in backend\.env and reconnect now? [y/N]'
            if ($retry -match '^(y|yes)$') {
                if (Set-OracleCredentials $config.services.backend.environment -Force) {
                    Invoke-Compose up -d --no-deps --force-recreate --wait --wait-timeout 90 backend
                    $health = Wait-For 'Workbench API' { Invoke-RestMethod "$appUrl/api/health" -TimeoutSec 10 }
                    Write-Host 'Rechecked Oracle connectivity.'
                }
            }
        }
        if ($health.services.oracle -notlike 'connected*') {
            throw 'Live Oracle verification failed. Check the approved credentials and network connection, then rerun setup.'
        }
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
