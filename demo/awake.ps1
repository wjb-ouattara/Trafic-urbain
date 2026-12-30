# Keeps the computer and its screen awake while the simulator runs, then stops by itself. No Windows setting is changed.
. (Join-Path $PSScriptRoot 'common.ps1')
Add-Type -Namespace Demo -Name Power -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint flags);'
$single = New-Object Threading.Mutex($false, 'UrbanTrafficDemoAwake')
if (-not $single.WaitOne(0)) { exit }              # already running
$missing = 0
while ($missing -lt 3) {                           # about a minute without the simulator
    [void][Demo.Power]::SetThreadExecutionState([uint32]'0x80000003')      # continuous, system and display required
    Start-Sleep 20
    try { [void](Invoke-RestMethod "http://localhost:$Port/api/status" -TimeoutSec 5); $missing = 0 } catch { $missing++ }
}
