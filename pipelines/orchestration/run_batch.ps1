#Requires -Version 5.1
<#
.SYNOPSIS
  批量为多首歌生成 MV 12 阶段地图，并用 UE commandlet 重开验证持久化结果。

.DESCRIPTION
  每首歌依次执行 build_song_stages.py（生成 12 阶段图 + 总装）与
  verify_song_stages.py（重开验证），日志落 Scripts/MV/.tmp/。
  每首歌结束立即调用 check_batch_results.py 打印当前进度；全部完成后打印总汇总。
  UE commandlet 因 CoreRedirect 常返回非 0，故不按退出码中断，以报告文件为准。

.EXAMPLE
  .\run_batch.ps1 -ConfigOnly
  .\run_batch.ps1 -SongIds rock_fushi -VerifyOnly
  .\run_batch.ps1
#>
param(
    [string[]]$SongIds = @(),
    [switch]$ConfigOnly,
    [switch]$VerifyOnly
)

$ErrorActionPreference = 'Stop'

# 本脚本在 Scripts/MV/pipelines/；向上逐级找 .uproject，不写死工程根盘符。
$root = $PSScriptRoot
$uproject = $null
for ($i = 0; $i -lt 6; $i++) {
    $candidate = Join-Path $root 'VirtualStudio.uproject'
    if (Test-Path -LiteralPath $candidate -PathType Leaf) { $uproject = $candidate; break }
    $parent = Split-Path -Parent $root
    if ([string]::IsNullOrEmpty($parent) -or $parent -eq $root) { break }
    $root = $parent
}
if (-not $uproject) { throw "无法从 $PSScriptRoot 向上定位 VirtualStudio.uproject" }

$mvDir    = Join-Path $root 'Scripts\MV'
$pipeDir  = Join-Path $mvDir 'pipelines'
$orchDir  = Join-Path $pipeDir 'orchestration'
$batchDir = Join-Path $pipeDir 'batch'
$cfgDir   = Join-Path $mvDir 'config'
$tmpDir   = Join-Path $mvDir '.tmp'
$logDir   = Join-Path $root 'Saved\MV\Log'
$manifest = Join-Path $cfgDir '_batch_manifest.json'
$checker  = Join-Path $batchDir 'check_batch_results.py'
$buildPy  = Join-Path $orchDir 'build_song_stages.py'
$verifyPy = Join-Path $orchDir 'verify_song_stages.py'
$ueCmd    = $env:MV_UE_CMD; if (-not $ueCmd) { $ueCmd = Join-Path (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..')) 'Unreal\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe' }
$py       = 'python'

function Get-ManifestSongIds {
    param([string]$Path)
    $result = New-Object 'System.Collections.Generic.List[string]'
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return @() }
    $raw = Get-Content -LiteralPath $Path -Raw -Encoding UTF8
    if ([string]::IsNullOrWhiteSpace($raw)) { return @() }
    try { $data = $raw | ConvertFrom-Json } catch {
        Write-Warning "manifest JSON 解析失败 ($Path): $($_.Exception.Message)"
        return @()
    }
    $candidates = @()
    if ($data -is [System.Array]) {
        $candidates = @($data)
    } else {
        foreach ($prop in @('song_ids', 'songs', 'songIds', 'ids')) {
            $value = $data.$prop
            if ($null -ne $value) { $candidates = @($value); break }
        }
    }
    foreach ($item in $candidates) {
        $id = $null
        if ($item -is [string]) {
            $id = $item
        } elseif ($null -ne $item) {
            foreach ($key in @('song_id', 'song', 'id')) {
                $value = $item.$key
                if ($value -is [string] -and -not [string]::IsNullOrWhiteSpace($value)) {
                    $id = $value
                    break
                }
            }
        }
        if (-not [string]::IsNullOrWhiteSpace($id) -and -not $result.Contains($id)) {
            $result.Add($id)
        }
    }
    return @($result)
}

function Invoke-SongCommandlet {
    param(
        [string]$Song,
        [string]$ScriptPath,
        [string]$LogPath,
        [string]$Label
    )
    $env:MV_SONG_ID = $Song
    Write-Host ("[Batch] {0} {1}: UnrealEditor-Cmd -script={2}" -f $Song, $Label, $ScriptPath)
    $output = @()
    $previous = $ErrorActionPreference
    try {
        # PS 5.1 会把原生命令 stderr 包成 NativeCommandError；临时降级避免误中断。
        $ErrorActionPreference = 'Continue'
        $output = @(& $ueCmd $uproject '-run=pythonscript' "-script=$ScriptPath" `
            -nullrhi -unattended -nopause 2>&1)
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previous
    }
    try {
        $output | Out-File -FilePath $LogPath -Encoding utf8 -Force
    } catch {
        Write-Warning "日志写入失败 ($LogPath): $($_.Exception.Message)"
    }
    $output | Select-Object -Last 10 | Out-Host
    Write-Host ("[Batch] {0} {1} exit={2}（CoreRedirect 等非 0 不代表失败；以报告文件为准）" -f `
        $Song, $Label, $code)
    return $code
}

# 1) 歌曲列表
if ($SongIds.Count -eq 0) {
    $SongIds = @(Get-ManifestSongIds -Path $manifest)
    if ($SongIds.Count -eq 0) {
        Write-Warning "未从 $manifest 读到 song_id；回退扫描 $cfgDir 下含 suno_style.json 的子目录"
        if (Test-Path -LiteralPath $cfgDir -PathType Container) {
            $SongIds = @(Get-ChildItem -LiteralPath $cfgDir -Directory |
                Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'suno_style.json') -PathType Leaf } |
                ForEach-Object { $_.Name })
        }
    }
}
if ($SongIds.Count -eq 0) {
    throw "没有可处理的歌曲：请用 -SongIds 指定，或补齐 $manifest"
}
Write-Host ("[Batch] 歌曲列表 ({0}): {1}" -f $SongIds.Count, ($SongIds -join ', '))

# 2) -ConfigOnly 只检查配置与已有报告，不启动 UE
if ($ConfigOnly) {
    $requiredCfg = @('suno_style.json', 'layout.json', 'character_pack.json', 'anim_seq.json')
    foreach ($song in $SongIds) {
        $dir = Join-Path $cfgDir $song
        $missing = @()
        foreach ($name in $requiredCfg) {
            if (-not (Test-Path -LiteralPath (Join-Path $dir $name) -PathType Leaf)) { $missing += $name }
        }
        $stageReport = Join-Path $logDir "${song}_stage_verify.json"
        $reopenReport = Join-Path $logDir "${song}_reopen_verify.json"
        Write-Host ("[Config] {0}: 配置目录={1} 关键文件={2}/{3} stage报告={4} reopen报告={5}" -f `
            $song,
            (Test-Path -LiteralPath $dir -PathType Container),
            ($requiredCfg.Count - $missing.Count), $requiredCfg.Count,
            (Test-Path -LiteralPath $stageReport -PathType Leaf),
            (Test-Path -LiteralPath $reopenReport -PathType Leaf))
        if ($missing.Count -gt 0) { Write-Warning "[Config] $song 缺少配置: $($missing -join ', ')" }
    }
    & $py $checker --log-dir $logDir --expect-songs ($SongIds -join ',') | Out-Host
    Write-Host '[Batch] -ConfigOnly 完成（未启动 UE）'
    return
}

# 3) UE 运行前置检查
foreach ($need in @($ueCmd, $uproject, $buildPy, $verifyPy, $checker)) {
    if (-not (Test-Path -LiteralPath $need -PathType Leaf)) { throw "前置文件不存在: $need" }
}
if (-not (Test-Path -LiteralPath $tmpDir -PathType Container)) {
    New-Item -ItemType Directory -Path $tmpDir -Force | Out-Null
}
if (-not (Test-Path -LiteralPath $logDir -PathType Container)) {
    Write-Warning "报告目录尚不存在: $logDir"
}
$verifyText = Get-Content -LiteralPath $verifyPy -Raw -Encoding UTF8
if ($verifyText -match 'SONG\s*=\s*"rock_fushi"') {
    Write-Warning 'verify_song_stages.py 硬编码 SONG="rock_fushi"：非 rock_fushi 歌曲的重开报告会落到 rock_fushi 名下，批次校验将判 FAIL。需改为读取 MV_SONG_ID。'
}

# 4) 逐首歌执行 + 即时进度校验
$oldSongId = $env:MV_SONG_ID
$done = @()
try {
    foreach ($song in $SongIds) {
        Write-Host ("===== [{0}/{1}] {2} =====" -f ($done.Count + 1), $SongIds.Count, $song)
        if (-not $VerifyOnly) {
            $buildLog = Join-Path $tmpDir "batch_${song}_build.log"
            $null = Invoke-SongCommandlet -Song $song -ScriptPath $buildPy `
                -LogPath $buildLog -Label 'build'
            $stageReport = Join-Path $logDir "${song}_stage_verify.json"
            if (Test-Path -LiteralPath $stageReport -PathType Leaf) {
                Write-Host "[Batch] $song stage 报告已生成: $stageReport"
            } else {
                Write-Warning "[Batch] $song stage 报告未生成: $stageReport"
            }
        }
        $verifyLog = Join-Path $tmpDir "batch_${song}_verify.log"
        $null = Invoke-SongCommandlet -Song $song -ScriptPath $verifyPy `
            -LogPath $verifyLog -Label 'verify'
        $reopenReport = Join-Path $logDir "${song}_reopen_verify.json"
        if (Test-Path -LiteralPath $reopenReport -PathType Leaf) {
            Write-Host "[Batch] $song reopen 报告已生成: $reopenReport"
        } else {
            Write-Warning "[Batch] $song reopen 报告未生成: $reopenReport"
        }

        $done += $song
        Write-Host ("---- 当前进度校验: {0} ----" -f ($done -join ', '))
        & $py $checker --log-dir $logDir --expect-songs ($done -join ',') | Out-Host
    }

    Write-Host '===== 全量汇总 ====='
    & $py $checker --log-dir $logDir --expect-songs ($SongIds -join ',') | Out-Host
} finally {
    if ($null -eq $oldSongId) {
        Remove-Item Env:MV_SONG_ID -ErrorAction SilentlyContinue
    } else {
        $env:MV_SONG_ID = $oldSongId
    }
}
