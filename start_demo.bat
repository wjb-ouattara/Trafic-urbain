@echo off
rem Starts the whole demo, see demo\start.ps1. To stop everything: stop_demo.bat
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0demo\start.ps1"
if errorlevel 1 pause
