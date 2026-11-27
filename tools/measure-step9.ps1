#requires -version 5.1
<#
  Шаг 9 плана rev 4: замер трафика и нагрузки при работающей витрине scrcpy.
  Считает средние/максимальные значения по сетевому адаптеру Ethernet,
  общему CPU и процессам scrcpy. Результат — CSV в logs\ + сводка в stdout.

  Пример:
    powershell -NoProfile -ExecutionPolicy Bypass -File tools\measure-step9.ps1 -Seconds 60
#>
param(
  [int]$Seconds = 60,
  [int]$IntervalSeconds = 1,
  [string]$CsvPath = (Join-Path (Split-Path $PSScriptRoot -Parent) 'logs\measurements-step9.csv')
)

$ErrorActionPreference = "Stop"
$adapter = "realtek pcie gbe family controller"
$paths = @(
  "\Сетевой интерфейс($adapter)\Отправлено байт/с",
  "\Сетевой интерфейс($adapter)\Получено байт/с",
  "\Процесс(_total)\% загруженности процессора",
  "\Процесс(scrcpy*)\% загруженности процессора"
)

$count = [math]::Ceiling($Seconds / $IntervalSeconds)
Write-Host "Замер $Seconds с, интервал $IntervalSeconds с, выборок $count"
$samples = Get-Counter -Counter $paths -SampleInterval $IntervalSeconds -MaxSamples $count

$rows = foreach ($s in $samples) {
  foreach ($c in $s.CounterSamples) {
    [pscustomobject]@{
      Время   = $s.Timestamp.ToString("o")
      Счётчик = $c.Path
      Значение = [double]$c.CookedValue
    }
  }
}
$rows | Export-Csv -Path $CsvPath -NoTypeInformation -Encoding UTF8
Write-Host "CSV: $CsvPath"

Write-Host ""
Write-Host "Сводка:"
$rows | Group-Object Счётчик | ForEach-Object {
  $vals = @($_.Group | ForEach-Object { [double]$_.Значение })
  $avg = ($vals | Measure-Object -Average).Average
  $max = ($vals | Measure-Object -Maximum).Maximum
  "{0}`tсреднее={1:N0}`tмакс={2:N0}" -f $_.Name, $avg, $max
}

Write-Host ""
Write-Host "Активные окна scrcpy (по PID-файлам):"
Get-ChildItem "C:\tv-fleet\logs\*.pid" -ErrorAction SilentlyContinue | ForEach-Object {
  $pidValue = (Get-Content $_.FullName -Raw).Trim()
  $proc = Get-Process -Id $pidValue -ErrorAction SilentlyContinue
  if ($proc) { "{0}: PID={1}" -f $_.BaseName, $pidValue }
}
