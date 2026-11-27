param([string]$Root = "C:\tv-fleet", [string]$NewIp = "192.168.1.49")

$ErrorActionPreference = "Stop"
$fleet = "$Root\fleet.yaml"
if (-not (Test-Path -LiteralPath $fleet)) { throw "Missing $fleet" }
$backup = "$fleet.migrate-before-pc-ip"
if (-not (Test-Path -LiteralPath $backup)) { Copy-Item -LiteralPath $fleet -Destination $backup }

$lines = Get-Content -LiteralPath $fleet -Encoding UTF8
$changed = 0
for ($i = 0; $i -lt $lines.Count; $i++) {
  if ($lines[$i] -match '^(\s*pc_ip:\s*)"192\.168\.1\.50"\s*(#.*)?$') {
    $comment = if ($Matches[2]) { " " + $Matches[2] } else { "" }
    $lines[$i] = $Matches[1] + '"' + $NewIp + '"' + $comment
    $changed++
  }
}
if ($changed -ne 1) { throw "Expected exactly one pc_ip line to replace, got $changed" }
[IO.File]::WriteAllLines($fleet, $lines, (New-Object Text.UTF8Encoding($true)))

Select-String -LiteralPath $fleet -Pattern 'pc_ip:|trusted_segment:|reconcile_interval_seconds:|heartbeat_stale_intervals:|start:|stop:|timezone:' | ForEach-Object { Write-Host $_.Line }
& "$Root\runtime\python\python.exe" "$Root\tv_fleet.py" viewer-spec
Write-Host "CONFIG_UPDATED pc_ip=$NewIp; other invariants unchanged"
