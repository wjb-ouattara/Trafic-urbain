# Shared by start.ps1 and stop.ps1. Windows PowerShell 5.1, already there on Windows 11.
$Root = Split-Path $PSScriptRoot -Parent
$Distribution = 'Ubuntu-24.04'          # name of the WSL distribution holding .venv
$Port = 8001
$ControlPort = 8002              # the page showing all the services
$Program = Join-Path $Root 'unity\Build\Traffic.exe'
$Services = 'kafka', 'mysql', 'grafana'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Set-Location $Root

function Write-Step($Text) { Write-Host "  $Text" }
function Write-Problem($Text) { Write-Host "  ATTENTION : $Text" -ForegroundColor Yellow }

# Run a program without showing what it says. True if it succeeded.
function Test-Command([scriptblock]$Command) {
    $ErrorActionPreference = 'Continue'
    try { & $Command *> $null } catch { return $false }
    return $LASTEXITCODE -eq 0
}

# Is a program of the demo running? Its number is written by Start-Module, and may belong to another program by now.
function Test-Module($Name) {
    return Test-Command { wsl -d $Distribution --cd $Root -- bash demo/module.sh check $Name }
}
