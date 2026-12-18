#Requires -Version 5.1
<#
.SYNOPSIS
  音乐 MV 总门禁：校验 handoff、mv-report/v1、短预览像素报告，并指向唯一制作入口。

.DESCRIPTION
  全部模式只读，不修改资产：
    - Handoff : python Scripts/MV/workflow/s01_preprod/handoff_verify.py <manifest>
    - Report  : 校验 Saved/MV/Log/<今日>/MVPipe_assemble.json（mv-report/v1）
    - Preview : python Scripts/MV/workflow/s11_render/verify_render_frames.py <preview_dir> --report preview_qa.json
    - Entry   : 显示唯一制作入口 Scripts/MV/ue/pipeline.py 的调用方式（不隐式重跑装配）
    - All     : Handoff + Report + Preview + Entry（优化前语义；不允许 PENDING，产物缺失按 FAIL）
    - Offline : 任意环境（无 UE 产物 / CI / 日常）：Tests（规范测试命令）/ Registry / DocAudit /
                Iteration / Handoff / Entry；Assembly/Preview 报 PENDING；TOTAL 只由离线项决定。
  FAIL / UNKNOWN / 报告不完整一律按失败；旧 mv_pipeline.py 自动派发不再参与门禁。
  Offline 模式契约：.specify/specs/002-optimize-mv-pipeline/contracts/gate-offline.md
  Iteration 契约：.specify/specs/005-iteration-audit/contracts/iteration-audit.md

.PARAMETER Mode
  检查模式：Handoff / Report / Preview / Entry / All / Offline。默认 All。

.PARAMETER Song
  歌曲 id，默认 rainbow。用于解析 asset/config/<song>/handoff_manifest.json 与
  Content/MV/Output/<song>/preview；MV_HANDOFF 环境变量设置时优先于默认路径。空值 → 显式 FAIL。

.PARAMETER ReportDate
  报告日期目录（yyyyMMdd），默认取环境变量 MV_REPORT_DATE；未设置时用当天。
  用于跨日复验已存在的 UE 产物，不会伪造装配/预览结果。

.EXAMPLE
  .\verify_mv_full.ps1 -Mode All
  .\verify_mv_full.ps1 -Mode Offline
  .\verify_mv_full.ps1 -Mode All -Song rainbow
#>
param(
    [ValidateSet('Handoff','Report','Preview','Entry','All','Offline')]
    [string]$Mode = 'All',
    [string]$Song = 'rainbow',
    [string]$ReportDate = $env:MV_REPORT_DATE
)

$ErrorActionPreference = 'Stop'
if ([string]::IsNullOrWhiteSpace($Song)) {
    Write-Host '[VERIFY] FAIL: -Song 不能为空（歌曲集合解析为空）'
    exit 1
}
$ROOT = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$PY = 'python'
$HANDOFF = if ($env:MV_HANDOFF) { $env:MV_HANDOFF } else {
    Join-Path $ROOT "Scripts\MV\asset\config\$Song\handoff_manifest.json"
}
if ([string]::IsNullOrWhiteSpace($ReportDate)) {
    $ReportDate = Get-Date -Format 'yyyyMMdd'
}
$LOG_DIR = Join-Path $ROOT "Saved\MV\Log\$ReportDate"
$ASSEMBLY_REPORT = Join-Path $LOG_DIR 'MVPipe_assemble.json'
$PREVIEW_REPORT = Join-Path $LOG_DIR 'preview_qa.json'
$PREVIEW_DIR = Join-Path $ROOT "Content\MV\Output\$Song\preview"
$ENTRY_SCRIPT = Join-Path $ROOT 'Scripts\MV\ue\pipeline.py'
$QA_SCRIPT = Join-Path $ROOT 'Scripts\MV\workflow\s11_render\verify_render_frames.py'
$VERIFY_SCRIPT = Join-Path $ROOT 'Scripts\MV\workflow\s01_preprod\handoff_verify.py'
$ITERATION_SCRIPT = Join-Path $ROOT 'Scripts\MV\pipelines\qa\verify_iteration.py'
$OFFLINE = ($Mode -eq 'Offline')

$fail = $false
$pending = @()

function Write-Fail([string]$message) {
    Write-Host "[VERIFY] FAIL: $message"
    $script:fail = $true
}

function Write-Pending([string]$item, [string]$reason) {
    Write-Host "[VERIFY] $item PENDING ($reason)"
    $script:pending += "$item($reason)"
}

function Verify-Report([string]$path, [string]$label) {
    if (-not (Test-Path -LiteralPath $path)) {
        Write-Fail "$label 报告不存在: $path"
        return
    }
    try {
        $data = Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json
    } catch {
        Write-Fail "$label 报告不是完整 JSON: $($_.Exception.Message)"
        return
    }
    if ($data.schema -ne 'mv-report/v1' -or $data.schema_version -ne 1) {
        Write-Fail "$label 报告 schema 不是 mv-report/v1"
        return
    }
    $verdict = [string]$data.verdict
    if ($verdict -eq 'UNKNOWN' -or $verdict -eq 'FAIL' -or $verdict -ne 'PASS') {
        Write-Fail "$label verdict=$verdict（FAIL/UNKNOWN 均不通过）"
        return
    }
    if (-not $data.run_complete -or -not $data.full_coverage) {
        Write-Fail "$label 报告不完整（run_complete/full_coverage 必须为 true）"
        return
    }
    Write-Host "[VERIFY] $label PASS ($path)"
}

function Verify-PreviewReport([string]$path) {
    # Preview 报告由 workflow/s11_render/verify_render_frames.py 生成，契约是 verdict/frames/problems，
    # 不是 mv-report/v1（那是 Assembly 报告的契约）。
    if (-not (Test-Path -LiteralPath $path)) {
        Write-Fail "Preview 报告不存在: $path"
        return
    }
    try {
        $data = Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json
    } catch {
        Write-Fail "Preview 报告不是完整 JSON: $($_.Exception.Message)"
        return
    }
    $verdict = [string]$data.verdict
    if ($verdict -ne 'PASS') {
        Write-Fail "Preview verdict=$verdict（仅 PASS 通过）"
        return
    }
    $frames = @($data.frames).Count
    if ($frames -lt 3) {
        Write-Fail "Preview 帧数不足: $frames"
        return
    }
    $problems = @($data.problems | Where-Object { $_ }).Count
    if ($problems -gt 0) {
        Write-Fail "Preview 像素验收问题数=$problems"
        return
    }
    Write-Host "[VERIFY] Preview PASS ($path, frames=$frames)"
}

function Invoke-Tests {
    Push-Location $ROOT
    try {
        $out = & $PY -m unittest discover -s 'Scripts/MV/pipelines/tests' -t 'Scripts/MV' 2>&1 | Out-String
    } finally {
        Pop-Location
    }
    ($out -split "`r?`n" | Select-Object -Last 3) | ForEach-Object { Write-Host "  $_" }
    $m = [regex]::Match($out, 'Ran (\d+) tests in ([\d.]+)s')
    # unittest 通过一个设计内 skip 时末行是 "OK (skipped=1)"，正则需兼容该形式。
    if ($LASTEXITCODE -ne 0 -or -not [regex]::IsMatch($out, '(?m)^\s*OK(?:\s*\(skipped=\d+\))?\s*$')) {
        Write-Fail "Tests 规范命令失败 (exit=$LASTEXITCODE)"
        return
    }
    Write-Host "[VERIFY] Tests PASS (Ran $($m.Groups[1].Value) tests, OK, $($m.Groups[2].Value)s)"
}

function Invoke-Registry {
    Push-Location $ROOT
    try {
        $out = & $PY (Join-Path $ROOT 'Scripts\MV\ue\stages\registry.py') --check --strict 2>&1 | Out-String
    } finally {
        Pop-Location
    }
    $line = ($out -split "`r?`n" | Where-Object { $_ -match 'STAGES=' } | Select-Object -First 1)
    if ($LASTEXITCODE -ne 0) {
        Write-Fail "Registry --check --strict 失败 (exit=$LASTEXITCODE): $line"
        return
    }
    Write-Host "[VERIFY] Registry PASS ($line)"
}

function Invoke-DocAudit {
    Push-Location $ROOT
    try {
        $out = & $PY (Join-Path $ROOT 'Scripts\MV\pipelines\qa\verify_docs.py') 2>&1 | Out-String
    } finally {
        Pop-Location
    }
    $line = ($out -split "`r?`n" | Where-Object { $_ -match '^\[DOC_AUDIT\] (PASS|FAIL)' } | Select-Object -First 1)
    if ($LASTEXITCODE -ne 0) {
        Write-Fail "DocAudit 文档审计失败 (exit=$LASTEXITCODE): $line"
        return
    }
    Write-Host "[VERIFY] DocAudit PASS ($line)"
}

function Invoke-Iteration {
    Push-Location $ROOT
    try {
        $out = & $PY $ITERATION_SCRIPT 2>&1 | Out-String
    } finally {
        Pop-Location
    }
    $line = ($out -split "`r?`n" | Where-Object { $_ -match '^\[ITERATION_AUDIT\] (PASS|FAIL)' } | Select-Object -First 1)
    if ($LASTEXITCODE -ne 0) {
        Write-Fail "Iteration 迭代审计失败 (exit=$LASTEXITCODE): $line"
        ($out -split "`r?`n" | Where-Object { $_ -match '^\[ITERATION_AUDIT\] FAIL' }) | ForEach-Object { Write-Host "  $_" }
        return
    }
    Write-Host "[VERIFY] Iteration PASS ($line)"
}

function Invoke-HandoffVerify {
    Write-Host "[VERIFY] Handoff: $HANDOFF"
    if (-not (Test-Path -LiteralPath $HANDOFF)) {
        if ($OFFLINE) { Write-Pending 'Handoff' "清单未生成: $HANDOFF" }
        else { Write-Fail "handoff_manifest.json 不存在: $HANDOFF" }
        return
    }
    & $PY $VERIFY_SCRIPT $HANDOFF 2>&1 | Out-Host
    if ($LASTEXITCODE -ne 0) {
        Write-Fail "handoff 校验失败 (exit=$LASTEXITCODE)"
    } else {
        Write-Host "[VERIFY] Handoff PASS ($HANDOFF)"
    }
}

function Invoke-PreviewVerify {
    if (-not (Test-Path -LiteralPath $PREVIEW_DIR)) {
        Write-Fail "预览目录不存在: $PREVIEW_DIR"
        return
    }
    & $PY $QA_SCRIPT $PREVIEW_DIR --report $PREVIEW_REPORT 2>&1 | Out-Host
    if ($LASTEXITCODE -ne 0) { Write-Fail "短预览像素验收失败 (exit=$LASTEXITCODE)" }
    Verify-PreviewReport $PREVIEW_REPORT
}

function Invoke-EntryHint {
    Write-Host "[VERIFY] Entry: $ENTRY_SCRIPT --manifest $HANDOFF --song-id $Song --mode assemble"
    if (-not (Test-Path -LiteralPath $ENTRY_SCRIPT)) {
        Write-Fail "唯一制作入口不存在: $ENTRY_SCRIPT"
    }
}

if ($OFFLINE) {
    Invoke-Tests
    Invoke-Registry
    Invoke-DocAudit
    Invoke-Iteration
    Invoke-HandoffVerify
    Write-Pending 'Assembly' '装配报告未生成（UE 依赖项，Offline 不执行）'
    Write-Pending 'Preview' '预览未生成（UE 依赖项，Offline 不执行）'
    Invoke-EntryHint
} else {
    if ($Mode -in @('Handoff','All')) { Invoke-HandoffVerify }
    if ($Mode -in @('Report','All'))  { Verify-Report $ASSEMBLY_REPORT 'Assembly' }
    if ($Mode -in @('Preview','All')) { Invoke-PreviewVerify }
    if ($Mode -in @('Entry','All'))   { Invoke-EntryHint }
}

if ($OFFLINE) {
    if ($pending.Count -gt 0) { Write-Host "PENDING: $($pending -join ', ')" }
    if ($fail) {
        Write-Host 'VERIFY TOTAL=FAIL (offline; FAIL / UNKNOWN / incomplete 均视为失败)'
        exit 1
    }
    Write-Host "VERIFY TOTAL=PASS (offline; pending=$($pending.Count))"
    exit 0
}

if ($fail) {
    Write-Host 'VERIFY TOTAL=FAIL (FAIL / UNKNOWN / incomplete 均视为失败)'
    exit 1
}
Write-Host 'VERIFY TOTAL=PASS'
exit 0
