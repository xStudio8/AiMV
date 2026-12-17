# send2ue headless auto-push wrapper
# Usage:
#   .\push_auto.ps1 -Char lanruo
#   .\push_auto.ps1 -Char lanruo -Blend D:\path\to\model.blend
#   .\push_auto.ps1 -Char lanruo -DryRun
param(
    [Parameter(Mandatory = $true)][string]$Char,
    [string]$Blend,
    [switch]$DryRun,
    [string]$BlenderExe = 'F:\tool\art\BlenderNPR\blender.exe',
    [string]$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..')).Path
)

$ErrorActionPreference = 'Stop'
$scriptDir = $PSScriptRoot
$reportPath = Join-Path $ProjectRoot "Saved\send2ue_auto\report_$Char.json"
$contentDir = Join-Path $ProjectRoot "Content\Characters\$Char"

# 1. check Unreal Editor is running
$ue = Get-Process -Name UnrealEditor -ErrorAction SilentlyContinue
if (-not $DryRun -and -not $ue) {
    throw 'Unreal Editor is not running. Start it (with Python remote enabled) before pushing.'
}
Write-Host "[send2ue] Unreal Editor: $(if ($ue) { 'running (PID ' + $ue.Id + ')' } else { 'not running (dry-run)' })"

# 2. build blender args
$py = Join-Path $scriptDir 'push_auto.py'
$blenderArgs = @('-b', '--factory-startup', '--python', $py, '--', '--char', $Char, '--json', $reportPath)
if ($Blend) { $blenderArgs += @('--blend', $Blend) }
if ($DryRun) { $blenderArgs += '--dry-run' }

# 3. run headless push
Write-Host "[send2ue] running: blender $($blenderArgs -join ' ')"
# Blender prints harmless teardown noise to stderr on exit; don't let that abort the wrapper.
$prevEap = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
& $BlenderExe @blenderArgs 2>&1 | ForEach-Object { Write-Host $_ }
$ErrorActionPreference = $prevEap

if (-not (Test-Path -LiteralPath $reportPath)) {
    throw "no report written: $reportPath"
}
$report = Get-Content -LiteralPath $reportPath -Raw -Encoding utf8 | ConvertFrom-Json

# 4. evaluate report
if (-not $report.ok) {
    throw "push failed: $($report.error)"
}
Write-Host "[send2ue] configured folders:"
$report.folders.PSObject.Properties | ForEach-Object { Write-Host "  $($_.Name) = $($_.Value)" }
Write-Host "[send2ue] export objects: $($report.export_objects -join ', ')"

if ($DryRun) {
    Write-Host '[send2ue] DRY-RUN OK (no push performed)'
    return
}

# 5. verify landed assets (log success != asset correct)
Start-Sleep -Seconds 2
if (Test-Path -LiteralPath $contentDir) {
    $assets = Get-ChildItem -LiteralPath $contentDir -Recurse -Filter *.uasset
    Write-Host "[send2ue] landed assets under $contentDir : $($assets.Count)"
    $assets | ForEach-Object { Write-Host "  $($_.FullName)" }
    if ($assets.Count -eq 0) {
        Write-Warning '[send2ue] WARNING: no .uasset landed. Check Unreal RPC server (restart Editor to clear stale timeout=0) and import log.'
    }
} else {
    Write-Warning "[send2ue] WARNING: content dir not created: $contentDir"
}
Write-Host '[send2ue] DONE'
