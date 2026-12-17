[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true)]
    [ValidateNotNullOrEmpty()]
    [string]$MoviePipelineConfig,

    [string]$Map,
    [string]$LevelSequence,
    [string]$ProjectPath = (Join-Path (Split-Path -Parent $PSScriptRoot) "ACOMAnimationSample.uproject"),
    [string]$UnrealEditorCmd = "D:\Unreal\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe",
    [string]$DeviceProfile = "ACOM_MRQ_2048"
)

$ErrorActionPreference = "Stop"

if ($LevelSequence -and -not $Map) {
    throw "Specify -Map when using -LevelSequence. For a queue asset, omit both."
}

$ProjectPath = (Resolve-Path -LiteralPath $ProjectPath).Path
$UnrealEditorCmd = (Resolve-Path -LiteralPath $UnrealEditorCmd).Path

$projectDirectory = Split-Path -Parent $ProjectPath
$deviceProfilesPath = Join-Path $projectDirectory "Saved\Config\WindowsEditor\DeviceProfiles.ini"
if (-not (Test-Path -LiteralPath $deviceProfilesPath -PathType Leaf)) {
    throw "Device Profile config not found: $deviceProfilesPath"
}

$deviceProfiles = [System.IO.File]::ReadAllText($deviceProfilesPath)
$profileRegistration = "+DeviceProfileNameAndTypes=$DeviceProfile,Windows"
$profileSection = "[$DeviceProfile DeviceProfile]"
if (-not $deviceProfiles.Contains($profileRegistration) -or
    -not $deviceProfiles.Contains($profileSection)) {
    throw "Profile '$DeviceProfile' is not registered in $deviceProfilesPath."
}

$arguments = @($ProjectPath)
if ($Map) {
    $arguments += $Map
}
$arguments += "-game"
if ($LevelSequence) {
    $arguments += "-LevelSequence=$LevelSequence"
}
$arguments += @(
    "-MoviePipelineConfig=$MoviePipelineConfig",
    "-dp.Override=$DeviceProfile",
    "-ExecCmds=dp.LogActiveDeviceProfile",
    "-unattended",
    "-nop4",
    "-NoSplash",
    "-log"
)

Write-Host "Using Device Profile: $DeviceProfile"
Write-Host "Movie Pipeline config: $MoviePipelineConfig"
Write-Host "Unreal command: $UnrealEditorCmd"

if ($PSCmdlet.ShouldProcess($MoviePipelineConfig, "Render with $DeviceProfile")) {
    & $UnrealEditorCmd @arguments
    $exitCode = $LASTEXITCODE
    if ($exitCode -ne 0) {
        throw "UnrealEditor-Cmd exited with code $exitCode."
    }
}
