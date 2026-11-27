param([string]$Root = "C:\tv-fleet")

$ErrorActionPreference = "Stop"
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw "Run as Administrator" }

$nssm = "$Root\nssm.exe"
$fleet = "$Root\fleet.yaml"
$backup = "$fleet.migrate-before-pc-ip"

& sc.exe stop tv-fleet 2>$null | Out-Null
& $nssm remove tv-fleet confirm 2>$null | Out-Null
if (Test-Path -LiteralPath $backup) {
  Copy-Item -LiteralPath $backup -Destination $fleet -Force
  Write-Host "FLEET_YAML_RESTORED"
} else {
  Write-Host "NO_FLEET_BACKUP; review fleet.yaml manually"
}

Write-Host "state.json, state.json.lock, logs and content were not restored"
Write-Host "SMB and firewall changes are not rolled back automatically on a new PC"
Write-Host "Review C:\tv-fleet\install-state.json before changing Windows settings manually"
