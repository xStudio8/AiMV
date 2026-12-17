# 一键无头生成 UDE 通用音乐 MV（离线，不调用官方 AI）
# 先关闭 GUI 编辑器，再运行：pwsh Scripts/MV/pipelines/ude/run_generic_mv.ps1
$ErrorActionPreference = "Stop"

$editor = Join-Path $PSScriptRoot "..\..\..\..\Unreal\UE_5.8\Engine\Binaries\Win64\UnrealEditor.exe"
$project = $project = Join-Path $root "VirtualStudio.uproject"  # root 见下
$script = Join-Path $PSScriptRoot "generate_generic_mv.py"
$log = Join-Path $env:TEMP "ude_generic_mv.log"

$running = Get-Process -Name "UnrealEditor" -ErrorAction SilentlyContinue
if ($running) {
    throw "检测到 UE 编辑器正在运行（PID $($running.Id -join ',')），请先关闭再重试"
}

$p = Start-Process -FilePath $editor -ArgumentList @(
    $project,
    "-EnablePlugins=PythonScriptPlugin",
    "-ExecutePythonScript=$script",
    "-nullrhi", "-nosplash", "-nop4", "-unattended",
    "-abslog=$log"
) -Wait -PassThru

Write-Host "EXIT=$($p.ExitCode) LOG=$log"
if (Test-Path $log) {
    Select-String -Path $log -Pattern "\[UDE_GenericMV\]" |
        ForEach-Object { $_.Line }
}
exit $p.ExitCode
