@echo off
setlocal
set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"

net session >nul 2>&1
if %errorlevel% neq 0 (
  echo Requesting administrator elevation...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)

echo Running portable setup from %ROOT%
powershell -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\tools\setup-admin.ps1"
exit /b %errorlevel%
