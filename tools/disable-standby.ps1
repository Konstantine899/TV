param([string]$DeviceId)

$ErrorActionPreference = 'Stop'
$py = Join-Path (Split-Path $PSScriptRoot -Parent) 'runtime\python\python.exe'
$adb = Join-Path (Split-Path $PSScriptRoot -Parent) 'bin\adb\adb.exe'
$root = Split-Path $PSScriptRoot -Parent
$spec = & $py (Join-Path $root 'tv_fleet.py') viewer-spec

foreach ($line in $spec) {
    if ([string]::IsNullOrWhiteSpace($line)) { continue }
    $parts = $line -split ';'
    if ($parts.Count -lt 2) { continue }
    $id = $parts[0].Trim()
    $serial = $parts[1].Trim()
    if ($DeviceId -and $id -ne $DeviceId) { continue }

    Write-Host "== $id ($serial) =="
    # Вендорские таймеры CVTE и стандартные Android-настройки сна/скринсейвера.
    # Значения выставляются на каждый запуск скрипта, чтобы убрать самовыключение ТВ.
    & $adb -s $serial shell settings put system no_action_standby 0
    & $adb -s $serial shell settings put system screen_off_timeout 2147483647
    & $adb -s $serial shell settings put system screen_saver_time 0
    & $adb -s $serial shell settings put secure screensaver_enabled 0
    & $adb -s $serial shell settings put secure screensaver_activate_on_sleep 0
    & $adb -s $serial shell settings put secure screensaver_activate_on_dock 0
    & $adb -s $serial shell settings put secure sleep_timeout 2147483647
    & $adb -s $serial shell settings put global stay_on_while_plugged_in 7
    & $adb -s $serial shell settings put global cvte_tv_timer_power_off_time_type_entry_values 0
    & $adb -s $serial shell settings put global cvte_tv_timer_power_off_timer_values 0
    Write-Host ('  no_action_standby=' + ((& $adb -s $serial shell settings get system no_action_standby) -join ''))
    Write-Host ('  screen_off_timeout=' + ((& $adb -s $serial shell settings get system screen_off_timeout) -join ''))
    Write-Host ('  screensaver_enabled=' + ((& $adb -s $serial shell settings get secure screensaver_enabled) -join ''))
    Write-Host ('  sleep_timeout=' + ((& $adb -s $serial shell settings get secure sleep_timeout) -join ''))
    Write-Host ('  stay_on_while_plugged_in=' + ((& $adb -s $serial shell settings get global stay_on_while_plugged_in) -join ''))
    Write-Host ('  cvte_power_off_timer=' + ((& $adb -s $serial shell settings get global cvte_tv_timer_power_off_timer_values) -join ''))
}
