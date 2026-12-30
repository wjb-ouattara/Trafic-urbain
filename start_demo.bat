@echo off
rem Starts the whole demo: the simulator (in WSL), the control centre (browser) and the 3D view (Windows program).
setlocal
chcp 65001 >nul
title Démo du trafic urbain
set DISTRO=Ubuntu-24.04
set PORT=8001
rem first scenario: short rush hour. The other ones are one click away in the control centre and in the 3D view.
set SCENARIO=scenarios/demo_rush_hour.yaml
set PROGRAM=%~dp0unity\Build\Traffic.exe

curl -s -o nul -m 2 http://localhost:%PORT%/api/scenarios
if not errorlevel 1 (
    echo Le simulateur tourne déjà : la simulation en cours continue.
    echo Pour repartir de l'heure de pointe, fermez sa fenêtre, puis relancez cette démo.
    goto ready
)
echo Démarrage du simulateur...
start "Simulateur - fermer cette fenêtre pour l'arrêter" /min wsl -d %DISTRO% --cd "%~dp0." -- env PORT=%PORT% SCENARIO=%SCENARIO% .venv/bin/python -m simulator.server
set /a TRIES=0
:wait
set /a TRIES+=1
if %TRIES% gtr 60 (
    echo Le simulateur ne répond pas. Regardez le message dans sa fenêtre, en bas de l'écran.
    pause
    exit /b 1
)
ping -n 2 127.0.0.1 >nul
curl -s -o nul -m 2 http://localhost:%PORT%/api/scenarios
if errorlevel 1 goto wait

:ready
echo Ouverture du centre de contrôle et de la vue 3D...
start "" http://localhost:%PORT%
if not exist "%PROGRAM%" (
    echo La vue 3D n'est pas construite. Dans Unity : menu Traffic, puis Build Application.
    pause
    exit /b 1
)
start "" "%PROGRAM%"
