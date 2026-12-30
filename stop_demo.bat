@echo off
rem Stops what start_demo.bat has started. The data are kept.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0demo\stop.ps1"
if errorlevel 1 pause
