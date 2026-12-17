# 一键无头生成「基于 UDE 的 彩虹节拍 / SKM_Manny 完整音乐 MV」（全离线，不调用 MVNT 云）
# 先关闭 GUI 编辑器再运行；只读诊断不跑 UE。
$ErrorActionPreference = "Stop"

$editor = Join-Path (Resolve-Path (Join-Path $PSScriptRoot "..\..\..\..")).Path "Unreal\UE_5.8\Engine\Binaries\Win64\UnrealEditor.exe"
$project = $project = Join-Path $root "VirtualStudio.uproject"  # root 见下
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..\..")).Path
$script = Join-Path $PSScriptRoot "build_manny_mv.py"
$log = Join-Path $env:TEMP "ude_manny_mv.log"
$reportRoot = Join-Path $root ("Saved/MV/Log/" + (Get-Date -Format "yyyyMMdd"))

$running = Get-Process -Name "UnrealEditor" -ErrorAction SilentlyContinue
if ($running) {
    throw "检测到 UE 编辑器正在运行（PID $($running.Id -join ',')），请先关闭再重试"
}

foreach ($p in @($editor, $project, $script,
                 (Join-Path $root "Content\MV\Music\彩虹节拍音频.uasset"),
                 (Join-Path $root "Content\Characters\Mannequins\Meshes\SKM_Manny.uasset"),
                 (Join-Path $root "Content\Characters\Mannequin_UE4\Rigs\RTG_UE4Manny_UE5Manny.uasset"))) {
    if (-not (Test-Path -LiteralPath $p)) { throw "前置文件不存在: $p" }
}

$startEpoch = [int][double]::Parse((Get-Date -UFormat '%s'))
$startTime = Get-Date

$p = Start-Process -FilePath $editor -ArgumentList @(
    $project,
    "-EnablePlugins=PythonScriptPlugin",
    "-ExecutePythonScript=$script",
    "-nullrhi", "-nosplash", "-nop4", "-unattended",
    "-abslog=$log"
) -Wait -PassThru

Write-Host "EXIT=$($p.ExitCode) LOG=$log"
if (Test-Path -LiteralPath $log) {
    Select-String -Path $log -Pattern "\[UDE_MannyMV\]" |
        Select-Object -Last 25 | ForEach-Object { Write-Host $_.Line }
}

$reports = @(Get-ChildItem -LiteralPath $reportRoot -Recurse -ErrorAction SilentlyContinue `
    -Filter "UDE_MannyMV_result.json" |
    Where-Object { $_.LastWriteTime -ge $startTime.AddSeconds(-2) } |
    Sort-Object LastWriteTime -Descending)
if ($reports.Count -eq 0) { throw "本次运行没有新写 UDE_MannyMV_result.json" }

$r = Get-Content -LiteralPath $reports[0].FullName -Raw | ConvertFrom-Json
$verdictOk = ($r.verdict -eq 'PASS')
$completeOk = ($r.run_complete -eq $true)
$countOk = ($r.counts.FAIL -eq 0)
Write-Host ("REPORT={0} VERDICT={1} RUN_COMPLETE={2} FAILS={3}" -f `
    $reports[0].FullName, $r.verdict, $r.run_complete, $r.counts.FAIL)

if ($p.ExitCode -ne 0 -or -not $verdictOk -or -not $completeOk -or -not $countOk) {
    Write-Output "[UDE_MannyMV] VERDICT=FAIL"
    exit 1
}
Write-Output "[UDE_MannyMV] VERDICT=PASS"
exit 0
