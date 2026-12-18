# XCC standardisation PoC - end-to-end orchestrator.
# Usage:
#   .\run_poc.ps1                 # full chain (UE reference export -> Blender -> UE import -> restart)
#   .\run_poc.ps1 -SkipStep1      # reuse existing Reference FBXes
#   .\run_poc.ps1 -SkipFritia     # skip the external MMD inventory (faster)
#   .\run_poc.ps1 -NoRestart      # do not reopen the GUI editor at the end
#   .\run_poc.ps1 -Paths          # print resolved paths only, no UE / Blender
#   .\run_poc.ps1 -Config <path>  # use another shared config (e.g. unified layout)
param(
    [string]$Config,
    [switch]$SkipStep1,
    [switch]$SkipFritia,
    [switch]$NoRestart,
    [switch]$Validate,
    [switch]$Cleanup,
    [switch]$CleanupConfirm,
    [switch]$RealBlender,
    [switch]$Paths
)

$ErrorActionPreference = 'Stop'
$configPath = if ($Config) { (Resolve-Path $Config).Path } else { Join-Path $PSScriptRoot 'poc_config.json' }
if (-not (Test-Path $configPath)) { throw "pipeline config not found: $configPath" }

# xcc_paths.py is the single source of truth for path expansion; PowerShell never
# hardcodes a project root and never re-implements the ${...} substitution.
$pythonCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pythonCmd) { $pythonCmd = Get-Command py -ErrorAction SilentlyContinue }
if (-not $pythonCmd) { throw 'python 3 is required to resolve the shared pipeline config' }
$resolver = Join-Path (Split-Path $configPath -Parent) 'xcc_paths.py'
if ($pythonCmd.Name -eq 'py') {
    $cfgLines = & $pythonCmd.Source '-3' $resolver '--json' '--config' $configPath
} else {
    $cfgLines = & $pythonCmd.Source $resolver '--json' '--config' $configPath
}
if ($LASTEXITCODE -ne 0) { throw "failed to resolve pipeline config, see $resolver" }
$cfg = ($cfgLines -join "`n") | ConvertFrom-Json

# 落盘的旧版 step3 报告（无 verdict / table_saved / save_unknown）不能算通过证据。
# 不删文件，只在动作开始前醒目提示，避免人工把历史产物误读成「XCC 已通」。
if (-not $Paths -and (Test-Path -LiteralPath $cfg.report_path)) {
    $oldRep = Get-Content -LiteralPath $cfg.report_path -Raw -Encoding utf8 | ConvertFrom-Json
    $oldNames = @($oldRep.PSObject.Properties.Name)
    $missingPoc = @('verdict', 'table_saved', 'save_unknown') |
        Where-Object { $oldNames -notcontains $_ }
    if ($missingPoc.Count -gt 0) {
        Write-Warning "[PoC] 落盘的 step3 报告是旧格式（缺 $($missingPoc -join ',')），不能作为通过证据: $($cfg.report_path)；本编排会在 step3 前删除它并重跑"
    }
}

# UE / Blender scripts read the same config through these variables.
$env:XCC_PIPELINE_CONFIG = $configPath
$env:XCC_PIPELINE_ROOT = Split-Path $configPath -Parent

$logs = Split-Path $cfg.report_path -Parent
New-Item -ItemType Directory -Force -Path $logs | Out-Null
$editorLog = $cfg.editor_log

function Close-GuiEditor {
    Get-Process -Name UnrealEditor -ErrorAction SilentlyContinue | ForEach-Object {
        $null = $_.CloseMainWindow()
        $null = $_.WaitForExit(30000)
    }
    if (Get-Process -Name UnrealEditor -ErrorAction SilentlyContinue) {
        throw 'GUI editor did not close (unsaved content?). Save manually and rerun.'
    }
}

# 编辑器日志是持久化的：只在「本次启动后追加的字节」里找 DONE，
# 否则上一次残留的 XCC_STEP1_DONE 会让 step 1 直接假成功。
function Read-LogTail([string]$path, [long]$offset) {
    if (-not (Test-Path -LiteralPath $path)) { return '' }
    $size = (Get-Item -LiteralPath $path).Length
    if ($size -lt $offset) { $offset = 0 }   # 编辑器重启会重建日志，新文件从 0 读
    if ($size -le $offset) { return '' }
    $fs = [IO.File]::Open($path, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::ReadWrite)
    try {
        $null = $fs.Seek($offset, [IO.SeekOrigin]::Begin)
        $sr = [IO.StreamReader]::new($fs, [Text.Encoding]::UTF8, $true)
        try { return $sr.ReadToEnd() } finally { $sr.Dispose() }
    } finally { $fs.Dispose() }
}

function Get-LogOffset([string]$path) {
    if (Test-Path -LiteralPath $path) { return (Get-Item -LiteralPath $path).Length } else { return 0 }
}

# WindowsPowerShell 5.1 下 @($null).Count 为 1：报告里缺字段会被误当成「有内容」。
# 统一按「字段存在 + 元素非 null」取数组，缺字段一律 0 项。
function Get-ReportItems($obj, [string]$name) {
    if (-not $obj -or -not ($obj.PSObject.Properties.Name -contains $name)) { return @() }
    return @($obj.$name | Where-Object { $null -ne $_ })
}

function Wait-LogMarker([string]$marker, [long]$startOffset, $Process = $null, [int]$seconds = 180) {
    $deadline = (Get-Date).AddSeconds($seconds)
    $pattern = [regex]::Escape($marker)
    while ((Get-Date) -lt $deadline) {
        if ((Read-LogTail $editorLog $startOffset) -match $pattern) { return $true }
        if ($Process -and $Process.HasExited) { break }
        Start-Sleep -Seconds 3
    }
    # 进程退出/超时时再读一次，避免「刚写完就退出」被误判
    return ((Read-LogTail $editorLog $startOffset) -match $pattern)
}

if ($Paths) {
    $cfg.roots | ConvertTo-Json -Depth 4
    [pscustomobject]@{
        config        = $cfg._config_file
        layout        = $cfg.layout
        uproject      = $cfg.uproject
        main_uproject = $cfg.main_uproject
        tools_dir     = $cfg.tools_dir
        source_fbx    = $cfg.source_fbx
        exchange_dir  = $cfg.exchange_dir
        report_path   = $cfg.report_path
    } | Format-List
    return
}

if ($RealBlender) {
    Write-Host '[PoC] real-model standardisation (Blender only)'
    $rbStart = Get-Date
    $rb = Join-Path $cfg.tools_dir 'xcc_real_standardize.py'
    $rbLog = Join-Path $logs 'real_standardize.log'
    $bp = Start-Process -FilePath $cfg.blender -ArgumentList @(
        '-b', '--python', $rb, '--', '--config', $configPath
    ) -RedirectStandardOutput $rbLog -RedirectStandardError "$rbLog.err" `
        -PassThru -NoNewWindow
    if (-not $bp.WaitForExit(300000)) { throw 'real standardisation timed out' }
    if ($bp.ExitCode -ne 0) {
        throw "real standardisation exit=$($bp.ExitCode), see $rbLog"
    }
    # 不删除文件；用「本次新写 + 内容自洽」排除上一次残留报告。
    $rr = Join-Path $cfg.real_out_dir 'real_parts_report.json'
    if (-not (Test-Path -LiteralPath $rr)) { throw "real standardisation 未产出报告: $rr" }
    if ((Get-Item -LiteralPath $rr).LastWriteTime -lt $rbStart) {
        throw "real standardisation 报告是旧文件（本次未写）: $rr"
    }
    $rrep = Get-Content -LiteralPath $rr -Raw | ConvertFrom-Json
    Get-Content -LiteralPath $rr -Raw
    $rbErrors = @(Get-ReportItems $rrep 'errors')
    $rbParts = @(Get-ReportItems $rrep 'parts')
    if ($rbErrors.Count -gt 0 -or $rbParts.Count -eq 0) {
        throw "real standardisation 报告 FAIL: errors=$($rbErrors.Count) parts=$($rbParts.Count), see $rr"
    }
    Write-Host "[PoC] real standardisation PASS: $($rbParts.Count) parts"
    return
}

if ($Validate -or $Cleanup) {
    $modeStart = Get-Date
    Write-Host '[PoC] closing GUI editor'
    Close-GuiEditor
    $name = if ($Validate) { 'xcc_validate.py' } else { 'xcc_cleanup.py' }
    $script = Join-Path $cfg.tools_dir $name
    # Assign instead of Remove-Item: deleting a missing Env: variable throws
    # under $ErrorActionPreference='Stop'. The Python side treats '' as false.
    $env:XCC_CLEANUP_CONFIRM = if ($Cleanup -and $CleanupConfirm) { '1' } else { '' }
    $uArgs = "`"$($cfg.uproject)`" -run=pythonscript -script=`"$($script.Replace('\','/'))`" -unattended -nop4 -NoSplash"
    $mLog = Join-Path $logs "$($name).log"
    $mp = Start-Process -FilePath $cfg.ue_cmd -ArgumentList $uArgs `
        -RedirectStandardOutput $mLog -RedirectStandardError "$mLog.err" `
        -PassThru -NoNewWindow
    if (-not $mp.WaitForExit(300000)) { throw "$name timed out" }
    if ($mp.ExitCode -ne 0) {
        Write-Warning "[PoC] $name commandlet exit=$($mp.ExitCode)（以本次报告判定为准）"
    }
    $outName = if ($Validate) { 'validation_report.json' } else { 'cleanup_report.json' }
    $outPath = Join-Path $logs $outName
    if (-not (Test-Path -LiteralPath $outPath)) { throw "$name 未产出本次报告: $outPath" }
    if ((Get-Item -LiteralPath $outPath).LastWriteTime -lt $modeStart) {
        throw "$name 复用上一次残留报告（本次未写）: $outPath"
    }
    $outRep = Get-Content -LiteralPath $outPath -Raw | ConvertFrom-Json
    Get-Content -LiteralPath $outPath -Raw
    if ($Validate) {
        # xcc_validate.py 的异常兜底只写 checks + errors（没有 failed 字段），
        # 只判 failed=0 会把「脚本半途崩溃」当成 13/13 通过。
        $vChecks = @(Get-ReportItems $outRep 'checks')
        $vErrors = @(Get-ReportItems $outRep 'errors')
        if (-not ($outRep.PSObject.Properties.Name -contains 'failed') -or
            $vChecks.Count -eq 0 -or [int]$outRep.failed -ne 0 -or
            $vErrors.Count -gt 0) {
            throw "$name 报告 FAIL: checks=$($vChecks.Count) failed=$($outRep.failed) errors=$($vErrors.Count), see $outPath"
        }
        Write-Host "[PoC] validate PASS: $($outRep.passed) passed / $($outRep.failed) failed"
    } else {
        $cErrors = @(Get-ReportItems $outRep 'errors')
        if ($cErrors.Count -gt 0) {
            throw "$name 报告含 $($cErrors.Count) 条 errors, see $outPath"
        }
        # 旧版只判 errors：默认 CONFIRM=False 的 dry-run 一个资产没删，
        # 仍以 exit 0 打印「cleanup report 无 errors」，把回滚计划冒充验证通过。
        $cNames = @($outRep.PSObject.Properties.Name)
        $cVerdict = if ($cNames -contains 'verdict') { [string]$outRep.verdict } else { 'UNKNOWN' }
        $cExecuted = ($cNames -contains 'executed') -and [bool]$outRep.executed
        $cRemoved = @(Get-ReportItems $outRep 'removed')
        $cBadRemoved = @($cRemoved | Where-Object { -not $_.ok })
        if (-not $cExecuted -or $cVerdict -ne 'PASS' -or
            $cRemoved.Count -eq 0 -or $cBadRemoved.Count -gt 0) {
            throw "$name 报告 verdict=$cVerdict executed=$cExecuted removed=$($cRemoved.Count) bad=$($cBadRemoved.Count)：DRY-RUN 只生成回滚计划 / 删除项无法确认，不算验证通过；需要 -CleanupConfirm 才实际删除, see $outPath"
        }
        Write-Host "[PoC] cleanup PASS: $($cRemoved.Count) 项已确认删除"
    }
    return
}

Write-Host '[PoC] closing GUI editor'
Close-GuiEditor

if (-not $SkipStep1) {
    Write-Host '[PoC] step 1: export XCC reference FBX + DataTable schema via GUI Python'
    $s1Start = Get-Date
    $logStart = Get-LogOffset $editorLog
    $s1 = Join-Path $cfg.tools_dir 'xcc_step1_reference.py'
    $argLine = "`"$($cfg.uproject)`" -ExecutePythonScript=`"$($s1.Replace('\','/'))`" -NoSplash"
    $p = Start-Process -FilePath $cfg.ue_editor -ArgumentList $argLine -PassThru
    if (-not (Wait-LogMarker 'XCC_STEP1_DONE' $logStart $p)) {
        throw 'step 1 did not finish（本次启动后的日志里没有 XCC_STEP1_DONE）'
    }
    # DONE 只能证明脚本跑到末尾; 再核本次新写的探针报告与导出条目。
    $s1Rep = Join-Path $cfg.exchange_dir 'contract_probe.json'
    if (-not (Test-Path -LiteralPath $s1Rep)) { throw "step 1 未产出本次报告: $s1Rep" }
    if ((Get-Item -LiteralPath $s1Rep).LastWriteTime -lt $s1Start) {
        throw "step 1 复用上一次残留报告（本次未写）: $s1Rep"
    }
    $s1Json = Get-Content -LiteralPath $s1Rep -Raw | ConvertFrom-Json
    $s1Errors = @(Get-ReportItems $s1Json 'errors')
    $s1Exports = @(Get-ReportItems $s1Json 'exports')
    # export_asset() 逐项写了 run_export_task / exists / bytes；只看 exports 条数
    # 会把「导出任务失败、文件不存在、0 字节 FBX」当成成功。
    $badExports = @($s1Exports | Where-Object {
        -not $_.run_export_task -or -not $_.exists -or [int]$_.bytes -le 0
    })
    if ($s1Errors.Count -gt 0 -or $s1Exports.Count -eq 0 -or $badExports.Count -gt 0) {
        throw "step 1 报告 FAIL: errors=$($s1Errors.Count) exports=$($s1Exports.Count) bad_exports=$($badExports.Count), see $s1Rep"
    }
    Write-Host "[PoC] step 1 done: $($s1Exports.Count) exports"
    Close-GuiEditor
} else {
    Write-Host '[PoC] step 1 skipped (using existing Reference FBXes)'
}

Write-Host '[PoC] step 2: Blender slot FBX generation'
$s2 = Join-Path $cfg.tools_dir 'xcc_step2_blender.py'
$bArgs = @('-b', '--python', $s2, '--', '--config', $configPath)
if ($SkipFritia) { $bArgs += '--skip-fritia' }
$bLog = Join-Path $logs 'step2_blender.log'
$bp = Start-Process -FilePath $cfg.blender -ArgumentList $bArgs `
    -RedirectStandardOutput $bLog -RedirectStandardError "$bLog.err" -PassThru -NoNewWindow
if (-not $bp.WaitForExit(300000)) { throw 'Blender step 2 timed out' }
# DONE marker 已改为「校验通过后才打印」，但仍必须消费退出码：
# 引擎/Blender 异常退出时 marker 可能来自上一次残留日志。
if ($bp.ExitCode -ne 0) {
    throw "Blender step 2 exit=$($bp.ExitCode), see $bLog"
}
if (-not (Select-String -Path $bLog -Pattern 'XCC_STEP2_DONE' -Quiet)) {
    throw "Blender step 2 failed, see $bLog"
}
Write-Host '[PoC] step 2 done'

Write-Host '[PoC] step 3: UE FBX import + wardrobe DataTable registration'
$s3 = Join-Path $cfg.tools_dir 'xcc_step3_import.py'
$uArgs = "`"$($cfg.uproject)`" -run=pythonscript -script=`"$($s3.Replace('\','/'))`" -unattended -nop4 -NoSplash"
$uLog = Join-Path $logs 'step3_ue.log'
Remove-Item $cfg.report_path -Force -ErrorAction SilentlyContinue
if (Test-Path -LiteralPath $cfg.report_path) {
    throw "无法清除上一次的 step3 报告（被占用或 ACL 拒绝）: $($cfg.report_path)"
}
$up = Start-Process -FilePath $cfg.ue_cmd -ArgumentList $uArgs `
    -RedirectStandardOutput $uLog -RedirectStandardError "$uLog.err" -PassThru -NoNewWindow
if (-not $up.WaitForExit(300000)) { throw 'UE step 3 timed out' }
# UE Python print() goes to the engine log, not the redirected stdout: use the JSON report.
if (-not (Test-Path $cfg.report_path)) { throw "UE step 3 produced no report, see $uLog" }
$rep = Get-Content $cfg.report_path -Raw | ConvertFrom-Json
# step3 把结论写进 report.verdict；UE-Cmd 的退出码在 commandlet 下不可靠，
# 不能只靠 DONE marker。errors 是 on_start / dynamic table 的 commandlet 容错项，
# 只作告警，不再当致命（与 xcc_step3_import.py 的判定口径一致）。
if ($rep.verdict -ne 'PASS') {
    throw "UE step 3 verdict=$($rep.verdict) fatal=$($rep.fatal), see $($cfg.report_path)"
}
# 不只信 verdict：旧报告 / 外部手写 PASS 也必须被自洽性校验拦住
$imports = @(Get-ReportItems $rep 'imports')
$rows = @(Get-ReportItems $rep 'rows')
if ($imports.Count -eq 0 -or -not $rep.fill_ok) {
    throw "UE step 3 报告自洽性校验失败 (imports / fill_ok), see $($cfg.report_path)"
}
if ($up.ExitCode -ne 0) {
    Write-Warning "[PoC] UE commandlet exit=$($up.ExitCode) 但 report.verdict=PASS（已知启动 CVar 行为）"
}
# imported_paths 来自 task.imported_object_paths；UE 的 Reimport(replace_existing)
# 在部分版本不填该字段，本编排按「无法确认本次导入」保守判 FAIL（不会假 PASS）。
# 若遇到该情形，需先补二次证据（目标 .uasset 本次新写）再放宽，不能在编排层直接放行。
$badImports = @($imports | Where-Object {
    -not $_.skeleton_ok -or -not $_.imported_paths
})
if ($badImports.Count -gt 0) {
    throw "UE step 3 有 $($badImports.Count) 行 skeleton_ok=false 或本次未导入资产, see $($cfg.report_path)"
}
# save_loaded_asset 返回 None = 无法确认 DataTable 落盘；按「无法确认一律 FAIL」拒绝，
# 不再只写一条 Warning 就宣称整条链路成功。
$saveUnknown = @(Get-ReportItems $rep 'save_unknown')
if ($saveUnknown.Count -gt 0) {
    throw "UE step 3 save_loaded_asset 未返回可确认结果: $($saveUnknown -join ','), see $($cfg.report_path)；需在 step3 补二次证据后再放宽"
}
$repErrors = @(Get-ReportItems $rep 'errors')
if ($repErrors.Count -gt 0) {
    Write-Warning "[PoC] step 3 有 $($repErrors.Count) 条非致命告警, see $($cfg.report_path)"
}
Write-Host "[PoC] step 3 done: $($rows.Count) rows, $($imports.Count) imports"

if (-not $NoRestart) {
    # step 3 already rebuilt the composite tables; this opens the editor for UI verification.
    Write-Host '[PoC] opening GUI editor for UI verification'
    $null = Start-Process -FilePath $cfg.ue_editor -ArgumentList "`"$($cfg.uproject)`"" -PassThru
}

Write-Host ''
Write-Host '[PoC] artifacts:'
Get-ChildItem $cfg.exchange_dir -File | Select-Object Name, Length | Format-Table -AutoSize
Write-Host "[PoC] report: $($cfg.report_path)"
