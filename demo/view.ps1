# Opens the 3D view, unless it is already there. Also used by the control centre.
. (Join-Path $PSScriptRoot 'common.ps1')
if (Get-Process Traffic -ErrorAction SilentlyContinue) { Write-Step 'La vue 3D est déjà ouverte.' }
elseif (Test-Path $Program) {
    # a window without border, as large as the screen: it stays in place when another window comes in front
    $screen = Get-CimInstance Win32_VideoController | Where-Object CurrentHorizontalResolution | Select-Object -First 1
    $size = "-screen-width $($screen.CurrentHorizontalResolution) -screen-height $($screen.CurrentVerticalResolution)"
    Start-Process $Program -ArgumentList "-screen-fullscreen 0 -popupwindow $(if ($screen) { $size })"
}
else { Write-Problem "la vue 3D n'est pas construite. Dans Unity : menu Traffic, puis Build Application."; exit 1 }
