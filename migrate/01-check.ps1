param(
  [string]$Root = "C:\tv-fleet",
  [string]$NewIp = "192.168.1.49"
)

$ErrorActionPreference = "Stop"
Write-Host "MIGRATION CHECK"

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
$admin = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
Write-Host "ADMIN=$admin"

$paths = @(
  "$Root\.git",
  "$Root\nssm.exe",
  "$Root\runtime\python\python.exe",
  "$Root\bin\adb\adb.exe",
  "$Root\bin\scrcpy\scrcpy.exe",
  "$Root\tools\VLC.apk",
  "$Root\tools\ffmpeg-release-essentials.zip",
  "$Root\tools\ffmpeg-release-essentials.zip.sha256",
  "$Root\fleet.yaml",
  "$Root\install-state.json"
)
foreach ($p in $paths) {
  $exists = Test-Path -LiteralPath $p
  Write-Host ("PATH {0} {1}" -f $exists, $p)
}

$py = "$Root\runtime\python\python.exe"
if (Test-Path -LiteralPath $py) {
  & $py --version
  & $py -c "import yaml, psutil; print('PyYAML', yaml.__version__, 'psutil', psutil.__version__)"
}

& "$Root\bin\adb\adb.exe" version | Select-Object -First 2
& "$Root\bin\scrcpy\scrcpy.exe" --version

$archive = "$Root\tools\ffmpeg-release-essentials.zip"
if (Test-Path -LiteralPath $archive) {
  $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $archive).Hash
  Write-Host "FFMPEG_ARCHIVE_SHA256=$hash"
  Write-Host "FFMPEG_ARCHIVE_EXPECTED=B9BBBB3ACECE000CBEEC994F856649354E52C773807841E78908374B24D658FD"
}
$apk = "$Root\tools\VLC.apk"
if (Test-Path -LiteralPath $apk) {
  $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $apk).Hash
  Write-Host "VLC_APK_SHA256=$hash"
  Write-Host "VLC_APK_EXPECTED=E8FF40C4A1EBC377EC32E22AEC69B617C5B25677C1B4735C06B96322257F1AA8"
}

Select-String -LiteralPath "$Root\fleet.yaml" -Pattern 'pc_ip:|trusted_segment:|reconcile_interval_seconds:|heartbeat_stale_intervals:|start:|stop:|timezone:' | ForEach-Object { Write-Host $_.Line }
Write-Host "NEW_PC_IP=$NewIp"
Write-Host "DO_NOT_COPY state.json, state.json.lock, *.pid, logs, bin\ffmpeg"
Write-Host "NEXT: 02-install-deps.ps1"
