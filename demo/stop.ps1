# Stops what start.ps1 has started: nothing else, and no data is deleted. Docker Desktop stays open.
. (Join-Path $PSScriptRoot 'common.ps1')
Write-Host "`nArrêt de la démo`n"

Get-Process Traffic -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $Program } | ForEach-Object {
    Write-Step 'Vue 3D'
    [void]$_.CloseMainWindow()
    if (-not $_.WaitForExit(5000)) { $_.Kill() }
}
$problem = $false
# the simulator first: the last measurements still reach MySQL
foreach ($module in @(@('simulator.server', 'Simulateur'), @('prediction.live', 'Prédictions'))) {
    if (Test-Module $module[0]) {
        Write-Step $module[1]
        if (-not (Test-Command { wsl -d $Distribution --cd $Root -- bash demo/module.sh stop $module[0] })) {
            Write-Problem "$($module[1]) ne s'arrête pas : fermez sa fenêtre."
            $problem = $true
        }
    }
}
if (Test-Command { docker info }) {
    Write-Step 'Kafka, MySQL et Grafana'
    if (-not (Test-Command { docker compose stop @Services })) { Write-Problem 'Docker ne répond pas.'; $problem = $true }
}
# last, to show the others stopping
if (Test-Module 'control.server') {
    Write-Step 'Centre de contrôle'
    if (-not (Test-Command { wsl -d $Distribution --cd $Root -- bash demo/module.sh stop control.server })) {
        Write-Problem 'le centre de contrôle ne s''arrête pas : fermez sa fenêtre.'
        $problem = $true
    }
}
if ($problem) { exit 1 }
Write-Host "`nTout est arrêté. Les données sont gardées.`n" -ForegroundColor Green
Start-Sleep 3
