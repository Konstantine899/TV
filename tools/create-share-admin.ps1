#requires -RunAsAdministrator
# tv-fleet: SMB-share (step 1.5) - RUN FROM AN ELEVATED POWERSHELL ONLY.
# User decision 2026-11-24: NO password on the share; read-only guest access,
# reachable only in the trusted TV segment and administered by sysadmins.
# SECURITY: this enables Windows Guest. SMBv1 is only marked as pending reboot;
# keep it OFF unless pilot 2.3 proves VLC needs it, and disable after PASS (1.7/R8).

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false

$ShareName  = 'tv-fleet'
$Root       = Join-Path (Split-Path $PSScriptRoot -Parent) 'content'
$TvSubnet   = '192.168.1.0/24'
$Interface  = 'Ethernet'
$EveryoneSid = '*S-1-1-0'
# net share accepts only account names, not SIDs. Resolve the localized name.
$EveryoneName = ([Security.Principal.SecurityIdentifier]::new('S-1-1-0')).Translate([Security.Principal.NTAccount]).Value

function Log($msg) { Write-Host "[tv-fleet] $msg" }

if (-not (Test-Path $Root)) {
    New-Item -ItemType Directory -Path $Root -Force | Out-Null
    Log "created $Root"
}

# 1. Trusted segment only: SMB must not be exposed on the Public profile.
Set-NetConnectionProfile -InterfaceAlias $Interface -NetworkCategory Private
Log "$Interface profile = Private"

# 2. Guest (no password) - decision recorded in config\smb-share.md and fleet.yaml.
# Resolve the built-in Guest by RID 501 - the localized name is not "Guest" here.
$guest = Get-LocalUser | Where-Object { $_.SID.Value -like '*-501' } | Select-Object -First 1
if (-not $guest) { throw 'Built-in Guest (RID 501) not found' }
if (-not $guest.Enabled) { Enable-LocalUser -InputObject $guest }
Set-ItemProperty -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\Lsa' `
    -Name 'LimitBlankPasswordUse' -Value 0 -Type DWord
Set-ItemProperty -Path 'HKLM:\SYSTEM\CurrentControlSet\Services\LanmanServer\Parameters' `
    -Name 'RestrictNullSessAccess' -Value 0 -Type DWord
Log 'guest account enabled, blank-password network logon allowed'

# 3. SMBv1: plan wants it ON until 2.3 PASS, but enabling requires a reboot on
# this build. Leave it OFF for now: try SMB2 first during 2.3. If VLC fails,
# run the optional line below and reboot, then disable SMBv1 after PASS.
# Enable-WindowsOptionalFeature -Online -FeatureName SMB1Protocol | Out-Null
Log ('SMBv1 now: ' + (Get-SmbServerConfiguration).EnableSMB1Protocol + ' (reboot required to enable)')

# 4. Read-only share. Use net share + SID: New-SmbShare fails with error 1332
# on localized Windows when given the English account name 'Everyone'.
if (Get-SmbShare -Name $ShareName -ErrorAction SilentlyContinue) {
    & net share $ShareName /DELETE | Out-Null
}
& net share "$ShareName=`"$Root`"" "/GRANT:$EveryoneName,READ" 2>&1 | ForEach-Object { Log $_ }
Log "share $ShareName -> $Root ($EveryoneName : READ)"

# 5. NTFS read/execute for the guest token (SID avoids localization issues).
& icacls $Root /grant '*S-1-1-0:(OI)(CI)RX' /T 2>&1 | Select-Object -Last 3 | ForEach-Object { Log $_ }
Log 'NTFS: Everyone RX applied'

# 6. Firewall: SMB 445 only from the TV subnet.
if (-not (Get-NetFirewallRule -DisplayName 'tv-fleet SMB 445 (TV segment)' -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -DisplayName 'tv-fleet SMB 445 (TV segment)' `
        -Direction Inbound -Protocol TCP -LocalPort 445 `
        -RemoteAddress $TvSubnet -Action Allow -Profile Private,Domain | Out-Null
}
Log "firewall: TCP 445 allowed from $TvSubnet"

Log 'DONE. Verification:'
& net share $ShareName
Get-SmbShare -Name $ShareName -ErrorAction SilentlyContinue | Select-Object Name,Path
Get-SmbServerConfiguration | Select-Object EnableSMB1Protocol,EnableSMB2Protocol
