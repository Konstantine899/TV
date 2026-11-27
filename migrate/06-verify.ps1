param([string]$Root = "C:\tv-fleet")

$ErrorActionPreference = "Stop"
$py = "$Root\runtime\python\python.exe"
$env:PYTHONPATH = "$Root\vendor"
& $py -m py_compile "$Root\tv_fleet.py"
& $py -m unittest discover -s "$Root\tests" -q
& sc.exe query tv-fleet
& $py "$Root\tv_fleet.py" status
& $py "$Root\tv_fleet.py" viewer-spec
& "$Root\bin\ffmpeg\ffprobe.exe" -version | Select-Object -First 1
Get-SmbServerConfiguration | Select-Object EnableSMB1Protocol, EnableSMB2Protocol
Get-NetFirewallRule -DisplayName "tv-fleet SMB 445*" | Select-Object Name, Enabled, Direction, Action, RemoteAddress

$active = @("tv-01", "tv-02", "tv-05", "tv-06", "tv-07", "tv-08", "tv-09")
foreach ($dev in $active) {
  & $py "$Root\tv_fleet.py" reset-device $dev
}
& $py "$Root\tv_fleet.py" once
& $py "$Root\tv_fleet.py" status
Write-Host "VERIFY_DONE; run A1 separately if acceptance is required"
