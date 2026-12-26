@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0scripts\setup.ps1" %*
set "code=%errorlevel%"
if "%~1"=="" pause
exit /b %code%
