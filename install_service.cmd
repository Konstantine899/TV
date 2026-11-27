@echo off
setlocal
REM Шаг 8: регистрация службы tv-fleet. СЕКРЕТОВ НЕ СОДЕРЖИТ (A8 / N13).
set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
set "NSSM=%ROOT%\nssm.exe"
REM Переносной CPython 3.12 x64 из runtime\python (PyYAML/psutil в vendor):
set "PY=%ROOT%\runtime\python\python.exe"

if not exist "%NSSM%" (
  echo ERROR: NSSM not found: %NSSM%
  exit /b 1
)
if not exist "%PY%" (
  echo ERROR: python.exe not found: %PY%  ^(install Python 3 + pip install -r requirements.txt^)
  exit /b 1
)

"%NSSM%" install tv-fleet "%PY%" "%ROOT%\tv_fleet.py" loop
"%NSSM%" set tv-fleet AppDirectory "%ROOT%"
"%NSSM%" set tv-fleet Start SERVICE_AUTO_START
"%NSSM%" set tv-fleet AppRestartDelay 5000
"%NSSM%" set tv-fleet AppStdout "%ROOT%logs\service-stdout.log"
"%NSSM%" set tv-fleet AppStderr "%ROOT%logs\service-stderr.log"

echo.
echo Service registered (headless, NO scrcpy - R18).
echo SMB credentials_mode=guest: no password in YAML/logs/state/scripts.
echo If 'uri' mode is ever enabled, set TV_MEDIA_PASS outside Git
echo (Credential Manager / machine variable), NOT in AppEnvironmentExtra (R7/R21).
echo Start with: net start tv-fleet
endlocal
