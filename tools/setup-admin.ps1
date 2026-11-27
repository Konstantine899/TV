#requires -RunAsAdministrator
$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent $PSScriptRoot
$Logs = Join-Path $Root 'logs'
if (-not (Test-Path -LiteralPath $Logs)) { New-Item -ItemType Directory -Path $Logs -Force | Out-Null }
Start-Transcript -Path (Join-Path $Logs 'install.log') -Append -Force | Out-Null

$Py = Join-Path $Root 'runtime\python\python.exe'
$Nssm = Join-Path $Root 'nssm.exe'
$Adb = Join-Path $Root 'bin\adb\adb.exe'
$Scrcpy = Join-Path $Root 'bin\scrcpy\scrcpy.exe'
$Vendor = Join-Path $Root 'vendor'
$Content = Join-Path $Root 'content'
$StatePath = Join-Path $Root 'install-state.json'
$FleetPath = Join-Path $Root 'fleet.yaml'
$ExpectedSha = '5ac66ae49a2104efeba985c1dc1cb40987757ee81cc6c7f218d10b801f3276ed'
$Archive = Join-Path $env:TEMP 'opencode\cpython-3.12.10-install_only.tar.gz'
$Service = 'tv-fleet'
$ShareName = 'tv-fleet'
$FwName = 'tv-fleet SMB 445 (TV segment)'

function Get-NssmAll {
    $names = @('Application','AppParameters','AppDirectory','Start','AppRestartDelay','AppStdout','AppStderr')
    $result = [ordered]@{}
    foreach ($n in $names) {
        $out = & $Nssm get $Service $n 2>$null
        if ($LASTEXITCODE -ne 0) { $result[$n] = $null } else { $result[$n] = ($out -join ' ').Trim() }
    }
    return $result
}

# ---- BEFORE state (captured before any change) ----
$svc = Get-Service -Name $Service -ErrorAction SilentlyContinue
$serviceState = if ($svc) { $svc.Status.ToString() } else { 'Absent' }
$smbCfg = Get-SmbServerConfiguration
$smb = [ordered]@{
    EnableSMB1Protocol = [bool]$smbCfg.EnableSMB1Protocol
    EnableSMB2Protocol = [bool]$smbCfg.EnableSMB2Protocol
}
$guest = Get-LocalUser | Where-Object { $_.SID.Value -like '*-501' } | Select-Object -First 1
$guestInfo = [ordered]@{
    Name = $guest.Name
    Enabled = [bool]$guest.Enabled
    SID = $guest.SID.Value
}
$fwRule = Get-NetFirewallRule -DisplayName $FwName -ErrorAction SilentlyContinue
if ($fwRule) {
    $fwAddr = $fwRule | Get-NetFirewallAddressFilter
    $fw = [ordered]@{
        Exists = $true
        Enabled = [bool]$fwRule.Enabled
        Profile = $fwRule.Profile.ToString()
        RemoteAddress = $fwAddr.RemoteAddress
    }
} else {
    $fw = [ordered]@{ Exists = $false }
}
$netProfile = Get-NetConnectionProfile | Where-Object { $_.InterfaceAlias -like '*Ethernet*' } | Select-Object -First 1
$profileInfo = [ordered]@{
    Name = $netProfile.Name
    InterfaceAlias = $netProfile.InterfaceAlias
    NetworkCategory = $netProfile.NetworkCategory.ToString()
}
$env:TVF_VENDOR = $Vendor
$pyVer = (& $Py --version 2>&1 | Out-String).Trim()
$adbVer = (& $Adb version 2>&1 | Select-Object -First 1)
$scrcpyVer = (& $Scrcpy --version 2>&1 | Select-Object -First 1)
$nssmVer = (Get-Item -LiteralPath $Nssm).VersionInfo.FileVersion
$pkgVer = (& $Py -c "import os,sys;sys.path.insert(0,os.environ['TVF_VENDOR']);import yaml,psutil;print(yaml.__version__,psutil.__version__)" 2>&1 | Out-String).Trim()
$fleetHash = (Get-FileHash -LiteralPath $FleetPath -Algorithm SHA256).Hash

$before = [ordered]@{
    captured = (Get-Date).ToString('o')
    nssm = Get-NssmAll
    service = $serviceState
    smb = $smb
    guest = $guestInfo
    firewall = $fw
    ethernet = $profileInfo
    versions = [ordered]@{
        python = $pyVer
        adb = $adbVer
        scrcpy = $scrcpyVer
        nssm = $nssmVer
        packages = $pkgVer
    }
    fleet_sha256 = $fleetHash
}
$stateData = [ordered]@{ before = $before; after = $null; rollback = $null }
$stateData | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $StatePath -Encoding UTF8
Write-Host ('BEFORE_SAVED=' + $StatePath)

# ---- Verification before changes ----
$ip = Get-NetIPAddress -AddressFamily IPv4 -InterfaceAlias '*Ethernet*' | Where-Object { $_.IPAddress -eq '192.168.1.50' -and $_.PrefixLength -eq 24 }
if (-not $ip) { throw 'Ethernet must have 192.168.1.50/24' }
$required = @(
    $Py, $Nssm, $Adb, $Scrcpy,
    (Join-Path $Vendor 'yaml\__init__.py'),
    (Join-Path $Vendor 'psutil\__init__.py'),
    (Join-Path $Root 'tools\VLC.apk'),
    (Join-Path $Root 'tv_fleet.py'),
    $FleetPath,
    (Join-Path $Root 'runtime\python\python312.dll'),
    (Join-Path $Root 'runtime\python\DLLs'),
    (Join-Path $Root 'runtime\python\Lib'),
    (Join-Path $Root 'runtime\python\libs')
)
foreach ($p in $required) {
    if (-not (Test-Path -LiteralPath $p)) { throw ('Missing bundle item: ' + $p) }
}
if (Test-Path -LiteralPath $Archive) {
    $actualSha = (Get-FileHash -LiteralPath $Archive -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actualSha -ne $ExpectedSha) { throw ('Runtime archive SHA256 mismatch: ' + $actualSha) }
    Write-Host 'RUNTIME_SHA_OK'
} else {
    Write-Host 'RUNTIME_ARCHIVE_ABSENT_SKIPPED'
}
$env:TVF_FLEET = $FleetPath
$env:TVF_VENDOR_PATH = Join-Path $Root 'vendor'
$prevEap = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
$fleetCheck = (& $Py -c "import os,sys;sys.path.insert(0,os.environ['TVF_VENDOR_PATH']);import yaml;c=yaml.safe_load(open(os.environ['TVF_FLEET'],encoding='utf-8'));print(len(c['devices']));print(c['paths'])" 2>&1 | Out-String)
$fleetPyExit = $LASTEXITCODE
$ErrorActionPreference = $prevEap
if ($fleetPyExit -ne 0) { throw ('fleet.yaml probe failed: ' + $fleetCheck) }
if ($fleetCheck -notmatch '9') { throw 'fleet.yaml must contain 9 devices' }
if ($fleetCheck -match 'C:\\') { throw 'fleet.yaml paths must be relative' }
Write-Host 'FLEET_MERGE_CHECK_OK'

# ---- Safe NSSM replacement ----
if ($svc -and $svc.Status -eq 'Running') { Stop-Service -Name $Service -Force }
& $Nssm remove $Service confirm 2>&1 | Out-Null
& $Nssm install $Service $Py "$Root\tv_fleet.py loop" 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'nssm install failed' }
& $Nssm set $Service AppDirectory $Root 2>&1 | Out-Null
& $Nssm set $Service Start SERVICE_AUTO_START 2>&1 | Out-Null
& $Nssm set $Service AppRestartDelay 5000 2>&1 | Out-Null
& $Nssm set $Service AppStdout (Join-Path $Logs 'service-stdout.log') 2>&1 | Out-Null
& $Nssm set $Service AppStderr (Join-Path $Logs 'service-stderr.log') 2>&1 | Out-Null
$afterNssm = Get-NssmAll
if ($afterNssm.Application -ne $Py -or $afterNssm.AppDirectory -ne $Root -or $afterNssm.AppParameters -notmatch 'tv_fleet.py loop') {
    & $Nssm remove $Service confirm 2>&1 | Out-Null
    if ($before.nssm.Application) {
        & $Nssm install $Service $before.nssm.Application $before.nssm.AppParameters 2>&1 | Out-Null
        & $Nssm set $Service AppDirectory $before.nssm.AppDirectory 2>&1 | Out-Null
        & $Nssm set $Service Start $before.nssm.Start 2>&1 | Out-Null
    }
    throw 'NSSM verification failed; previous configuration restored'
}
Start-Service -Name $Service
Write-Host 'SERVICE_REREGISTERED'

# ---- OS state ----
if (Get-SmbShare -Name $ShareName -ErrorAction SilentlyContinue) {
    & net share $ShareName /DELETE 2>&1 | Out-Null
}
$sid = [Security.Principal.SecurityIdentifier]'S-1-1-0'
$everyone = $sid.Translate([Security.Principal.NTAccount]).Value
& net share "$ShareName=`"$Content`"" "/GRANT:$everyone,READ" 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'net share failed' }
& icacls $Content /grant '*S-1-1-0:(OI)(CI)RX' /T 2>&1 | Out-Null

if (Get-NetFirewallRule -DisplayName $FwName -ErrorAction SilentlyContinue) {
    Remove-NetFirewallRule -DisplayName $FwName
}
New-NetFirewallRule -DisplayName $FwName -Direction Inbound -Protocol TCP -LocalPort 445 -RemoteAddress '192.168.1.0/24' -Profile Domain,Private -Action Allow | Out-Null

if ($guest -and -not $guest.Enabled) { Enable-LocalUser -InputObject $guest }
Set-ItemProperty -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\Lsa' -Name 'LimitBlankPasswordUse' -Value 0 -Type DWord
$fixLogon = Join-Path $Root 'tools\fix-guest-network-logon-admin.ps1'
if (Test-Path -LiteralPath $fixLogon) { & $fixLogon }

Set-SmbServerConfiguration -EnableSMB2Protocol $true -Force
$ethProfile = Get-NetConnectionProfile | Where-Object { $_.InterfaceAlias -like '*Ethernet*' }
if ($ethProfile) { Set-NetConnectionProfile -InputObject $ethProfile -NetworkCategory Private }

# ---- AFTER state ----
$svcAfter = Get-Service -Name $Service -ErrorAction SilentlyContinue
$smbCfgAfter = Get-SmbServerConfiguration
$after = [ordered]@{
    nssm = Get-NssmAll
    service = if ($svcAfter) { $svcAfter.Status.ToString() } else { 'Absent' }
    smb = [ordered]@{
        EnableSMB1Protocol = [bool]$smbCfgAfter.EnableSMB1Protocol
        EnableSMB2Protocol = [bool]$smbCfgAfter.EnableSMB2Protocol
    }
    share_path = $Content
    fleet_sha256 = (Get-FileHash -LiteralPath $FleetPath -Algorithm SHA256).Hash
}
$stateData.after = $after
$stateData.rollback = [ordered]@{
    service_old = $before.nssm
    share_existed_before = $false
    guest_before = $before.guest
    smb_before = $before.smb
    firewall_before = $before.firewall
    ethernet_before = $before.ethernet
    backup = 'C:\tv-fleet-backup-20261125-143236'
}
$stateData | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $StatePath -Encoding UTF8
Write-Host 'SETUP_DONE'
Stop-Transcript
exit 0
