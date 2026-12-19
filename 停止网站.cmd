@echo off
chcp 65001 >nul
setlocal
set "ROOT=%~dp0"
set "PS=powershell"
if exist "%ProgramFiles%\PowerShell\7\pwsh.exe" set "PS=%ProgramFiles%\PowerShell\7\pwsh.exe"
"%PS%" -NoProfile -ExecutionPolicy Bypass -File "%ROOT%scripts\10-stop-all.ps1"
pause
