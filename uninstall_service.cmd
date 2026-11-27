@echo off
setlocal
set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
REM Шаг 8.3 / откат 10.4: остановить и удалить службу. Медиа и шару НЕ трогаем.
set "NSSM=%ROOT%\nssm.exe"
"%NSSM%" stop tv-fleet
"%NSSM%" remove tv-fleet confirm
echo tv-fleet service removed. Media and SMB share are untouched.
endlocal
