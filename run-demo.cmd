@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -File "%~dp0scripts\dev.ps1" demo
if errorlevel 1 pause
