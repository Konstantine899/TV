param([string]$Root = "C:\tv-fleet")

$ErrorActionPreference = "Stop"
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw "Run as Administrator" }

$nssm = "$Root\nssm.exe"
$py = "$Root\runtime\python\python.exe"
$script = "$Root\tv_fleet.py"
foreach ($p in @($nssm, $py, $script)) { if (-not (Test-Path -LiteralPath $p)) { throw "Missing $p" } }

$state = & sc.exe query tv-fleet 2>$null
if ($LASTEXITCODE -eq 0) {
  & sc.exe stop tv-fleet | Out-Null
  & $nssm remove tv-fleet confirm | Out-Null
}

& $nssm install tv-fleet $py "$script loop"
& $nssm set tv-fleet AppDirectory $Root
& $nssm set tv-fleet Start SERVICE_AUTO_START
& $nssm set tv-fleet AppRestartDelay 5000
& $nssm set tv-fleet AppStdout "$Root\logs\service-stdout.log"
& $nssm set tv-fleet AppStderr "$Root\logs\service-stderr.log"
& net start tv-fleet
& sc.exe query tv-fleet
Write-Host "SERVICE_REGISTERED headless; scrcpy is not started by service"
