#Requires -Version 5.1
# 一键无头批量 UDE/Manny MV：只读门禁 -> UE 编排 -> 逐份报告契约校验 -> 独立外部验收。
# 先关闭 GUI 编辑器；不删除/覆盖任何文件，不复用单首启动器的硬编码过滤。
$ErrorActionPreference = "Stop"

$root    = $env:MV_PROJECT_ROOT; if (-not $root) { $root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..')).Path }
$setup   = Join-Path $root "Scripts\MV"
$udeDir  = Join-Path $setup "pipelines\ude"
$here    = $udeDir
$editor  = Join-Path $root "Unreal\UE_5.8\Engine\Binaries\Win64\UnrealEditor.exe"
$project = Join-Path $root "VirtualStudio.uproject"
$script  = Join-Path $udeDir "build_batch_mv.py"
$log     = Join-Path $env:TEMP "ude_batch_mv.log"

$singlePy     = Join-Path $udeDir "build_manny_mv.py"
$contractPy   = Join-Path $udeDir "ude_batch_contract.py"
$verifyBatch  = Join-Path $udeDir "verify_ude_batch.py"
$batchConfig  = Join-Path $udeDir "batch_mv.json"
$singleConfig = Join-Path $udeDir "manny_mv.json"
$mvReport     = Join-Path $setup "mv_report.py"
$ifacePy      = Join-Path $here "verify_ude_interfaces.py"
$assetsPy     = Join-Path $here "verify_ude_assets.py"

# 只读门禁共享调用器：消费退出码 + stdout 的 VERDICT=PASS，任一不满足即 throw。
# PowerShell 原生命令 stdout 会污染函数成功流：2>&1 合并后逐行复制文本，再交给
# Out-Host 挡掉成功流；只用 $LASTEXITCODE 判退出码，不写 $ok -eq $false 这类
# 会被数组过滤器吞掉的写法。临时降 EAP 是因为 PS 5.1 会把原生命令 stderr
# 包成 NativeCommandError，在调用方 EAP=Stop 下会提前终止。
function Invoke-UDEGate {
    param(
        [Parameter(Mandatory = $true)][string] $Label,
        [Parameter(Mandatory = $true)][string] $Script,
        [string[]] $GateArgs = @()
    )
    Write-Host "[UDE_BatchMV] 只读门禁: $Label -> python $Script $($GateArgs -join ' ')"
    $gateLines = New-Object 'System.Collections.Generic.List[string]'
    $prevEap = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        & python $Script @GateArgs 2>&1 | ForEach-Object {
            $gateLines.Add([string]$_)
            $_
        } | Out-Host
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prevEap
    }
    $gateText = ($gateLines -join [Environment]::NewLine)
    if ($code -ne 0) {
        throw "只读门禁 FAIL ($Label): python 退出码 $code 非 0 (script=$Script)"
    }
    if ($gateText -notmatch 'VERDICT\s*=\s*PASS') {
        throw "只读门禁 FAIL ($Label): stdout 未确认 VERDICT=PASS (script=$Script, output=$gateText)"
    }
    Write-Host "[UDE_BatchMV] 只读门禁 PASS: $Label"
}

# 本次运行起点：报告必须比它新，杜绝同日残留的旧报告假通过。
# MV_LOG_DATE 与起点用同一个 Get-Date，避免跨零点落到不同日期目录。
$startTime = Get-Date
$startEpoch = [double]::Parse((Get-Date -UFormat '%s'))

try {
    # 1) 编辑器占用门禁
    $running = Get-Process -Name "UnrealEditor" -ErrorAction SilentlyContinue
    if ($running) {
        throw "检测到 UE 编辑器正在运行（PID $($running.Id -join ',')），请先关闭再重试"
    }

    # 2) 前置文件检查（任一缺失即 throw）
    $required = @(
        $editor,
        $project,
        $script,
        $singlePy,
        $contractPy,
        $verifyBatch,
        $ifacePy,
        $assetsPy,
        $batchConfig,
        $singleConfig,
        $mvReport,
        (Join-Path $setup "workflow\s01_preprod\examples\最初的翅膀.json"),
        (Join-Path $setup "workflow\s01_preprod\examples\秦王破阵歌.json"),
        (Join-Path $setup "workflow\s01_preprod\examples\青云之恋.json"),
        (Join-Path $root "Content\MV\Music\最初的翅膀音频.uasset"),
        (Join-Path $root "Content\MV\Music\秦王破阵歌音频.uasset"),
        (Join-Path $root "Content\MV\Music\青云之恋音频.uasset"),
        (Join-Path $root "Content\Characters\UE5_Mannequins\Meshes\SKM_Manny.uasset"),
        (Join-Path $root "Content\Characters\UE5_Mannequins\Rigs\RTG_UEFN_to_UE5_Mannequin.uasset")
    )
    foreach ($f in $required) {
        if (-not (Test-Path -LiteralPath $f -PathType Leaf)) {
            throw "前置文件不存在: $f"
        }
    }

    # 2b) 共享动画前置（只读清点，不写盘、不删文件）
    #     RETARGETED_PATH 是跨案例共享键：build_manny_mv.py:795-797 在骨架回读
    #     异常时会 run_batch_retarget 重生成同名动画并 save_directory(..., True)
    #     整目录写盘，可能覆盖别的歌 / 别的管线的产物。启动 UE 前必须确认
    #     12 支 Anim_*.uasset 齐全且不是占位/损坏文件。
    $animDir = Join-Path $root "Content\MV\UDE\Motions\Manny_Dance"
    $animFiles = @(Get-ChildItem -LiteralPath $animDir -Filter "Anim_*.uasset" -File -ErrorAction SilentlyContinue)
    if ($animFiles.Count -ne 12) {
        throw "共享动画前置 FAIL: $animDir 期望 12 支 Anim_*.uasset，实得 $($animFiles.Count) 支；请人工执行补回共享动画后再重试（禁止启动 UE）"
    }
    foreach ($a in $animFiles) {
        if ($a.Length -lt 102400) {
            throw "共享动画前置 FAIL: $($a.FullName) 期望 Length -ge 102400，实测 $($a.Length) 字节；疑似占位/损坏，请人工执行修复后再重试"
        }
    }
    Write-Host "[UDE_BatchMV] 共享动画 $($animFiles.Count) 支 (Length -ge 102400):"
    foreach ($a in ($animFiles | Sort-Object Name)) {
        Write-Host ("  {0}  {1} bytes" -f $a.Name, $a.Length)
    }

    # 3) 显式固定并清空环境变量残留（参考 run_chuying_pipeline.ps1:61-68）
    #    MV_LOG_UNIQUE 必须清空：值恰为 "1" 时 mv_log 会给报告加 HHMMSS 前缀，
    #    固定文件名就找不到，导致假 FAIL / 误用旧报告假 PASS。
    $env:MV_LOG_ROOT      = Join-Path $setup "log"
    $env:MV_LOG_DATE      = $startTime.ToString('yyyyMMdd')
    $env:MV_LOG_UNIQUE    = ""
    $env:UDE_MV_BATCH     = $batchConfig
    $env:UDE_MV_CONFIG    = $singleConfig
    $env:MV_MIN_COMMIT_GB = "2.0"
    Write-Host "MV_LOG_ROOT=$($env:MV_LOG_ROOT)"
    Write-Host "MV_LOG_DATE=$($env:MV_LOG_DATE) MV_LOG_UNIQUE='(empty)'"
    Write-Host "UDE_MV_BATCH=$($env:UDE_MV_BATCH)"
    Write-Host "UDE_MV_CONFIG=$($env:UDE_MV_CONFIG) MV_MIN_COMMIT_GB=$($env:MV_MIN_COMMIT_GB)"

    # 报告根目录跟随环境变量，不硬编码。
    $reportRoot = $env:MV_LOG_ROOT

    # 4) 启动 UE 之前：依次跑两个只读门禁（退出码 + stdout VERDICT=PASS 双重判定）
    Invoke-UDEGate -Label "接口/配置一致性 (verify_ude_interfaces.py)" -Script $ifacePy
    Invoke-UDEGate -Label "UDE 资产内容体检 + envelope (verify_ude_assets.py --report)" -Script $assetsPy -GateArgs @("--report")

    # 5) 启动 UE 无头编排器
    $p = Start-Process -FilePath $editor -ArgumentList @(
        $project,
        "-EnablePlugins=PythonScriptPlugin",
        "-ExecutePythonScript=$script",
        "-nullrhi", "-nosplash", "-nop4", "-unattended",
        "-abslog=$log"
    ) -Wait -PassThru

    Write-Host "EXIT=$($p.ExitCode) LOG=$log"
    if (Test-Path -LiteralPath $log -PathType Leaf) {
        # -SimpleMatch：避免 "[UDE_BatchMV]" 被当成正则字符类而失真。
        Select-String -Path $log -SimpleMatch -Pattern "[UDE_BatchMV]" |
            Select-Object -Last 25 | ForEach-Object { Write-Host $_.Line }
    }
    if ($p.ExitCode -ne 0) {
        throw "UnrealEditor 退出码非 0: $($p.ExitCode)"
    }

    # 6) 期望的报告名：2 份全局 + 每首歌 1 份（从 batch_mv.json 读 songs，不硬编码）
    #    注意：UDEAssetAudit_result.json 是门禁自己落的报告，绝不能混进批量报告列表。
    $batchCfg = Get-Content -LiteralPath $batchConfig -Raw -Encoding UTF8 | ConvertFrom-Json
    $songNames = @($batchCfg.songs | ForEach-Object { [string]$_.song })
    if ($songNames.Count -eq 0) { throw "batch_mv.json 的 songs 列表为空" }
    $expectedNames = @("ContentAudit_result.json", "UDE_BatchMV_result.json")
    foreach ($s in $songNames) {
        $expectedNames += "UDE_MV_$($s)_result.json"
    }

    # 本次新写且「各一份」；不 Sort-Object 取最新一份，缺任一份 / 多于一份都 throw。
    $cutoff = $startTime.AddSeconds(-2)
    $reportPaths = @{}
    foreach ($name in $expectedNames) {
        $hits = @(Get-ChildItem -LiteralPath $reportRoot -Recurse -File -ErrorAction SilentlyContinue |
                  Where-Object { $_.Name -eq $name -and $_.LastWriteTime -ge $cutoff })
        if ($hits.Count -ne 1) {
            throw "报告 $name 期望本次新写恰好 1 份，实得 $($hits.Count) 份 (root=$reportRoot, cutoff=$cutoff)"
        }
        $reportPaths[$name] = $hits[0].FullName
        Write-Host "[UDE_BatchMV] REPORT $name -> $($hits[0].FullName)"
    }

    # 7) 逐份用统一报告契约 CLI 校验（原生命令 2>&1 | Out-Host 挡掉成功流，
    #    只用 $LASTEXITCODE 判定，否则 "$ok -eq $false" 会退化成数组过滤器）。
    foreach ($name in $expectedNames) {
        $rp = $reportPaths[$name]
        Write-Host "[UDE_BatchMV] mv_report --verify $rp"
        & python $mvReport --verify $rp --run-start $startEpoch --require-checks --require-sources 2>&1 | Out-Host
        if ($LASTEXITCODE -ne 0) {
            throw "mv_report 契约校验失败 (exit=$LASTEXITCODE): $rp"
        }
    }

    # 8) 独立外部验收器：契约层现场重算 + 磁盘真值 / paths 模板 / excluded / epoch
    $batchReport = $reportPaths["UDE_BatchMV_result.json"]
    Write-Host "[UDE_BatchMV] verify_ude_batch --verify $batchReport"
    & python $verifyBatch --verify $batchReport --run-start $startEpoch 2>&1 | Out-Host
    if ($LASTEXITCODE -ne 0) {
        throw "独立外部验收失败 (exit=$LASTEXITCODE): $batchReport"
    }

    # 9) 最终报告验收阶段复跑接口门禁：防止 UE 生成过程中配置被改动后仍判 PASS
    Invoke-UDEGate -Label "接口/配置一致性复检 (UE 生成后)" -Script $ifacePy
}
catch {
    Write-Host "[UDE_BatchMV] ERROR: $($_.Exception.Message)"
    Write-Output "[UDE_BatchMV] VERDICT=FAIL"
    exit 1
}

Write-Output "[UDE_BatchMV] VERDICT=PASS"
exit 0
