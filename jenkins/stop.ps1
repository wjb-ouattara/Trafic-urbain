# Stops the Windows agent and Jenkins. The past builds are kept.
. (Join-Path $PSScriptRoot '..\demo\common.ps1')
$file = 'D:\jenkins-agent\agent.pid'
if (Test-Path $file) {
    # the number may belong to another program by now: only our own Java is stopped
    Get-Process -Id (Get-Content $file) -ErrorAction SilentlyContinue |
        Where-Object { $_.Path -eq 'D:\jenkins-agent\java\bin\java.exe' } | Stop-Process
    Remove-Item $file
}
if (-not (Test-Command { docker compose stop jenkins })) { Write-Problem 'Docker ne répond pas.'; exit 1 }
Write-Host 'Jenkins est arrêté.' -ForegroundColor Green
