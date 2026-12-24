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
    # Inspect the local context before docker info can contact an engine.
    Assert-LocalDocker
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

function Open-WorkstationKeyboard {
    # Use the Windows system location, never a PATH lookup, environment
    # override, command string or executable from the extracted project.
    try {
        if ([Environment]::OSVersion.Platform -ne 'Win32NT') { throw 'Windows required.' }
        $system=[Environment]::SystemDirectory
        if ([Environment]::Is64BitOperatingSystem -and -not [Environment]::Is64BitProcess) {
            $windows=[Environment]::GetFolderPath([Environment+SpecialFolder]::Windows)
            $system=[IO.Path]::Combine($windows,'Sysnative')
        }
        if (-not [IO.Path]::IsPathRooted($system)) { throw 'System directory unavailable.' }
        $keyboard=[IO.Path]::Combine($system,'osk.exe')
        if (-not [IO.File]::Exists($keyboard) -or
            ([IO.File]::GetAttributes($keyboard) -band [IO.FileAttributes]::ReparsePoint)) {
            throw 'System keyboard unavailable.'
        }
        Start-Process -FilePath $keyboard -WorkingDirectory $system -ErrorAction Stop
    } catch {
        Write-Warning 'Could not open the Windows On-Screen Keyboard. Use Windows Accessibility settings or continue with your hardware keyboard.'
    }
}

function Test-LocalDockerEndpoint([string]$Endpoint) {
    # Named pipes can address hosts on the network. Require the local
    # machine marker and a single pipe name, or an absolute local Unix socket.
    $value=$Endpoint.Replace('\','/')
    return ($value -match '^npipe://(?://)?\./pipe/[a-z0-9_.-]+\z' -or
            $value -match '^unix:///[^/\s][^\r\n]*\z')
}

function Assert-LocalDocker {
    if ($env:DOCKER_HOST -and -not (Test-LocalDockerEndpoint $env:DOCKER_HOST)) { throw 'Select a local Docker engine. Remote targets are disabled.' }
    $endpoint=& docker context inspect --format '{{.Endpoints.docker.Host}}'
    if ($LASTEXITCODE -ne 0 -or $endpoint -isnot [string] -or -not (Test-LocalDockerEndpoint $endpoint)) { throw 'Select a local Docker Desktop context.' }
}

# Keep settings private before writing any secret bytes. Windows PowerShell 5.1
# uses the native NTFS ACL. The Unix branch supports PowerShell command tests.
function Protect-WorkstationSettings([string]$Path) {
    try {
        $item=Get-Item -LiteralPath $Path -Force -ErrorAction Stop
        if ($item.PSIsContainer -or $item.LinkType -or
            ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
            ($item.Directory.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw 'Linked settings are not supported.'
        }
        if ([Environment]::OSVersion.Platform -eq 'Win32NT') {
            $owner=[Security.Principal.WindowsIdentity]::GetCurrent().User
            $sections=[Security.AccessControl.AccessControlSections]::Owner -bor [Security.AccessControl.AccessControlSections]::Access
            $acl=[IO.File]::GetAccessControl($Path,$sections)
            if ($acl.GetOwner([Security.Principal.SecurityIdentifier]).Value -ne $owner.Value) {
                throw 'Settings belong to another user.'
            }
            $dacl=New-Object Security.AccessControl.FileSecurity
            $dacl.SetSecurityDescriptorSddlForm("D:P(A;;FA;;;$($owner.Value))",[Security.AccessControl.AccessControlSections]::Access)
            [IO.File]::SetAccessControl($Path,$dacl)
            $applied=[IO.File]::GetAccessControl($Path,$sections)
            $rules=$applied.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier])
            if (-not $applied.AreAccessRulesProtected -or $rules.Count -ne 1 -or
                $rules[0].IdentityReference.Value -ne $owner.Value -or
                $rules[0].AccessControlType -ne [Security.AccessControl.AccessControlType]::Allow) {
                throw 'Unexpected file permissions.'
            }
        } else {
            $permissions=[IO.UnixFileMode]::UserRead -bor [IO.UnixFileMode]::UserWrite
            [IO.File]::SetUnixFileMode($Path,$permissions)
            if ([IO.File]::GetUnixFileMode($Path) -ne $permissions) { throw 'Unexpected permissions.' }
        }
    } catch {
        throw 'Could not restrict local settings to this account. Use an owned, unlinked folder on a private local drive.'
    }
}

function Write-WorkstationSettings([string]$Path, [string[]]$Lines, [switch]$New, [switch]$Marker) {
    $parent=[IO.Path]::GetDirectoryName($Path)
    if ([IO.File]::GetAttributes($parent) -band [IO.FileAttributes]::ReparsePoint) {
        throw 'Use a private local settings directory without links.'
    }
    $existing=Test-Path -LiteralPath $Path
    if ($existing -and $New) { throw 'Settings already exist. The current file was preserved.' }
    if ($existing) { Protect-WorkstationSettings $Path }
    $temp=Join-Path $parent ('.c360-'+[Guid]::NewGuid().ToString('N')+'.local')
    $stream=[IO.File]::Open($temp,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write)
    $stream.Dispose()
    try {
        Protect-WorkstationSettings $temp
        $encoding=New-Object System.Text.UTF8Encoding($false)
        if ($Marker) {
            [IO.File]::WriteAllText($temp,$Lines[0],$encoding)
        } else {
            [IO.File]::WriteAllLines($temp,$Lines,$encoding)
        }
        if ($existing) {
            [IO.File]::Replace($temp,$Path,[NullString]::Value)
        } else {
            [IO.File]::Move($temp,$Path)
        }
    } finally {
        if ([IO.File]::Exists($temp)) { [IO.File]::Delete($temp) }
    }
}
