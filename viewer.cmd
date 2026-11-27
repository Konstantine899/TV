@echo off
setlocal enabledelayedexpansion
REM Шаг 6: витрина scrcpy x9 в СЕССИИ ПОЛЬЗОВАТЕЛЯ. В службу НЕ входит (R18).
REM Запуск: вручную или Task Scheduler -> "At logon" (решение 15).
set "ROOT=%~dp0"
set "PY=%ROOT%runtime\python\python.exe"
set "SCRCPY=%ROOT%bin\scrcpy\scrcpy.exe"
set "LOGS=%ROOT%logs"
if not exist "%LOGS%" mkdir "%LOGS%"

if not exist "%SCRCPY%" (
  echo ERROR: scrcpy not found: %SCRCPY%
  exit /b 1
)

REM tv_fleet.py viewer-spec печатает "device_id;serial" из state.json
REM (fallback - fleet.yaml), поэтому ARP-обнаруженные адреса тоже работают.
REM 2026-11-24: прямой вызов в for /f с кавычками давал "filename syntax
REM is incorrect" и витрина не стартовала. Сначала пишем spec в файл,
REM затем читаем файл — надёжно и в cmd, и при запуске из PowerShell.
REM Запуск одного ТВ вынесен в view-one.cmd, чтобы правила не расходились.
set "SPEC=%TEMP%\tv-fleet-viewer-spec.txt"
"%PY%" "%ROOT%tv_fleet.py" viewer-spec > "%SPEC%"
for /f "usebackq tokens=1,2 delims=;" %%A in ("%SPEC%") do (
  call "%ROOT%view-one.cmd" %%A %%B
)
del "%SPEC%" >nul 2>&1

echo.
echo Витрина заполнена. Останов: taskkill /IM scrcpy.exe /F
endlocal
exit /b 0
