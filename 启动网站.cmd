@echo off
chcp 65001 >nul
setlocal
set "ROOT=%~dp0"
set "PS=powershell"
if exist "%ProgramFiles%\PowerShell\7\pwsh.exe" set "PS=%ProgramFiles%\PowerShell\7\pwsh.exe"
"%PS%" -NoProfile -ExecutionPolicy Bypass -File "%ROOT%scripts\12-start-all.ps1"
if errorlevel 1 (
  echo.
  echo Startup failed. Run scripts\deploy-all.ps1 for the first-time deployment.
  pause
  exit /b 1
)
start "" "http://127.0.0.1:8080"
echo.
echo Platform: http://127.0.0.1:8080
pause
