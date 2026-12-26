@echo off
cd /d "%~dp0"
set "PYTHONNOUSERSITE=1"
set "PATH=%CD%\.env;%CD%\.env\Library\bin;%CD%\.env\Scripts;%PATH%"
".env\python.exe" -X utf8 recorder.py
if errorlevel 1 pause
