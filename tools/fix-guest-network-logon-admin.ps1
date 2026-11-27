#requires -RunAsAdministrator
# Allow the built-in Guest to log on over the network (VLC SMB guest access).
# Windows has Guest explicitly in "Deny access to this computer from the network".
$ErrorActionPreference = 'Stop'

$guest = Get-LocalUser | Where-Object { $_.SID.Value -like '*-501' } | Select-Object -First 1
if (-not $guest) { throw 'Built-in Guest (RID 501) not found' }
$guestName = $guest.Name

$cfg = 'C:\tv-fleet\logs\secpol-guest.cfg'
$db  = 'C:\tv-fleet\logs\secpol-guest.sdb'
secedit /export /cfg $cfg /quiet
if ($LASTEXITCODE -ne 0) { throw "secedit export failed: $LASTEXITCODE" }

$lines = Get-Content $cfg -Encoding Unicode
$deny = $lines | Where-Object { $_ -match '^SeDenyNetworkLogonRight\s*=' } | Select-Object -First 1
Write-Host "BEFORE: $deny"
$parts = ($deny -replace '^SeDenyNetworkLogonRight\s*=\s*', '') -split ','
$parts = @($parts | Where-Object { $_.Trim() -and $_.Trim() -ne $guestName -and $_.Trim() -ne "*$($guest.SID.Value)" })
$newLine = 'SeDenyNetworkLogonRight = ' + ($parts -join ',')
$lines = @($lines | ForEach-Object {
    if ($_ -match '^SeDenyNetworkLogonRight\s*=') { $newLine } else { $_ }
})
Set-Content -Path $cfg -Value $lines -Encoding Unicode
Write-Host "AFTER:  $newLine"

secedit /configure /db $db /cfg $cfg /areas USER_RIGHTS /quiet
if ($LASTEXITCODE -ne 0) { throw "secedit configure failed: $LASTEXITCODE" }
Write-Host 'USER_RIGHTS applied. No reboot needed for this change.'
