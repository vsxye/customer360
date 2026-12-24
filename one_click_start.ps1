# One-click Windows launcher for Customer 360 (Full model profile + Oracle).
# Keeps setup_and_run.bat / setup_and_run.ps1 untouched.
#
# Double-click one_click_start.bat:
#   - If run inside OneDrive / a ReparsePoint folder: offers to copy cleanly to C:\customer360
#   - Automatically patches the PowerShell 5.1 Set-Acl bug in windows_engine.ps1 on fresh extracts
#   - Detects Oracle DSN metadata from DBeaver (never reads credentials) and tests TCP reachability
#   - First run (no .laptop-ready.local yet):
#       checks prerequisites, builds/pulls images, starts Postgres/Redis, runs migrations,
#       prompts for the first staff login, pulls Full models (Qwen 2.5 7B + 3B + BGE-M3),
#       prompts ONCE for read-only Oracle credentials, verifies all 24 sources,
#       imports the snapshot, starts all services, verifies health, and opens the browser.
#   - Later runs (.laptop-ready.local exists and Full models are installed):
#       reopens the local snapshot offline with no downloads and no Oracle prompt,
#       verifies all services, and opens the browser.
#   - Optional switches: -Refresh, -CheckOnly, -Stop, -NoBrowser, -Port,
#       -SourceSchema, -ExpectedRows
[CmdletBinding()]
param(
    [switch]$Refresh,
    [switch]$ConfigureOracleLive,
    [switch]$DropSnapshots,
    [switch]$CheckOnly,
    [switch]$Stop,
    [switch]$NoBrowser,
    [ValidateRange(1,65535)][int]$Port = 3300,
    [string]$SourceSchema,
    [string]$OracleDsn,
    [long]$ExpectedRows = 0
)

$ErrorActionPreference = 'Stop'
$launcher = Join-Path $PSScriptRoot 'setup_and_run.ps1'
$engineFile = Join-Path $PSScriptRoot 'windows_engine.ps1'
$envFile = Join-Path $PSScriptRoot '.laptop.local'
$readyFile = Join-Path $PSScriptRoot '.laptop-ready.local'
$modelFile = Join-Path $PSScriptRoot '.laptop-models.local'
$modelProfile = 'Full'
$expectedBaseModels = @('qwen2.5:7b', 'qwen2.5:3b', 'bge-m3:latest')
$expectedSpecialists = @(
    'c360-customer-360:v1', 'c360-rm:v1', 'c360-ceo:v1', 'c360-cfo:v1',
    'c360-head-of-business:v1', 'c360-marketing:v1', 'c360-credit:v1', 'c360-agency-banking:v1'
)

function Repair-WindowsEngineAcl {
    if (-not (Test-Path -LiteralPath $engineFile -PathType Leaf)) { return }
    $content = [IO.File]::ReadAllText($engineFile)
    $oldBlock = @'
            $acl=Get-Acl -LiteralPath $Path -ErrorAction Stop
            if ($acl.GetOwner([Security.Principal.SecurityIdentifier]).Value -ne $owner.Value) {
                throw 'Settings belong to another user.'
            }
            $acl.SetSecurityDescriptorSddlForm("D:P(A;;FA;;;$($owner.Value))",[Security.AccessControl.AccessControlSections]::Access)
            Set-Acl -LiteralPath $Path -AclObject $acl -ErrorAction Stop
            $applied=Get-Acl -LiteralPath $Path -ErrorAction Stop
'@.Replace("`r`n", "`n")
    $normalized = $content.Replace("`r`n", "`n")
    if ($normalized.Contains($oldBlock)) {
        $newBlock = @'
            $sections=[Security.AccessControl.AccessControlSections]::Owner -bor [Security.AccessControl.AccessControlSections]::Access
            $acl=[IO.File]::GetAccessControl($Path,$sections)
            if ($acl.GetOwner([Security.Principal.SecurityIdentifier]).Value -ne $owner.Value) {
                throw 'Settings belong to another user.'
            }
            $dacl=New-Object Security.AccessControl.FileSecurity
            $dacl.SetSecurityDescriptorSddlForm("D:P(A;;FA;;;$($owner.Value))",[Security.AccessControl.AccessControlSections]::Access)
            [IO.File]::SetAccessControl($Path,$dacl)
            $applied=[IO.File]::GetAccessControl($Path,$sections)
'@.Replace("`r`n", "`n")
        $updated = $normalized.Replace($oldBlock, $newBlock)
        if ($content.Contains("`r`n")) { $updated = $updated.Replace("`n", "`r`n") }
        $encoding = New-Object System.Text.UTF8Encoding($false)
        [IO.File]::WriteAllText($engineFile, $updated, $encoding)
        Write-Host '[FIX] Patched windows_engine.ps1 for Windows PowerShell 5.1 DACL-only ACL updates.' -ForegroundColor Green
    }
}

function Get-DbeaverOracleHints {
    $hints = @()
    if (-not $env:APPDATA) { return $hints }
    $path = Join-Path $env:APPDATA 'DBeaverData\workspace6\General\.dbeaver\data-sources.json'
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return $hints }
    try {
        $json = [IO.File]::ReadAllText($path) | ConvertFrom-Json
        foreach ($prop in $json.connections.PSObject.Properties) {
            $conn = $prop.Value
            if ($conn.provider -eq 'oracle' -and $conn.configuration) {
                $url = [string]$conn.configuration.url
                $dsn = $url -replace '^(?i)jdbc:oracle:thin:@//', '' -replace '^(?i)jdbc:oracle:thin:@', '' -replace '^//', ''
                if (-not $dsn -and $conn.configuration.host -and $conn.configuration.port -and $conn.configuration.database) {
                    $dsn = "$($conn.configuration.host):$($conn.configuration.port)/$($conn.configuration.database)"
                }
                if ($dsn -match '^([A-Za-z0-9._-]+):(\d+)/') {
                    $hints += [pscustomobject]@{
                        Name = [string]$conn.name
                        Dsn  = $dsn
                        Host = $Matches[1]
                        Port = [int]$Matches[2]
                    }
                }
            }
        }
    } catch {}
    return $hints
}

function Test-TcpPort([string]$TargetHost, [int]$TargetPort, [int]$TimeoutMs = 2500) {
    $client = New-Object Net.Sockets.TcpClient
    try {
        $ar = $client.BeginConnect($TargetHost, $TargetPort, $null, $null)
        if (-not $ar.AsyncWaitHandle.WaitOne($TimeoutMs, $false)) { return $false }
        $client.EndConnect($ar)
        return $true
    } catch {
        return $false
    } finally {
        $client.Dispose()
    }
}

function Invoke-SystemVerification([int]$AppPort) {
    Write-Host ''
    Write-Host 'Verifying hosted services and models...' -ForegroundColor Cyan
    $failures = @()
    $address = "http://127.0.0.1:$AppPort"

    function Wait-HttpOk([scriptblock]$Probe, [int]$Retries = 8) {
        $lastErr = $null
        for ($i = 0; $i -lt $Retries; $i++) {
            try { return (& $Probe) }
            catch { $lastErr = $_; if ($i -lt ($Retries - 1)) { Start-Sleep -Seconds 2 } }
        }
        throw $lastErr
    }

    try {
        $root = Wait-HttpOk { Invoke-WebRequest -Uri "$address/" -TimeoutSec 5 -UseBasicParsing }
        if ($root.StatusCode -eq 200) {
            Write-Host "  [OK] Frontend UI reachable at $address (HTTP 200)" -ForegroundColor Green
        } else {
            $failures += "Frontend returned HTTP $($root.StatusCode)"
        }
    } catch {
        $failures += "Frontend unreachable at ${address}: $($_.Exception.Message)"
    }

    try {
        $auth = Wait-HttpOk { Invoke-RestMethod -Uri "$address/api/auth/me" -TimeoutSec 5 }
        if ($auth.auth_enabled -and $auth.demo_enabled -eq $false -and $auth.demo_only -eq $false) {
            Write-Host '  [OK] Auth mode verified (workstation, staff login enabled, demo off)' -ForegroundColor Green
        } else {
            $failures += 'Unexpected /api/auth/me flags'
        }
    } catch {
        $failures += "/api/auth/me check failed: $($_.Exception.Message)"
    }

    try {
        $health = Wait-HttpOk { Invoke-RestMethod -Uri "$address/api/health" -TimeoutSec 5 }
        if ($health.status -eq 'ok' -and $health.release) {
            Write-Host "  [OK] Backend API healthy (release $($health.release))" -ForegroundColor Green
        } else {
            $failures += 'Unexpected /api/health response'
        }
    } catch {
        $failures += "/api/health check failed: $($_.Exception.Message)"
    }

    $composeBase = @(
        'compose', '--project-name', 'customer360-laptop',
        '--env-file', $envFile,
        '--file', (Join-Path $PSScriptRoot 'compose.laptop.yml'),
        '--file', (Join-Path $PSScriptRoot 'compose.laptop-models.yml'),
        '--file', (Join-Path $PSScriptRoot 'compose.laptop-mcp.yml')
    )
    $oldPort = $env:C360_LOCAL_PORT
    try {
        $env:C360_LOCAL_PORT = [string]$AppPort
        $psRaw = & docker @composeBase ps --format '{{.Service}}|{{.State}}|{{.Health}}'
        if ($LASTEXITCODE -ne 0) {
            $failures += 'Could not inspect Docker Compose service statuses'
        } else {
            $seen = @{}
            foreach ($line in $psRaw) {
                $parts = $line -split '\|'
                if ($parts.Count -ge 2) {
                    $svc = $parts[0]
                    $state = $parts[1]
                    $hlth = if ($parts.Count -ge 3 -and $parts[2]) { $parts[2] } else { 'n/a' }
                    $seen[$svc] = "$state/$hlth"
                    if ($state -eq 'running' -and ($hlth -eq 'healthy' -or $hlth -eq 'n/a')) {
                        Write-Host "  [OK] Container $svc ($state, health: $hlth)" -ForegroundColor Green
                    } else {
                        $failures += "Container $svc is $state (health: $hlth)"
                    }
                }
            }
            foreach ($req in @('postgres', 'redis', 'ollama', 'mcp-reporting', 'mcp-credit-risk', 'mcp-workspace-ui', 'mcp-compliance-profile', 'mcp-oracle-search', 'mcp-query-planner', 'mcp-retrieval', 'mcp-verification', 'mcp-email', 'mcp-email-writer', 'mcp-email-verifier', 'mcp-gateway', 'backend', 'frontend')) {
                if (-not $seen.ContainsKey($req)) {
                    $failures += "Missing running container: $req"
                }
            }
        }

        $tags = (& docker @composeBase exec -T ollama ollama list) -join "`n"
        if ($LASTEXITCODE -ne 0) {
            $failures += 'Could not query Ollama model list'
        } else {
            $missingModels = ($expectedBaseModels + $expectedSpecialists) | Where-Object {
                -not ($tags -match ('(?m)^' + [regex]::Escape($_) + '(?:\s|$)'))
            }
            if (-not $missingModels) {
                Write-Host '  [OK] Full models ready (Qwen 2.5 7B, Qwen 2.5 3B, BGE-M3 + 8 c360 specialists)' -ForegroundColor Green
            } else {
                $failures += "Missing Ollama models: $($missingModels -join ', ')"
            }
        }
    } finally {
        $env:C360_LOCAL_PORT = $oldPort
    }

    Write-Host ''
    if ($failures.Count -gt 0) {
        Write-Host '[WARN] Some post-start checks reported issues:' -ForegroundColor Yellow
        foreach ($f in $failures) { Write-Host "  - $f" -ForegroundColor Yellow }
        return $false
    }
    Write-Host "ALL SYSTEMS WORKING  |  Customer 360 is live at: $address" -ForegroundColor Green
    Write-Host 'Sign in with the staff account you created. (Admin diagnostics: /api/health, /api/health/model)' -ForegroundColor Gray
    return $true
}

function Invoke-OracleImportWithDsn([string]$Dsn, [int]$AppPort, [string]$SchemaOwner, [long]$RowExpectation) {
    $composeArgs = @(
        'compose', '--project-name', 'customer360-laptop',
        '--env-file', $envFile,
        '--file', (Join-Path $PSScriptRoot 'compose.laptop.yml'),
        '--file', (Join-Path $PSScriptRoot 'compose.laptop-models.yml'),
        '--file', (Join-Path $PSScriptRoot 'compose.laptop-import.yml')
    )
    $py = @'
import re, sys
from app.config import settings
from app.db.import_reporting import import_snapshot
from app.db.staff import _private_input

dsn = sys.argv[1].strip()
owner = None if sys.argv[2] == '-' else sys.argv[2].strip()
expected_rows = int(sys.argv[3]) if int(sys.argv[3]) > 0 else None

if settings.demo_only or settings.demo_enabled or settings.reporting_backend != 'postgres':
    raise SystemExit('Run this reader in the isolated company import service.')

print(f'Oracle DSN (auto-selected): {dsn}', flush=True)
user = ''
while not user:
    user = input('Oracle read-only username: ').strip()
    if not user:
        print('Username cannot be blank. Please type your Oracle username.')
password = ''
while not password:
    password = _private_input('Oracle password (hidden): ')
    if not password:
        print('Password cannot be blank. Type or paste once, then press Enter.')
if not owner:
    owner = input('Source schema owner (Enter for current schema): ').strip() or None

settings.oracle_dsn = dsn
settings.oracle_user = user
settings.oracle_password = password
try:
    print('Checking Oracle access, all 24 sources, columns and row counts. Keep the connection open.', flush=True)
    import_snapshot(owner=owner, expected_rows=expected_rows, check_only=False)
except (Exception, KeyboardInterrupt) as exc:
    code = re.search(r'\b(?:ORA|DPY)-\d{4,5}\b', str(exc))
    status = f' ({type(exc).__name__}, {code[0]})' if code else f' ({type(exc).__name__})'
    msg = str(exc) if isinstance(exc, (RuntimeError, ValueError)) else ''
    safe_keywords = (
        'No accessible reporting columns',
        'Source count mismatch',
        'Row count mismatch',
        'Unsupported Oracle type',
        'Another reporting import',
        'Quoted Oracle schema names',
        'unquoted Oracle schema name',
        'projection',
    )
    if msg and any(k in msg for k in safe_keywords):
        detail = msg
    elif code:
        detail = 'Check credentials, source schema owner, SELECT grants, and network/VPN.'
    else:
        detail = 'Check VPN, Docker network access, credentials, source owner, SELECT grants, disk, and counts.'
    raise SystemExit(f'Company import did not complete{status}. {detail}') from None
finally:
    settings.oracle_dsn = settings.oracle_user = settings.oracle_password = ''
'@
    $encoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($py))
    $ownerArg = if ($SchemaOwner) { $SchemaOwner } else { '-' }
    $rowsArg = [string]([Math]::Max(0, $RowExpectation))
    $oldPort = $env:C360_LOCAL_PORT
    try {
        $env:C360_LOCAL_PORT = [string]$AppPort
        & docker @composeArgs stop frontend backend
        if ($LASTEXITCODE -ne 0) { throw 'Failed stopping web services before Oracle import.' }
        & docker @composeArgs run --rm --no-deps --pull never --entrypoint /app/.venv/bin/python oracle-reader -c "import base64; exec(base64.b64decode('$encoded').decode('utf-8'))" $Dsn $ownerArg $rowsArg
        return $LASTEXITCODE
    } finally {
        $env:C360_LOCAL_PORT = $oldPort
    }
}

if (-not (Test-Path -LiteralPath $launcher -PathType Leaf)) {
    Write-Host '[ERROR] setup_and_run.ps1 was not found next to this launcher. Keep one_click_start files in the extracted customer360-main folder.' -ForegroundColor Red
    exit 1
}

if ($CheckOnly -and $Stop) {
    Write-Host '[ERROR] Use either -CheckOnly or -Stop, not both.' -ForegroundColor Red
    exit 1
}

$dirAttrs = (Get-Item -LiteralPath $PSScriptRoot -Force).Attributes
$inOneDrive = $PSScriptRoot -match '\\OneDrive(?:\\|$)'
$isReparse = [bool]($dirAttrs -band [IO.FileAttributes]::ReparsePoint)
if ($inOneDrive -or $isReparse) {
    Write-Host '[WARN] This folder is inside OneDrive or has a ReparsePoint attribute.' -ForegroundColor Yellow
    if (-not $CheckOnly -and -not $Stop -and $PSScriptRoot -ne 'C:\customer360' -and -not (Test-Path -LiteralPath 'C:\customer360')) {
        $ans = (Read-Host 'Copy cleanly to C:\customer360 and launch from there? [Y/n]').Trim()
        if (-not $ans -or $ans -match '^(y|yes)$') {
            & robocopy $PSScriptRoot 'C:\customer360' /E /COPY:DAT /R:2 /W:1 /NFL /NDL /NJH
            if ($LASTEXITCODE -ge 8) {
                Write-Host '[ERROR] Copy to C:\customer360 failed.' -ForegroundColor Red
                exit 1
            }
            Write-Host 'Copied to C:\customer360. Continuing from there...' -ForegroundColor Green
            & (Join-Path 'C:\customer360' 'one_click_start.ps1') @PSBoundParameters
            exit $LASTEXITCODE
        }
    } elseif ($isReparse) {
        Write-Host '[ERROR] Move this folder to an unsynced local path such as C:\customer360 and run one_click_start.bat there.' -ForegroundColor Red
        exit 1
    }
}

Repair-WindowsEngineAcl

$expectedStamp = '2026.12.24.2-' + $modelProfile
try {
    $launcherText = [IO.File]::ReadAllText($launcher)
    $match = [regex]::Match($launcherText, "\`$modelStamp='([^']+)'\+\`$ModelProfile")
    if ($match.Success) {
        $expectedStamp = $match.Groups[1].Value + $modelProfile
    }
} catch {}

$isReady = Test-Path -LiteralPath $readyFile -PathType Leaf
$savedModel = ''
if (Test-Path -LiteralPath $modelFile -PathType Leaf) {
    try { $savedModel = ([IO.File]::ReadAllText($modelFile)).Trim() } catch {}
}
$hasFullModels = ($savedModel -eq $expectedStamp)

$forward = @{
    ModelProfile = $modelProfile
    Port         = $Port
}
if ($NoBrowser)    { $forward.NoBrowser = $true }
if ($SourceSchema) { $forward.SourceSchema = $SourceSchema }
if ($ExpectedRows -gt 0) { $forward.ExpectedRows = $ExpectedRows }

function Start-McpStack([int]$AppPort) {
    $mcpCompose = Join-Path $PSScriptRoot 'compose.laptop-mcp.yml'
    if (-not (Test-Path -LiteralPath $mcpCompose -PathType Leaf)) { return 0 }
    $argsList = @(
        'compose', '--project-name', 'customer360-laptop',
        '--env-file', $envFile,
        '--file', (Join-Path $PSScriptRoot 'compose.laptop.yml'),
        '--file', (Join-Path $PSScriptRoot 'compose.laptop-models.yml'),
        '--file', $mcpCompose
    )
    $oldPort = $env:C360_LOCAL_PORT
    try {
        $env:C360_LOCAL_PORT = [string]$AppPort
        & docker @argsList up -d --no-build --pull never --wait --wait-timeout 240 ollama mcp-reporting mcp-credit-risk mcp-workspace-ui mcp-compliance-profile mcp-oracle-search mcp-query-planner mcp-retrieval mcp-verification mcp-email mcp-email-writer mcp-email-verifier mcp-gateway backend frontend
        return $LASTEXITCODE
    } finally {
        $env:C360_LOCAL_PORT = $oldPort
    }
}

function Set-LiveOracleConnector([string]$DefaultDsn, [string]$SchemaOwner) {
    . (Join-Path $PSScriptRoot 'windows_engine.ps1')
    $oracleFile = Join-Path $PSScriptRoot '.oracle.local'
    $dsn = if ($DefaultDsn) { $DefaultDsn } else { (Read-Host 'Live Oracle DSN (host:port/service)').Trim() }
    Write-Host "Configuring LIVE read-only Oracle connector for mcp-reporting: $dsn" -ForegroundColor Cyan
    $user = (Read-Host 'Oracle read-only username').Trim()
    if (-not $user) { throw 'Oracle username cannot be blank.' }
    $sec = Read-Host 'Oracle password (hidden)' -AsSecureString
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
    $pwd = ''
    try {
        $pwd = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
        if (-not $pwd) { throw 'Oracle password cannot be blank.' }
        $owner = if ($SchemaOwner) { $SchemaOwner.Trim().ToUpperInvariant() } else { (Read-Host 'Source schema owner (Enter for current schema)').Trim().ToUpperInvariant() }
        if ($owner -and $owner -notmatch '^[A-Z][A-Z0-9_$#]{0,127}$') { throw 'Invalid Oracle schema owner.' }
        $lines = @(
            'LIVE_REPORTING_BACKEND=oracle',
            ("LIVE_ORACLE_DSN=$dsn"),
            ("LIVE_ORACLE_USER=$user"),
            ("LIVE_ORACLE_PASSWORD=$pwd"),
            ("LIVE_ORACLE_SCHEMA=$owner")
        )
        Write-WorkstationSettings -Path $oracleFile -Lines $lines
    } finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
        $pwd = $null
    }
    Write-Host 'Saved owner-only .oracle.local (never committed or echoed). Restarting MCP stack...' -ForegroundColor Green
    $rc = Start-McpStack -AppPort $Port
    if ($rc -ne 0) { throw 'Failed starting MCP stack with live Oracle.' }
    $probeArgs = @(
        'compose', '--project-name', 'customer360-laptop',
        '--env-file', $envFile,
        '--file', (Join-Path $PSScriptRoot 'compose.laptop.yml'),
        '--file', (Join-Path $PSScriptRoot 'compose.laptop-models.yml'),
        '--file', (Join-Path $PSScriptRoot 'compose.laptop-mcp.yml')
    )
    $oldPort = $env:C360_LOCAL_PORT
    try {
        $env:C360_LOCAL_PORT = [string]$Port
        Write-Host 'Testing live read-only Oracle connection inside backend and mcp-reporting...' -ForegroundColor Cyan
        & docker @probeArgs exec -T backend /app/.venv/bin/python -c "from app.config import settings; from app.services.oracle_service import check_oracle; print('BACKEND_MODE:', settings.reporting_backend, 'ORACLE:', check_oracle())"
        & docker @probeArgs exec -T mcp-reporting /app/.venv/bin/python -c "from app.config import settings; from app.services.oracle_service import check_oracle; print('MCP_MODE:', settings.reporting_backend, 'ORACLE:', check_oracle())"
    } finally {
        $env:C360_LOCAL_PORT = $oldPort
    }
    return $true
}

function Remove-LocalReportingSnapshots([int]$AppPort) {
    $composeArgs = @(
        'compose', '--project-name', 'customer360-laptop',
        '--env-file', $envFile,
        '--file', (Join-Path $PSScriptRoot 'compose.laptop.yml'),
        '--file', (Join-Path $PSScriptRoot 'compose.laptop-models.yml'),
        '--file', (Join-Path $PSScriptRoot 'compose.laptop-mcp.yml')
    )
    $oldPort = $env:C360_LOCAL_PORT
    try {
        $env:C360_LOCAL_PORT = [string]$AppPort
        $checkOut = (& docker @composeArgs exec -T backend /app/.venv/bin/python -c "from app.config import settings; from app.services.oracle_service import check_oracle; s = check_oracle(); print(settings.reporting_backend + '|' + s)") -join ''
        if ($LASTEXITCODE -ne 0 -or $checkOut -notmatch '^oracle\|connected ') {
            throw "Refusing to drop PostgreSQL reporting snapshots until live Oracle is connected (current: $checkOut). Run .\one_click_start.bat -ConfigureOracleLive first."
        }
        $schemas = (& docker @composeArgs exec -T postgres psql -U appowner -d customer360_local -t -A -c "SELECT schema_name FROM information_schema.schemata WHERE schema_name = 'oracle_reporting' OR schema_name LIKE 'reporting_data_%' ORDER BY schema_name;") | Where-Object { $_ -and $_.Trim() }
        if (-not $schemas) {
            Write-Host 'No PostgreSQL reporting snapshot schemas found.' -ForegroundColor Green
            return
        }
        Write-Host "Schemas to drop (public staff/audit/history/pgvector tables are kept): $($schemas -join ', ')" -ForegroundColor Yellow
        foreach ($s in $schemas) {
            $name = $s.Trim()
            if ($name -match '^(oracle_reporting|reporting_data_[0-9a-f]{32})$') {
                & docker @composeArgs exec -T postgres psql -U appowner -d customer360_local -v ON_ERROR_STOP=1 -c "DROP SCHEMA IF EXISTS `"$name`" CASCADE;"
                if ($LASTEXITCODE -ne 0) { throw "Failed dropping schema $name." }
                Write-Host "  [DROPPED] $name" -ForegroundColor Green
            }
        }
        $readyMarker = Join-Path $PSScriptRoot '.laptop-ready.local'
        if (-not (Test-Path -LiteralPath $readyMarker)) {
            [IO.File]::WriteAllText($readyMarker, 'oracle-live')
        }
    } finally {
        $env:C360_LOCAL_PORT = $oldPort
    }
}

if ($DropSnapshots) {
    Remove-LocalReportingSnapshots -AppPort $Port
    exit 0
}

if ($ConfigureOracleLive) {
    $dsnToUse = $OracleDsn
    if (-not $dsnToUse) {
        $hints = Get-DbeaverOracleHints
        if ($hints.Count -gt 0) { $dsnToUse = $hints[0].Dsn }
    }
    Set-LiveOracleConnector -DefaultDsn $dsnToUse -SchemaOwner $SourceSchema | Out-Null
    $verified = Invoke-SystemVerification -AppPort $Port
    if ($verified) {
        $dropAns = (Read-Host 'Drop old local PostgreSQL reporting snapshot schemas now (keeps logins, history, audit & pgvector)? [y/N]').Trim()
        if ($dropAns -match '^(y|yes)$') {
            Remove-LocalReportingSnapshots -AppPort $Port
        }
    }
    exit $(if ($verified) { 0 } else { 1 })
}

$oracleLocalFile = Join-Path $PSScriptRoot '.oracle.local'
if ((Test-Path -LiteralPath $oracleLocalFile -PathType Leaf) -and -not $CheckOnly -and -not $Stop -and -not $Refresh) {
    Write-Host 'Customer 360 One-Click  |  Live Oracle mode (.oracle.local detected; no snapshots needed)' -ForegroundColor Cyan
    $rc = Start-McpStack -AppPort $Port
    if ($rc -ne 0) { exit $rc }
    $verified = Invoke-SystemVerification -AppPort $Port
    if ($verified -and -not $NoBrowser) { Start-Process "http://127.0.0.1:$Port" }
    exit $(if ($verified) { 0 } else { 1 })
}

$autoDsn = ''
$selectedDsnLabel = ''
if (-not $Stop -and -not $CheckOnly -and ($Refresh -or -not $isReady)) {
    if ($OracleDsn) {
        $autoDsn = ($OracleDsn.Trim() -replace '^(?i)jdbc:oracle:thin:@//', '' -replace '^(?i)jdbc:oracle:thin:@', '' -replace '^//', '')
        $selectedDsnLabel = 'parameter'
    } else {
        $hints = Get-DbeaverOracleHints
        if ($hints.Count -gt 0) {
            Write-Host ''
            Write-Host 'Detected Oracle connection(s) in DBeaver (credentials are never read):' -ForegroundColor Cyan
            foreach ($h in $hints) {
                $ok = Test-TcpPort -TargetHost $h.Host -TargetPort $h.Port
                $statusText = if ($ok) { 'TCP reachable' } else { 'NOT reachable right now' }
                $color = if ($ok) { 'Green' } else { 'Yellow' }
                Write-Host "  - $($h.Name): $($h.Dsn)  [$statusText]" -ForegroundColor $color
                if (-not $autoDsn -and $ok) {
                    $autoDsn = $h.Dsn
                    $selectedDsnLabel = "DBeaver: $($h.Name)"
                }
            }
            if (-not $autoDsn) {
                $autoDsn = $hints[0].Dsn
                $selectedDsnLabel = "DBeaver: $($hints[0].Name)"
            }
        }
    }
}

$useAutoOracle = $false
if ($Stop) {
    Write-Host 'Customer 360 One-Click  |  Stopping local services (volumes preserved)' -ForegroundColor Cyan
    $forward.Stop = $true
} elseif ($CheckOnly) {
    Write-Host 'Customer 360 One-Click  |  Checking local prerequisites (Full profile)' -ForegroundColor Cyan
    $forward.CheckOnly = $true
} elseif ($isReady -and -not $Refresh) {
    $forward.Source = 'Resume'
    if ($hasFullModels) {
        Write-Host 'Customer 360 One-Click  |  Opening local snapshot offline (Full profile)' -ForegroundColor Cyan
        $forward.Offline = $true
    } else {
        Write-Host 'Customer 360 One-Click  |  Upgrading local models to Full and opening existing snapshot' -ForegroundColor Cyan
    }
} elseif ($autoDsn) {
    $useAutoOracle = $true
    $forward.Source = 'Stage'
    Write-Host "Customer 360 One-Click  |  Auto-connecting to Oracle DSN $autoDsn ($selectedDsnLabel)" -ForegroundColor Cyan
    Write-Host 'Username & schema owner are visible; only your Oracle password is hidden.' -ForegroundColor Gray
    Write-Host ''
} else {
    $forward.Source = 'Oracle'
    if ($Refresh) {
        Write-Host 'Customer 360 One-Click  |  Refreshing snapshot from Oracle (Full profile)' -ForegroundColor Cyan
    } else {
        Write-Host 'Customer 360 One-Click  |  First-time full setup (Full models + Oracle check & import)' -ForegroundColor Cyan
        Write-Host 'Note: Full uses Qwen 2.5 7B, Qwen 2.5 3B, and BGE-M3 (downloaded once, then cached).'
    }
}

$global:LASTEXITCODE = 0
try {
    & $launcher @forward
    $exitCode = if ($null -eq $LASTEXITCODE) { 0 } else { [int]$LASTEXITCODE }
    if ($exitCode -eq 0 -and $useAutoOracle) {
        $exitCode = Invoke-OracleImportWithDsn -Dsn $autoDsn -AppPort $Port -SchemaOwner $SourceSchema -RowExpectation $ExpectedRows
        if ($exitCode -eq 0) {
            $resume = @{
                Source       = 'Resume'
                ModelProfile = $modelProfile
                Port         = $Port
                Offline      = $true
            }
            if ($NoBrowser) { $resume.NoBrowser = $true }
            $global:LASTEXITCODE = 0
            & $launcher @resume
            $exitCode = if ($null -eq $LASTEXITCODE) { 0 } else { [int]$LASTEXITCODE }
        }
    }
} catch {
    Write-Host "[ERROR] $($_.Exception.Message)" -ForegroundColor Red
    $exitCode = 1
}

if ($exitCode -eq 0 -and -not $CheckOnly -and -not $Stop) {
    $mcpExit = Start-McpStack -AppPort $Port
    if ($mcpExit -ne 0) { $exitCode = $mcpExit }
    if ($exitCode -eq 0) {
        $verified = Invoke-SystemVerification -AppPort $Port
        if (-not $verified) { $exitCode = 1 }
    }
} elseif ($exitCode -ne 0 -and -not $CheckOnly -and -not $Stop) {
    $nowReady = Test-Path -LiteralPath $readyFile -PathType Leaf
    $nowModel = ''
    if (Test-Path -LiteralPath $modelFile -PathType Leaf) {
        try { $nowModel = ([IO.File]::ReadAllText($modelFile)).Trim() } catch {}
    }
    if (-not $nowReady -and ($nowModel -eq $expectedStamp)) {
        Write-Host ''
        Write-Host '[INFO] Laptop preparation and Full model setup are ALREADY COMPLETE and saved.' -ForegroundColor Yellow
        Write-Host '[INFO] When connected to the bank network/VPN, double-click one_click_start.bat again' -ForegroundColor Yellow
        Write-Host '[INFO] to finish the Oracle check + import and open http://127.0.0.1:' -NoNewline -ForegroundColor Yellow
        Write-Host "$Port" -ForegroundColor Yellow
    }
}

exit $exitCode
