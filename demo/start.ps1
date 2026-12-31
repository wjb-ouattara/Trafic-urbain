# Starts the control centre, Docker (Kafka, MySQL, Grafana), the simulator, the predictions, then the other screens.
# Without Docker, the city and the accident still work: only the predictions are missing.
. (Join-Path $PSScriptRoot 'common.ps1')
$Host.UI.RawUI.WindowTitle = 'Démo du trafic urbain'
$Scenario = 'scenarios/morning_demo.yaml'    # the first predictions come after 30 simulated minutes: 3 minutes
$Speed = 10

function Get-Status {
    try { return Invoke-RestMethod "http://localhost:$Port/api/status" -TimeoutSec 3 } catch { return $null }
}

function Test-Port($Number) {
    $client = New-Object Net.Sockets.TcpClient
    try { $client.Connect('127.0.0.1', $Number); return $true } catch { return $false } finally { $client.Dispose() }
}

function Start-Docker {
    if (Test-Command { docker info }) { return $true }
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { return $false }
    Write-Step 'Ouverture de Docker Desktop (1 à 2 minutes)...'
    if (-not (Test-Command { docker desktop start --timeout 180 })) { return $false }
    return Test-Command { docker info }
}

# In its own minimised window: closing it stops the program
function Start-Module($Name, $Title, $Settings) {
    $arguments = "/c title $Title & wsl -d $Distribution --cd `"$Root`" -- env $Settings bash demo/module.sh run $Name || pause"
    Start-Process cmd.exe -ArgumentList $arguments -WindowStyle Minimized
}

Write-Host "`nDémo du trafic urbain`n"
foreach ($file in 'web\dist\index.html', 'data\city\city.net.xml', '.venv') {
    if (-not (Test-Path $file)) { Write-Problem "$file manque : voir le README."; exit 1 }
}

$status = Get-Status
if (-not $status -and (Test-Port $Port)) {
    Write-Problem "un ancien simulateur occupe déjà le port $Port. Fermez sa fenêtre, puis relancez la démo."
    exit 1
}
if ($status -and $status.kafka -eq 'off') {
    Write-Problem "le simulateur tourne déjà, mais sans Kafka. Lancez stop_demo.bat ou fermez sa fenêtre, puis relancez la démo."
    exit 1
}

# first of all: the page then shows the other services starting
$page = "http://localhost:$ControlPort"
if (-not (Test-Module 'control.server')) {
    Write-Step 'Centre de contrôle...'
    if (Test-Port $ControlPort) { Write-Problem "le port $ControlPort est déjà pris par un autre programme : pas de centre de contrôle." }
    else {
        Start-Module 'control.server' 'Centre de controle' "PORT=$ControlPort SIMULATOR=http://localhost:$Port"
        $limit = (Get-Date).AddSeconds(60)
        while (-not (Test-Port $ControlPort) -and (Get-Date) -lt $limit) { Start-Sleep -Milliseconds 500 }
    }
}
if (Test-Module 'control.server') { Start-Process $page }
else { Write-Problem 'le centre de contrôle ne répond pas. La ville et les prédictions marchent sans lui.' }

Write-Step 'Kafka, MySQL et Grafana...'
$predictions = $false
if (-not (Test-Path '.env')) { Write-Problem 'le fichier .env manque : voir le README. Pas de prédictions.' }
elseif (-not (Test-Path 'data\model\traffic_model.txt')) { Write-Problem 'le modèle manque dans data\model. Pas de prédictions.' }
elseif (-not (Start-Docker)) { Write-Problem "Docker ne démarre pas. La ville et l'accident marchent, mais sans prédictions." }
elseif (-not (Test-Command { docker compose up -d --wait --wait-timeout 180 @Services })) {
    Write-Problem "Kafka, MySQL ou Grafana ne répond pas. La ville et l'accident marchent, mais sans prédictions."
}
else { $predictions = $true }

if ($status) { Write-Step 'Le simulateur tourne déjà : la simulation en cours continue.' }
else {
    Write-Step 'Simulateur...'
    $settings = "PORT=$Port SCENARIO=$Scenario SPEED=$Speed PAUSED=1"
    if ($predictions) { $settings += ' KAFKA=localhost:9092' }
    Start-Module 'simulator.server' 'Simulateur' $settings
    $limit = (Get-Date).AddSeconds(120)
    while (-not (Get-Status)) {
        if ((Get-Date) -gt $limit) { Write-Problem 'le simulateur ne répond pas. Son message est dans sa fenêtre, en bas de l''écran.'; exit 1 }
        Start-Sleep 1
    }
}
if ($predictions -and -not (Test-Module 'prediction.live')) {
    Write-Step 'Prédictions...'
    Start-Module 'prediction.live' 'Predictions' 'KAFKA=localhost:9092'
    Start-Sleep 8
    if (-not (Test-Module 'prediction.live')) { Write-Problem 'les prédictions se sont arrêtées. Le message est dans leur fenêtre.' }
}

# the computer would otherwise sleep after a few minutes without mouse nor keyboard, and freeze everything
Start-Process powershell.exe -WindowStyle Hidden -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSScriptRoot\awake.ps1`""
if ((Get-CimInstance Win32_Battery -ErrorAction SilentlyContinue).BatteryStatus -contains 1) {
    Write-Problem "le PC est sur batterie. Branchez-le : la démo consomme beaucoup, et la vue 3D peut être plus lente."
}

Write-Step 'Ouverture des écrans...'
if ($predictions) { Start-Process 'http://localhost:3001/d/traffic' }
if (Get-Process Traffic -ErrorAction SilentlyContinue) { Write-Step 'La vue 3D est déjà ouverte.' }
elseif (Test-Path $Program) {
    # a window without border, as large as the screen: it stays in place when another window comes in front
    $screen = Get-CimInstance Win32_VideoController | Where-Object CurrentHorizontalResolution | Select-Object -First 1
    $size = "-screen-width $($screen.CurrentHorizontalResolution) -screen-height $($screen.CurrentVerticalResolution)"
    Start-Process $Program -ArgumentList "-screen-fullscreen 0 -popupwindow $(if ($screen) { $size })"
}
else { Write-Problem "la vue 3D n'est pas construite. Dans Unity : menu Traffic, puis Build Application." }

if ($status) { Write-Host "`nLa démo est prête." -ForegroundColor Green }
else { Write-Host "`nLa démo est prête, en pause. Cliquez sur Reprendre dans la page web, onglet Simulation, pour la lancer." -ForegroundColor Green }
Write-Host "Pour tout arrêter : stop_demo.bat`n"
Start-Sleep 5
