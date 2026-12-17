#Requires -Version 5.1
# CharacterAssetAudit / MVAssetAudit / AnimationSampleAudit 一键静态验收启动器（宿主侧，不启动 UE commandlet）。
# 注意：本文件含中文字符串，请以 UTF-8（带 BOM 更兼容 Windows PowerShell 5.1）保存。
[CmdletBinding()]
param(
    [ValidateSet('Selftest', 'Verify', 'Report', 'All')]
    [string]$Mode = 'All',
    [switch]$SkipSelftest,
    [string]$ContentRoot
)

$ErrorActionPreference = 'Stop'

$here    = $PSScriptRoot                       # ...\Scripts\MV\qa\asset_audit
$mvSetup = Split-Path -Parent (Split-Path -Parent $here)           # ...\Scripts\MV
$tools   = Split-Path -Parent $mvSetup        # ...\Tools
$root    = Split-Path -Parent $tools          # 工程根 ...\VirtualStudio

# 报告名不带时间前缀，保证按 mv_log 规则能找到本次报告。
$env:MV_LOG_UNIQUE = '0'
$runStart = [int][double]::Parse((Get-Date -UFormat %s))
$env:MV_AUDIT_RUN_START = [string]$runStart
if ($ContentRoot) {
    $env:MV_REPAIR_CONTENT_ROOT = $ContentRoot
    $env:MV_CONTENT_ROOT = $ContentRoot
}

# 报告路径按 mv_log.report_path 等价规则拼装（不捕获原生命令 stdout，避免污染成功流）：
#   <MV_LOG_ROOT 或缺省 log>/<yyyyMMdd>/<name>.txt  +  同名 .json
$logRoot = if ($env:MV_LOG_ROOT) { $env:MV_LOG_ROOT } else { Join-Path $root 'Saved\MV\Log' }
$logDate = if ($env:MV_LOG_DATE) { $env:MV_LOG_DATE } else { (Get-Date).ToString('yyyyMMdd') }
$logDir  = Join-Path $logRoot $logDate
$charTxt = [IO.Path]::GetFullPath((Join-Path $logDir 'CharacterAssetAudit_result.txt'))
$mvTxt   = [IO.Path]::GetFullPath((Join-Path $logDir 'MVAssetAudit_result.txt'))
$charJson = [IO.Path]::ChangeExtension($charTxt, '.json')
$mvJson   = [IO.Path]::ChangeExtension($mvTxt, '.json')
$animTxt  = [IO.Path]::GetFullPath((Join-Path $logDir 'AnimationSampleAudit_result.txt'))
$animJson = [IO.Path]::ChangeExtension($animTxt, '.json')

$uassetProbe = Join-Path $here 'uasset_probe.py'
$verifyChar  = Join-Path $here 'verify_character_assets.py'
$verifyMv    = Join-Path $here 'verify_mv_assets.py'
$verifyAnim  = Join-Path $here 'verify_animation_sample.py'
$mvReport    = Join-Path $mvSetup 'mv_report.py'

$script:Failure = $null

function Invoke-Step {
    param(
        [Parameter(Mandatory = $true)][string]$Name,
        [Parameter(Mandatory = $true)][string]$ScriptPath,
        [string[]]$StepArgs = @()
    )
    Write-Host ("[STEP] {0}" -f $Name)
    # 原生命令 stdout/stderr 一律 2>&1 | Out-Host 挡掉，绝不进函数成功流。
    # 局部临时放宽 ErrorActionPreference，避免 PS5.1 把 native stderr 当终止错误。
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & python $ScriptPath @StepArgs 2>&1 | Out-Host
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prev
    }
    if ($null -eq $code) { $code = 1 }
    if ($code -ne 0) {
        $script:Failure = [pscustomobject]@{ Name = $Name; Code = $code }
        throw ("STEP_FAILED: {0} (exit={1})" -f $Name, $code)
    }
}

function Get-ExpectedOut {
    param([Parameter(Mandatory = $true)][string]$JsonPath)
    # mv_report.verify_report 仅在 payload.out 存在时比对 expected_out；
    # 资产审计 envelope 通常无该字段，此时传报告自身路径即可（不参与比对，不硬塞）。
    try {
        $raw  = Get-Content -LiteralPath $JsonPath -Raw -Encoding UTF8 | ConvertFrom-Json
        $prop = $raw.payload.PSObject.Properties['out']
        if ($null -ne $prop -and $prop.Value) { return [string]$prop.Value }
    } catch { }
    return $JsonPath
}

function Write-BoundaryNotice {
    Write-Host 'UE 引擎侧逐段回读 / 材质贴图引用确证 / 批量 3 首 UDE MV 生成仍未实跑，需人工按 MANUAL_RERUN.md 重跑'
    Write-Host '禁删约定：脚本未删除任何文件，残留清理须人工执行'
}

Write-Host ("[INFO] 宿主静态验收，不启动 UE commandlet；Mode={0} RunStart={1}" -f $Mode, $runStart)
Write-Host ("[INFO] 报告目录：{0}" -f $logDir)
if ($SkipSelftest) {
    Write-Host '[WARN] -SkipSelftest 已指定：跳过 3 项 --selftest，静态验收覆盖度下降'
}

$doSelftest = ($Mode -eq 'All' -or $Mode -eq 'Selftest' -or $Mode -eq 'Verify') -and (-not $SkipSelftest)
$doVerify   = ($Mode -eq 'Verify')
$doReport   = ($Mode -eq 'All' -or $Mode -eq 'Report')

$extraArgs = @()
if ($ContentRoot) { $extraArgs = @('--content-root', $ContentRoot) }

try {
    if ($doSelftest) {
        Invoke-Step -Name '① uasset_probe.py --selftest' -ScriptPath $uassetProbe -StepArgs @('--selftest')
        Invoke-Step -Name '② verify_character_assets.py --selftest' -ScriptPath $verifyChar -StepArgs @('--selftest')
        Invoke-Step -Name '③ verify_mv_assets.py --selftest' -ScriptPath $verifyMv -StepArgs @('--selftest')
        Invoke-Step -Name '③b verify_animation_sample.py --selftest' -ScriptPath $verifyAnim -StepArgs @('--selftest')
    }
    if ($doVerify) {
        Invoke-Step -Name 'verify_character_assets.py --verify' -ScriptPath $verifyChar -StepArgs (@('--verify') + $extraArgs)
        Invoke-Step -Name 'verify_mv_assets.py --verify' -ScriptPath $verifyMv -StepArgs (@('--verify') + $extraArgs)
        Invoke-Step -Name 'verify_animation_sample.py --verify' -ScriptPath $verifyAnim -StepArgs (@('--verify') + $extraArgs)
    }
    if ($doReport) {
        Invoke-Step -Name '④ verify_character_assets.py --report' -ScriptPath $verifyChar -StepArgs (@('--report') + $extraArgs)
        Invoke-Step -Name '⑤ verify_mv_assets.py --report' -ScriptPath $verifyMv -StepArgs (@('--report') + $extraArgs)
        Invoke-Step -Name '⑤b verify_animation_sample.py --report' -ScriptPath $verifyAnim -StepArgs (@('--report') + $extraArgs)

        # ⑥ mv_report.py CLI 确实支持以下全部参数（见 mv_report.py main() 524-573 行）
        $eo1 = Get-ExpectedOut $charJson
        $eo2 = Get-ExpectedOut $mvJson
        $eo3 = Get-ExpectedOut $animJson
        Invoke-Step -Name '⑥ mv_report --verify CharacterAssetAudit_result.json' -ScriptPath $mvReport -StepArgs @(
            '--verify', $charJson, '--require-checks', '--require-sources',
            '--expected-out', $eo1, '--run-start', [string]$runStart)
        Invoke-Step -Name '⑥ mv_report --verify MVAssetAudit_result.json' -ScriptPath $mvReport -StepArgs @(
            '--verify', $mvJson, '--require-checks', '--require-sources',
            '--expected-out', $eo2, '--run-start', [string]$runStart)
        Invoke-Step -Name '⑥b mv_report --verify AnimationSampleAudit_result.json' -ScriptPath $mvReport -StepArgs @(
            '--verify', $animJson, '--require-checks', '--require-sources',
            '--expected-out', $eo3, '--run-start', [string]$runStart)
    }
} catch {
    if ($null -eq $script:Failure) {
        $script:Failure = [pscustomobject]@{ Name = $_.Exception.Message; Code = 1 }
    }
    Write-Host 'VERDICT=FAIL'
    Write-Host ("FAILED_STEP={0}" -f $script:Failure.Name)
    Write-Host ("EXIT_CODE={0}" -f $script:Failure.Code)
    Write-Host ("CHAR_TXT={0}" -f $charTxt)
    Write-Host ("CHAR_JSON={0}" -f $charJson)
    Write-Host ("MV_TXT={0}" -f $mvTxt)
    Write-Host ("MV_JSON={0}" -f $mvJson)
    Write-Host ("ANIM_TXT={0}" -f $animTxt)
    Write-Host ("ANIM_JSON={0}" -f $animJson)
    Write-BoundaryNotice
    exit 1
}

# ⑦ 结论 + 两份报告实际绝对路径
Write-Host 'VERDICT=PASS'
Write-Host ("CHAR_TXT={0}" -f $charTxt)
Write-Host ("CHAR_JSON={0}" -f $charJson)
Write-Host ("MV_TXT={0}" -f $mvTxt)
Write-Host ("MV_JSON={0}" -f $mvJson)
Write-Host ("ANIM_TXT={0}" -f $animTxt)
Write-Host ("ANIM_JSON={0}" -f $animJson)
Write-BoundaryNotice
exit 0