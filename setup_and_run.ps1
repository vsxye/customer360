# Windows 11. Use a clean, extracted project directory.
[CmdletBinding()]
param(
    [ValidateSet('Menu','Resume','PostgreSQL','Dump','Oracle','Legacy','Stage','OracleCheck')][string]$Source='Menu',
    [ValidateSet('Search','Lite','Full')][string]$ModelProfile,
    [string]$DumpPath,
    [string]$SourceSchema,
    [string]$AsOf,
    [long]$ExpectedRows=0,
    [ValidateRange(1,65535)][int]$Port=3300,
    [switch]$CheckOnly, [switch]$Offline, [switch]$WithModels,
    [switch]$NoBrowser, [switch]$Rebuild, [switch]$Stop,
    [switch]$Local, [switch]$SkipPrompt, [switch]$Update,
    [switch]$RefreshData, [switch]$DockerOllama
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'windows_engine.ps1')

function Invoke-LaptopDocker {
    & docker @args
    if ($LASTEXITCODE -ne 0) { throw "Docker $($args[0]) failed. Check the message above. The local database volume is preserved." }
}
function Invoke-LaptopCompose {
    Invoke-LaptopDocker compose @composeArgs @args
}
function New-LaptopKey {
    $rng=[Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $bytes=New-Object byte[] 32
        $rng.GetBytes($bytes)
        return [BitConverter]::ToString($bytes).Replace('-', '').ToLowerInvariant()
    } finally { $rng.Dispose() }
}
function Read-LaptopKeys([string]$Path) {
    # Validate before Compose parses the file. Never echo malformed settings.
    Protect-WorkstationSettings $Path
    $keys=@{}
    foreach ($line in [IO.File]::ReadAllLines($Path)) {
        if ($line -cnotmatch '^(C360_(?:LOCAL_DB_KEY|LOCAL_SESSION_KEY|RUNTIME_PASSWORD))=([0-9a-f]{64})\z' -or
            $keys.ContainsKey($Matches[1]) -or $keys.ContainsValue($Matches[2])) {
            throw 'Use the original generated .laptop.local with distinct keys.'
        }
        $keys[$Matches[1]]=$Matches[2]
    }
    if (-not ($keys.C360_LOCAL_DB_KEY -and $keys.C360_LOCAL_SESSION_KEY)) {
        throw 'Missing laptop keys. Restore the original .laptop.local.'
    }
    return $keys
}
function Confirm-LaptopImage([string]$Tag, [string]$BuildService) {
    $image=Invoke-LaptopDocker image ls --quiet $Tag
    if ($image -and (-not $Rebuild -or -not $BuildService)) { return }
    if ($Offline) { throw "Required image is absent in offline mode: $Tag. Load the staged images first." }
    if ($BuildService) { Invoke-LaptopCompose build $BuildService }
    else { Invoke-LaptopDocker pull $Tag }
}
function Import-LocalDump {
    if (-not $DumpPath) {
        $DumpPath=(Read-Host 'Path to the trusted pg_dump file on this laptop').Trim().Trim('"')
    }
    $sourceFile=Get-Item -LiteralPath $DumpPath -ErrorAction Stop
    if ($sourceFile.PSIsContainer -or $sourceFile.Length -lt 1 -or $sourceFile.Name -notmatch '\.(sql(\.gz)?|dump|backup|tar|pgdump|bak)$') {
        throw 'Choose a pg_dump custom/tar archive or a .sql or .sql.gz plain dump of a single database.'
    }
    if ($sourceFile.FullName -match '[,\r\n]') { throw 'Move the dump to a path without commas or line breaks.' }
    $name='c360-restore-'+[Guid]::NewGuid().ToString('N')
    $password=New-LaptopKey
    $oldPg=$env:POSTGRES_PASSWORD
    $oldDsn=$env:C360_SOURCE_DSN
    $started=$false
    try {
        $env:POSTGRES_PASSWORD=$password
        Write-Host 'Restoring the trusted dump into an isolated temporary PostgreSQL container.'
        $volume=$sourceFile.FullName + ':/input/export:ro'
        $null=Invoke-LaptopCompose run --rm -d --no-deps --pull never --name $name -v $volume -e POSTGRES_PASSWORD restore
        $started=$true
        $env:POSTGRES_PASSWORD=$oldPg
        $null=Wait-For 'Temporary PostgreSQL database' {
            & docker exec -u postgres $name pg_isready -h 127.0.0.1 -U postgres -d incoming *> $null
            $LASTEXITCODE -eq 0
        } 180
        # Keep dump text out of the console and command line. No host-side pipe
        # or PowerShell string conversion is applied to binary data.
        if ($sourceFile.Name -match '\.sql\.gz$') {
            $restore=@('bash','-o','pipefail','-c','gzip -dc /input/export | psql -X -q -v ON_ERROR_STOP=1 -U postgres -d incoming')
        } elseif ($sourceFile.Name -match '\.sql$') {
            $restore=@('psql','-X','-q','-v','ON_ERROR_STOP=1','-U','postgres','-d','incoming','-f','/input/export')
        } else {
            $restore=@('pg_restore','--no-owner','--no-privileges','--exit-on-error','-U','postgres','-d','incoming','/input/export')
        }
        & docker exec -u postgres $name @restore *> $null
        if ($LASTEXITCODE -ne 0) { throw 'Restore failed before import. Check dump format, free Docker storage, PostgreSQL version, extensions and owner references. For a fresh pg_dump use custom format without owner or grants.' }
        $env:C360_SOURCE_DSN="postgresql://postgres:$password@$name/incoming"
        Invoke-LaptopCompose run --rm -T --no-deps --pull never -e C360_SOURCE_DSN local-reader @importArgs
    } finally {
        $env:POSTGRES_PASSWORD=$oldPg
        $env:C360_SOURCE_DSN=$oldDsn
        if ($started) { Invoke-LaptopDocker stop $name | Out-Null }
    }
}
function Start-LaptopModels {
    Confirm-LaptopImage 'ollama/ollama:0.40.25' ''
    $bases=@('qwen2.5:3b','bge-m3:latest')
    if ($ModelProfile -eq 'Full') { $bases+=@('qwen2.5:7b') }
    $reuse=(Test-Path -LiteralPath $modelFile) -and ([IO.File]::ReadAllText($modelFile) -eq $modelStamp) -and -not $Rebuild
    if ($reuse) {
        Invoke-LaptopCompose up -d --no-build --pull never --wait --wait-timeout 180 ollama
        $tags=Invoke-LaptopCompose exec -T ollama ollama list
        $missing=($bases+@('c360-customer-360:v1','c360-rm:v1','c360-ceo:v1','c360-cfo:v1','c360-head-of-business:v1','c360-marketing:v1','c360-credit:v1','c360-agency-banking:v1')) | Where-Object { -not ($tags -match ('^'+[regex]::Escape($_)+'(?:\s|$)')) }
        if (-not $missing) {
            Invoke-LaptopCompose run --rm -T --no-deps --pull never maintenance /app/.venv/bin/python -m app.db.seed_catalog
            Write-Host 'Using the installed local model profiles.'
            return
        }
    }
    # All profiles share the same specialist tags. A failed rebuild may leave
    # some tags on the old base. Keep the API stopped until validation succeeds.
    Invoke-LaptopCompose stop frontend backend
    Write-WorkstationSettings -Path $modelFile -Lines ('pending-'+$ModelProfile) -Marker
    if (-not $Offline) {
        $downloader=@('--file','compose.laptop-download.yml')
        # Stop the private server while the model-only container writes to its volume.
        Invoke-LaptopCompose stop ollama
        try {
            Invoke-LaptopCompose @downloader up -d --no-build --pull never --wait --wait-timeout 180 downloader
            $tags=Invoke-LaptopCompose @downloader exec -T downloader ollama list
            foreach ($model in $bases) {
                if (-not ($tags -match ('^'+[regex]::Escape($model)+'(?:\s|$)'))) {
                    Invoke-LaptopCompose @downloader exec -T downloader ollama pull $model
                }
            }
        } finally {
            Invoke-LaptopCompose @downloader rm -s -f downloader
        }
    }
    Invoke-LaptopCompose up -d --no-build --pull never --wait --wait-timeout 180 ollama
    Invoke-LaptopCompose run --rm -T --no-deps --pull never -e APP_ENV=production maintenance /app/.venv/bin/python -m app.agents.bootstrap_models --offline
}

$lock=if ([Environment]::OSVersion.Platform -eq 'Win32NT') {
    New-Object System.Threading.Mutex($false,'Local\Customer360LaptopSetup')
} else {
    New-Object System.Threading.Mutex($false)
}
$locked=$false
$savedEnvironment=@{}
$composeArgs=$null
Push-Location -LiteralPath $PSScriptRoot
try {
    try { $locked=$lock.WaitOne(0) } catch [System.Threading.AbandonedMutexException] { $locked=$true }
    if (-not $locked) { throw 'Another Customer 360 setup is active.' }
    if ($WithModels -and $ModelProfile -and $ModelProfile -ne 'Full') { throw 'Use either -WithModels for Full or -ModelProfile for your chosen tier.' }
    if ($Source -eq 'Legacy' -or $Local -or $SkipPrompt -or $Update -or $RefreshData -or $DockerOllama) {
        if ($Source -notin @('Legacy','Menu') -or $Offline -or $DumpPath -or $Stop) { throw 'Use the legacy flags only with -Source Legacy.' }
        & (Join-Path $PSScriptRoot 'setup_oracle.ps1') -Local:$Local -SkipPrompt:$SkipPrompt -Update:$Update -RefreshData:$RefreshData -NoBrowser:$NoBrowser -WithModels:$WithModels -DockerOllama:$DockerOllama -CheckOnly:$CheckOnly
        exit $LASTEXITCODE
    }
    if ($Offline -and $Rebuild) { throw 'Rebuilding requires the connected staging environment.' }
    if ($ExpectedRows -lt 0 -or ($SourceSchema -and $SourceSchema -notmatch '^[a-zA-Z_][a-zA-Z_0-9$#]{0,127}$')) { throw 'Use a valid schema name and positive row count.' }
    if ($AsOf -and $AsOf -notmatch '^\d{4}-\d{2}-\d{2}$') { throw 'The date must have YYYY-MM-DD format.' }
    if ($DumpPath -and $Source -eq 'Menu') { $Source='Dump' }
    if ($DumpPath -and $Source -ne 'Dump') { throw 'Use -Source Dump together with -DumpPath.' }
    $file=Join-Path $PSScriptRoot '.laptop.local'
    $modelFile=Join-Path $PSScriptRoot '.laptop-models.local'
    $readyFile=Join-Path $PSScriptRoot '.laptop-ready.local'
    $interactive=$Source -eq 'Menu' -and -not $CheckOnly -and -not $Stop
    if ($interactive) {
        Write-Host 'Customer 360  |  Windows workstation'
        Write-Host '1  Open my existing local reporting snapshot'
        Write-Host '2  Copy the approved company Oracle sources into local PostgreSQL'
        Write-Host '3  Copy from an existing PostgreSQL database'
        Write-Host '4  Restore a trusted PostgreSQL dump into a temporary database and import'
        Write-Host '5  Check local prerequisites without accessing a database'
        Write-Host '6  Existing Oracle setup and legacy volumes'
        Write-Host '7  Prepare this laptop now without connecting to the company database'
        Write-Host '8  Test Oracle sign-in and all 24 reporting sources without copying rows'
        Write-Host '9  Open the Windows On-Screen Keyboard and return to this menu'
        if (Test-Path -LiteralPath (Join-Path $PSScriptRoot '.laptop-ready.local')) {
            $defaultChoice='1'
            $label='open the local copy without refreshing'
        } elseif ($Offline) {
            $defaultChoice='5'
            $label='check local prerequisites'
        } else {
            $defaultChoice='8'
            $label='check Oracle access without copying rows'
        }
        do {
            $selection=(Read-Host "Choose 1 to 8, or 9 for the keyboard (Enter to $label)").Trim()
            if ($selection -eq '9') { Open-WorkstationKeyboard }
        } while ($selection -eq '9')
        if (-not $selection) { $selection=$defaultChoice }
        $Source=@{'1'='Resume';'2'='Oracle';'3'='PostgreSQL';'4'='Dump';'5'='Menu';'6'='Legacy';'7'='Stage';'8'='OracleCheck'}[$selection]
        if (-not $Source) { throw 'Choose an option from the list.' }
        if ($selection -eq '5') { $CheckOnly=$true }
        if ($Source -eq 'Legacy') {
            if ($Offline) { throw 'Legacy setup does not support offline builds.' }
            & (Join-Path $PSScriptRoot 'setup_oracle.ps1') -NoBrowser:$NoBrowser -WithModels:$WithModels
            exit $LASTEXITCODE
        }
    }
    if ($Source -in @('Oracle','OracleCheck') -and $AsOf) { throw 'Oracle captures its own snapshot timestamp. Omit -AsOf.' }
    if ($Offline -and $Source -in @('Oracle','OracleCheck','PostgreSQL')) { throw 'Offline mode cannot refresh an external source. Select Resume or Dump.' }
    # Keep external source credentials and Compose overrides out of every
    # private Docker call, including build and model provisioning.
    foreach ($item in Get-ChildItem Env:) {
        if ($item.Name -match '^(C360_|COMPOSE_|ORACLE_|POSTGRES_)') {
            $savedEnvironment[$item.Name]=$item.Value
            [Environment]::SetEnvironmentVariable($item.Name,$null)
        }
    }
    if (-not $CheckOnly) {
        foreach ($marker in @($modelFile,$readyFile)) {
            if (Test-Path -LiteralPath $marker) { Protect-WorkstationSettings $marker }
        }
    }
    # The local retrievers and intent models are used even in the Search tier.
    # Catch incomplete extractions before prompting for credentials or changing Docker.
    if (-not $Stop) {
        foreach ($part in @('backend/app/data/retrieval-v3.json.gz','backend/app/agents/intent-models.json.gz','backend/app/agents/scope-models.json.gz')) {
            if (-not (Test-Path -LiteralPath $part -PathType Leaf) -or (Get-Item -LiteralPath $part).Length -eq 0) {
                throw "Extract the entire project. Missing or empty $part"
            }
        }
    }
    if (-not (Test-Docker)) {
        if ($CheckOnly -or $Offline -or $Stop) { throw 'Start Docker Desktop with Linux containers first.' }
        if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
            if ((Read-Host 'Docker Desktop is required. Install it and prepare WSL via Windows? [y/N]') -notmatch '^(y|yes)$') {
                throw 'Install Docker Desktop through your approved software channel and run setup again.'
            }
        }
        Start-Docker
    }
    $null=Invoke-LaptopDocker compose version
    Assert-LocalDocker
    # A fresh bank workspace runs local Qwen and PostgreSQL. Keep explicit
    # Search installations and legacy model stamps on their selected tiers.
    $prior=$null
    if (-not $CheckOnly -and (Test-Path -LiteralPath $modelFile)) {
        $saved=[IO.File]::ReadAllText($modelFile)
        if ($saved -match '-Lite$') { $prior='Lite' }
        elseif ($saved -match '-Search$') { $prior='Search' }
        else { $prior='Full' }
    }
    if ($WithModels) { $ModelProfile='Full' }
    if (-not $ModelProfile -and $interactive -and -not $CheckOnly -and $Source -ne 'OracleCheck' -and -not $prior) {
        Write-Host '1  Search   Local retrieval, intent and scope models. Best for low memory.'
        Write-Host '2  Lite     Qwen 3B plus BGE-M3 for local routing and explanations.'
        Write-Host '3  Full     Qwen 7B for routing, Qwen 3B for explanations, BGE-M3.'
        Write-Host 'Lite and Full require staged weights or an initial download of several GB.'
        $choice=(Read-Host 'Model profile [2 - Lite]').Trim()
        if ($choice) {
            $ModelProfile=@{'1'='Search';'2'='Lite';'3'='Full'}[$choice]
            if (-not $ModelProfile) { throw 'Choose a listed model profile.' }
        }
    }
    if (-not $ModelProfile) { $ModelProfile=if ($prior) { $prior } else { 'Lite' } }
    $WithModels=$ModelProfile -ne 'Search'
    $modelStamp='2026.12.24.2-'+$ModelProfile
    Write-Host "Local model profile: $ModelProfile"

    $env:C360_LOCAL_PORT=[string]$Port
    $composeArgs=@('--project-name','customer360-laptop','--env-file',$file,'--file','compose.laptop.yml')
    if ($WithModels -or ($Stop -and $prior -ne 'Search')) { $composeArgs+=@('--file','compose.laptop-models.yml') }
    if ($ModelProfile -eq 'Lite') { $composeArgs+=@('--file','compose.laptop-lite.yml') }
    if ($Source -in @('Oracle','OracleCheck','PostgreSQL','Dump') -or $CheckOnly) { $composeArgs+=@('--file','compose.laptop-import.yml') }
    if ($CheckOnly) {
        foreach ($part in @('backend/app/db/import_export.py','backend/app/db/laptop_setup.py','backend/app/db/oracle_refresh.py','frontend/package-lock.json')) {
            if (-not (Test-Path -LiteralPath $part -PathType Leaf)) { throw "Extract the entire project. Missing $part" }
        }
        # This local prerequisite check never reads an existing private file.
        $composeArgs[3]='.env.example'
        $env:C360_LOCAL_DB_KEY=New-LaptopKey
        $env:C360_LOCAL_SESSION_KEY=New-LaptopKey
        $env:C360_RUNTIME_PASSWORD=New-LaptopKey
        Invoke-LaptopCompose config --quiet
        Write-Host 'Prerequisites and laptop configuration passed. No services or database were changed.'
        if ($interactive) { [void](Read-Host 'Press Enter to close') }
        exit 0
    }
    if (-not (Test-Path -LiteralPath $file)) {
        if ($Source -in @('Resume','Menu') -or $Stop) { throw 'No local settings found. For a new setup choose a data source. For an existing installation restore .laptop.local.' }
        if (Invoke-LaptopDocker volume ls --quiet --filter name=customer360-laptop_local_data) { throw 'Existing laptop database found. Restore .laptop.local from the original folder before running setup.' }
        $keys=@(('C360_LOCAL_DB_KEY='+(New-LaptopKey)),('C360_LOCAL_SESSION_KEY='+(New-LaptopKey)),('C360_RUNTIME_PASSWORD='+(New-LaptopKey)))
        Write-WorkstationSettings -Path $file -Lines $keys -New
    }
    $existingKeys=Read-LaptopKeys $file
    if (-not $existingKeys.C360_RUNTIME_PASSWORD) {
        # Older installations have two keys. Keep both unchanged on upgrade.
        if ($Stop) {
            # Supply a placeholder only to render Compose's stop configuration.
            $env:C360_RUNTIME_PASSWORD=New-LaptopKey
        } else {
            $keys=@([IO.File]::ReadAllLines($file)) + ('C360_RUNTIME_PASSWORD='+(New-LaptopKey))
            Write-WorkstationSettings -Path $file -Lines $keys
        }
    }
    Invoke-LaptopCompose config --quiet
    if ($Stop) { Invoke-LaptopCompose stop; exit 0 }
    Confirm-LaptopImage 'pgvector/pgvector:pg17' ''
    Confirm-LaptopImage 'customer360-laptop-backend:2026.12.24.2' 'backend'
    if ($Source -eq 'OracleCheck') {
        Invoke-LaptopCompose up -d --wait --wait-timeout 180 --no-build --pull never postgres
        $checkArgs=@('--check-only')
        if ($ExpectedRows) { $checkArgs+=@('--expected-rows',[string]$ExpectedRows) }
        if ($SourceSchema) { $checkArgs+=@('--source-schema',$SourceSchema) }
        Invoke-LaptopCompose run --rm --no-deps --pull never oracle-reader @checkArgs
        if ($interactive) { [void](Read-Host 'Review the Oracle checks above. Press Enter to close') }
        exit 0
    }
    Confirm-LaptopImage 'redis:7-alpine' ''
    Confirm-LaptopImage 'customer360-laptop-frontend:2026.12.24.2' 'frontend'
    Invoke-LaptopCompose up -d --wait --wait-timeout 180 --no-build --pull never postgres redis
    $boot=@('run','--rm','--no-deps','--pull','never','maintenance','/app/.venv/bin/python','-m')
    Invoke-LaptopCompose @boot app.db.laptop_setup prepare
    Invoke-LaptopCompose @boot app.agents.deploy
    if ($WithModels) {
        Start-LaptopModels
    } elseif ($prior -in @('Lite','Full')) {
        Invoke-LaptopCompose stop frontend backend
        Invoke-LaptopCompose --file compose.laptop-models.yml stop ollama
    }
    Write-WorkstationSettings -Path $modelFile -Lines $modelStamp -Marker
    if ($Source -eq 'Stage') {
        Write-Host 'Setup and local model checks passed. No company connection was made.'
        Write-Host 'On the approved company network choose 8 to check Oracle, then 2 to import.'
        if ($interactive) { [void](Read-Host 'Press Enter to close') }
        exit 0
    }
    if ($Source -in @('Oracle','PostgreSQL','Dump')) {
        # Keep the old server from accepting requests while changing the reporting generation.
        Invoke-LaptopCompose stop frontend backend
    }
    $importArgs=@()
    if ($ExpectedRows) { $importArgs+=@('--expected-rows',[string]$ExpectedRows) }
    if ($SourceSchema) { $importArgs+=@('--source-schema',$SourceSchema) }
    if ($AsOf) { $importArgs+=@('--as-of',$AsOf) }
    if ($Source -eq 'Dump') {
        Import-LocalDump
    } elseif ($Source -eq 'PostgreSQL') {
        Write-Host 'Enter the authorized source DSN privately. Use host.docker.internal to reach PostgreSQL on this PC.'
        Invoke-LaptopCompose run --rm --no-deps --pull never external-reader --prompt-source-dsn @importArgs
    } elseif ($Source -eq 'Oracle') {
        # The reader validates the read-only session, all projections and counts
        # before copying. Reuse that session so credentials are requested once.
        Write-Host 'Checking Oracle access and all 24 reporting sources before copying rows.'
        Invoke-LaptopCompose run --rm --no-deps --pull never oracle-reader @importArgs
    }
    Invoke-LaptopCompose @boot app.db.laptop_setup verify
    Invoke-LaptopCompose @boot app.db.laptop_role
    Invoke-LaptopCompose up -d --wait --wait-timeout 180 --no-build --pull never backend frontend
    $address="http://127.0.0.1:$Port"
    $null=Wait-For 'Customer 360 workspace' {
        $session=Invoke-RestMethod "$address/api/auth/me" -TimeoutSec 4
        $version=Invoke-RestMethod "$address/api/health" -TimeoutSec 4
        $session.auth_enabled -and $session.demo_enabled -eq $false -and $session.demo_only -eq $false -and $version.release -eq '2026.12.24.2'
    }
    Write-WorkstationSettings -Path $readyFile -Lines 'ready' -Marker
    Write-Host "Customer 360 is ready at $address"
    if (-not $NoBrowser) { Start-Process $address }
} catch {
    Write-Host "[ERROR] $($_.Exception.Message)" -ForegroundColor Red
    exit 1
} finally {
    if ($null -ne $composeArgs) {
        foreach ($name in 'C360_LOCAL_PORT','C360_LOCAL_DB_KEY','C360_LOCAL_SESSION_KEY','C360_RUNTIME_PASSWORD') {
            [Environment]::SetEnvironmentVariable($name,$null)
        }
    }
    foreach ($name in $savedEnvironment.Keys) {
        [Environment]::SetEnvironmentVariable($name,$savedEnvironment[$name])
    }
    Pop-Location
    if ($locked) { $lock.ReleaseMutex() }
    $lock.Dispose()
}
