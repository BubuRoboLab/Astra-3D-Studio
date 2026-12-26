@echo off
setlocal
cd /d "%~dp0"
set "PYTHONNOUSERSITE=1"
set "PATH=%CD%\.env;%CD%\.env\Library\bin;%CD%\.env\Scripts;%PATH%"
".env\python.exe" -B -X utf8 studio.py
if errorlevel 1 pause
