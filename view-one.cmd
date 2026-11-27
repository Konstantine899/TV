@echo off
setlocal enabledelayedexpansion
REM Отдельное подключение scrcpy к одному телевизору.
REM Вызов: view-one.cmd tv-01 [serial]
REM Удобные обёртки: view-tv-01.cmd ... view-tv-09.cmd
REM Все флаги и проверка PID -- как в viewer.cmd (единый источник правил).
set "ROOT=%~dp0"
set "PY=%ROOT%runtime\python\python.exe"
set "SCRCPY=%ROOT%bin\scrcpy\scrcpy.exe"
set "LOGS=%ROOT%logs"
if not exist "%LOGS%" mkdir "%LOGS%"

if not exist "%SCRCPY%" (
  echo ERROR: scrcpy not found: %SCRCPY%
  exit /b 1
)

set "DID=%~1"
set "SER=%~2"
if "!DID!"=="" (
  echo USAGE: view-one.cmd tv-01 [serial]
  exit /b 1
)

echo(!DID!|findstr /x /i "tv-01 tv-02 tv-03 tv-04 tv-05 tv-06 tv-07 tv-08 tv-09" >nul
if errorlevel 1 (
  echo ERROR: invalid device_id: !DID!
  exit /b 1
)

REM serial можно передать явно; иначе берём из viewer-spec (state.json/ARP).
if "!SER!"=="" (
  set "SPEC=%TEMP%\tv-fleet-viewer-one-spec.txt"
  "%PY%" "%ROOT%tv_fleet.py" viewer-spec > "!SPEC!"
  for /f "usebackq tokens=1,2 delims=;" %%A in ("!SPEC!") do (
    if /i "%%A"=="!DID!" set "SER=%%B"
  )
  del "!SPEC!" >nul 2>&1
)
if "!SER!"=="" (
  echo ERROR: no serial for !DID! in viewer-spec
  exit /b 1
)

set "TITLE=!DID:tv-=TV-!_!SER!"
set "PIDF=%LOGS%\%DID%.pid"

if exist "!PIDF!" (
  set /p OLDPID=<"!PIDF!"
  powershell -NoProfile -Command "$p=Get-Process -Id !OLDPID! -ErrorAction SilentlyContinue; if ($p -and $p.ProcessName -eq 'scrcpy') { exit 0 } else { exit 1 }" 2>nul
  if not errorlevel 1 (
    echo !DID!: scrcpy already running, PID=!OLDPID!
    endlocal
    exit /b 0
  )
)

REM Только подтверждённые в scrcpy 5.0.1 флаги (6.1): НЕТ --stay-awake,
REM НЕТ --keep-active / --screen-off-timeout. --no-control убран по решению
REM пользователя 2026-11-24 (нужно управлять мышью/клавиатурой).
REM Рабочий режим после замеров нагрузки ТВ: 854x480@12, 6 Мбит/с.
for /f %%p in ('powershell -NoProfile -Command "(Start-Process -FilePath '%SCRCPY%' -ArgumentList '-s','!SER!','--no-audio','--window-title=!TITLE!','--max-size=854','--max-fps=12','--video-bit-rate=6M' -PassThru).Id"') do set "NEWPID=%%p"
>"!PIDF!" echo !NEWPID!
echo !DID!: started scrcpy PID=!NEWPID! serial=!SER!
endlocal
exit /b 0
