# Keeps the computer and its screen awake while a simulation, a chain of Airflow or an action of the page runs, then stops by itself. No Windows setting is changed.
. (Join-Path $PSScriptRoot 'common.ps1')
Add-Type -Namespace Demo -Name Power -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint flags);'
$single = New-Object Threading.Mutex($false, 'UrbanTrafficDemoAwake')
if (-not $single.WaitOne(0)) { exit }              # already running
$missing = 0
while ($missing -lt 3) {                           # about a minute without any of them
    [void][Demo.Power]::SetThreadExecutionState([uint32]'0x80000003')      # continuous, system and display required
    Start-Sleep 20
    $busy = $false
    try { $busy = (Invoke-RestMethod "http://localhost:$ControlPort/api/busy" -TimeoutSec 5).busy }
    catch { try { [void](Invoke-RestMethod "http://localhost:$Port/api/status" -TimeoutSec 5); $busy = $true } catch { } }
    if ($busy) { $missing = 0 } else { $missing++ }
}
