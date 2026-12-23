# Windows launcher for the Customer 360 workbench.
param(
    [switch]$CheckOnly,
    [switch]$Local,
    [switch]$SkipPrompt,
    [switch]$Update,
    [switch]$RefreshData,
    [switch]$NoBrowser,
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

function Initialize-Wsl {
    $wsl = Join-Path $env:SystemRoot 'System32\wsl.exe'
    if (-not (Test-Path -LiteralPath $wsl)) { throw 'WSL 2 is required. Install it through Windows and run setup again.' }
    $version = ''
    try { $version = ((& $wsl --version 2>$null) -join ' ').Replace([string][char]0, '') } catch {}
    $platform = Get-CimInstance Win32_OptionalFeature -Filter "Name='VirtualMachinePlatform'" -ErrorAction SilentlyContinue
    $arguments = if ($platform.InstallState -eq 2 -or $version -notmatch ':\s*(\d+\.\d+\.\d+(?:\.\d+)?)') {
        @('--install', '--no-distribution', '--no-launch')
    } elseif ([version]$Matches[1] -lt [version]'2.1.5') {
        @('--update')
    } else { return }

    Write-Host 'Preparing WSL 2 for Docker Desktop. Approve the Windows administrator prompt to continue.'
    $setup = Start-Process -FilePath $wsl -ArgumentList $arguments -Verb RunAs -WindowStyle Hidden -Wait -PassThru
    if ($setup.ExitCode -in 1641, 3010) { throw 'Windows needs to restart to finish WSL 2 setup. Restart and open this launcher again.' }
    if ($setup.ExitCode -ne 0) { throw "WSL 2 setup exited with code $($setup.ExitCode). Check Windows virtualization and WSL requirements." }
}

function Start-Docker {
    if (Test-Docker) { return }
    $locations = @(
        (Join-Path $env:ProgramFiles 'Docker\Docker\Docker Desktop.exe'),
        (Join-Path $env:LOCALAPPDATA 'Programs\DockerDesktop\Docker Desktop.exe')
    )
    $desktop = $locations | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if ($desktop -or -not (Get-Command docker -ErrorAction SilentlyContinue)) { Initialize-Wsl }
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

function Format-EnvValue([string]$Value) {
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
    $user = (Read-Host 'Oracle read-only username (press Enter for demo mode)').Trim()
    if (-not $user) { return $false }
    $secret = Read-Host 'Oracle password' -AsSecureString
    if (-not $secret.Length) { throw 'Enter an Oracle password to configure live reporting.' }
    $existingDsn = Normalize-OracleDsn ([string]$Config.ORACLE_DSN)
    $promptDsn = if ($existingDsn) { "Oracle DSN [$existingDsn] (host:port/service_name or DBeaver JDBC URL)" } else { 'Oracle DSN from DBeaver (host:port/service_name or JDBC URL)' }
    $dsnRaw = Read-Host $promptDsn
    $dsn = Normalize-OracleDsn $(if ($dsnRaw) { $dsnRaw } else { $existingDsn })
    if (-not $dsn) { throw 'Enter the Oracle DSN from DBeaver to configure live reporting.' }

    # Always write Oracle credentials to backend/.env (highest priority in Compose).
    if (-not (Test-Path -LiteralPath $backendEnv) -and (Test-Path -LiteralPath '.env.example')) {
        Copy-Item -LiteralPath '.env.example' -Destination $backendEnv
    }
    $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
    try {
        $settings = [ordered]@{
            ORACLE_USER = $user
            ORACLE_PASSWORD = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer)
            ORACLE_DSN = $dsn
        }
        $existingLines = if (Test-Path -LiteralPath $backendEnv) {
            @(Get-Content -LiteralPath $backendEnv -Encoding UTF8 | Where-Object { $_ -notmatch '^\s*(?:export\s+)?ORACLE_(USER|PASSWORD|DSN)\s*=' })
        } else {
            @()
        }
        $lines = @($existingLines)
        foreach ($key in $settings.Keys) {
            $lines += "$key=$(Format-EnvValue $settings[$key])"
        }
        [System.IO.File]::WriteAllLines($backendEnv, [string[]]$lines, (New-Object System.Text.UTF8Encoding($false)))
    } finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
    }
    if (Test-Path -LiteralPath $rootEnv) {
        $stale = @(Get-Content -LiteralPath $rootEnv -Encoding UTF8 | Where-Object { $_ -match '^\s*(?:export\s+)?ORACLE_(USER|PASSWORD|DSN)\s*=' })
        if ($stale.Count -gt 0) {
            Write-Host "[WARN] Root .env also contains ORACLE_* keys. backend\.env now takes precedence in Compose; consider removing ORACLE_* from root .env."
        }
    }
    Write-Host "Oracle configuration saved locally to $backendEnv"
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
$mutex = New-Object System.Threading.Mutex($false, $mutexName)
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
    [void](Set-OracleCredentials $config.services.backend.environment)
    $config = Get-ComposeConfig
    if ($config.services.backend.environment.ORACLE_DSN) {
        $tcp = Test-OracleTcp ([string]$config.services.backend.environment.ORACLE_DSN)
        if ($tcp.Ok) {
            Write-Host "[OK] Oracle TCP reachable: $($tcp.Target)"
        } else {
            Write-Host "[WARN] Oracle TCP not reachable right now: $($tcp.Target) (check VPN or network access)."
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

    $existingRealm = & docker compose ps --all --quiet keycloak
    if ($existingRealm) {
        $mounts = & docker inspect $existingRealm --format '{{json .Mounts}}' | ConvertFrom-Json
        if (-not ($mounts | Where-Object { $_.Destination -eq '/opt/keycloak/data' })) {
            throw 'Keycloak still uses legacy unpersisted storage. Back up and migrate its data as described in the README before updating.'
        }
    }

    Write-Host 'Checking existing project containers; recreating services while preserving database, login, and model volumes...'
    Invoke-Compose --profile '*' down --remove-orphans
    Write-Host 'Starting Postgres, Redis, Keycloak, and the model service...'
    if ($Update) { Invoke-Compose pull postgres redis keycloak }
    Invoke-Compose up -d --wait --wait-timeout 120 postgres redis keycloak
    $issuer = $config.services.keycloak.environment.KC_HOSTNAME.TrimEnd('/')
    $null = Wait-For 'Keycloak banking realm' {
        (Invoke-RestMethod "$issuer/realms/banking/.well-known/openid-configuration" -TimeoutSec 4).authorization_endpoint
    }
    # Realm imports do not update an existing persisted realm.
    Invoke-Compose exec -T keycloak /bin/bash -c '/opt/keycloak/bin/kcadm.sh config credentials --server http://localhost:8080 --realm master --user "$KC_BOOTSTRAP_ADMIN_USERNAME" --password "$KC_BOOTSTRAP_ADMIN_PASSWORD" >/dev/null && /opt/keycloak/bin/kcadm.sh update realms/banking -s accessTokenLifespan=3600 -s ssoSessionIdleTimeout=3600 -s ssoSessionMaxLifespan=3600'
    Initialize-Models $config.services.backend.environment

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
    if ($config.services.backend.environment.REPORTING_BACKEND -eq 'postgres') {
        $snapshotReady = & docker compose exec -T backend uv run --no-sync python -c "from app.services.reporting_store import reporting_status; print('READY' if reporting_status().get('available') else 'MISSING')"
        if ($LASTEXITCODE -ne 0) { throw 'Could not check the local reporting snapshot.' }
        if ($RefreshData -or ($snapshotReady -join '') -notmatch 'READY') {
            Write-Host 'Importing the Oracle reporting sources into local PostgreSQL; all rows are copied and counted before publishing...'
            Invoke-Compose exec -T backend uv run --no-sync python -m app.db.import_reporting
        } else {
            Write-Host 'Using the existing local reporting snapshot. Use -RefreshData to replace it from Oracle.'
        }
    }
    $seedOptions = @()
    if ($Update) { $seedOptions = @('--force') }
    try {
        Invoke-Compose exec -T backend uv run --no-sync python -m app.db.seed_catalog @seedOptions
    } catch {
        Write-Host '[WARN] Catalog seed skipped (check that Ollama is running with bge-m3:latest for semantic fallback).'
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
    $health = Wait-For 'Workbench API' { Invoke-RestMethod "$appUrl/api/health" -TimeoutSec 10 }
    if ($health.release -ne '2026.12.23.5') {
        throw 'The workbench URL is serving an older API. Check the Compose project and frontend port, then rerun setup from this extracted folder.'
    }
    if ($health.status -ne 'ok' -or $health.services.postgres -notlike 'connected*' -or $health.services.redis -ne 'connected') {
        throw 'The workbench API did not confirm that Postgres and Redis are connected.'
    }
    try {
        $null = Wait-For 'Qwen and BGE-M3' {
            $status = Invoke-RestMethod "$appUrl/api/health/model" -TimeoutSec 16
            $status.llm -like 'online*' -and $status.embedding -like 'online*'
        } 40
    } catch {
        Write-Host '[WARN] Model check timed out; approved reporting queries and deterministic concept Q&A still work.'
    }
    if ($health.services.reporting_backend -eq 'postgres') {
        if ($health.services.reporting -notlike 'connected*') {
            throw 'The local PostgreSQL reporting snapshot is unavailable. Run setup with -RefreshData and a working Oracle connection.'
        }
        Write-Host "Local PostgreSQL reporting is ready. Snapshot: $($health.services.snapshot_at). Oracle is used only for refreshes."
    } elseif ($health.services.oracle -eq 'not configured') {
        Write-Host 'Demo mode is available. Approved Oracle credentials enable live reports.'
    } elseif ($health.services.oracle -notlike 'connected*') {
        Write-Host "[WARN] Oracle status: $($health.services.oracle)"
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
                    Write-Host "Updated Oracle status: $($health.services.oracle)"
                }
            }
        }
        if ($health.services.oracle -notlike 'connected*') {
            Write-Host '[WARN] Launching in Demo-capable mode. Fix Oracle credentials/VPN and re-run setup_and_run.bat.'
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
