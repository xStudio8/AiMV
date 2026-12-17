@echo off
rem ============================================================
rem MV command-line render via Movie Render Queue (full quality)
rem Usage: render_mv.bat ^<LevelSequencePath^> [720^|1080] [OutputDir] [MapName]
rem Example:
rem   render_mv.bat /Game/MV/xxx/Sequences/MV_Master
rem   render_mv.bat /Game/MV/xxx/Sequences/MV_Master 1080
rem Default: 720p, output to Saved/MV/Render, map MV_Stage
rem Output: lossless PNG sequence + muxed mp4 (H.264 crf17)
rem Optional env vars (pipeline smoke test):
rem   MV_START_FRAME / MV_END_FRAME  only render that frame range (default: full sequence)
rem   MV_AA_SAMPLES                  spatial samples (default: 8)
rem   UE_EXTRA                       extra UE cmdline flags (e.g. -sm5)
rem   MV_MAP                         MRQ map name (default: MV_Stage; keep in sync with
rem                                  Scripts/MV/mv_paths.py SCENES["stage"])
rem For Chinese docs see Content/Python/mv_render_executor.py
rem ============================================================
setlocal enabledelayedexpansion

set SEQ=%~1
if "%SEQ%"=="" (
    echo Usage: render_mv.bat ^<LevelSequencePath^> [720^|1080] [OutputDir] [MapName]
    exit /b 1
)

set RES=%~2
if "%RES%"=="" set RES=720

set OUTDIR=%~3
if "%OUTDIR%"=="" set OUTDIR=%PROJROOT%\Saved/MV/Render

set MAP=%~4
if "%MAP%"=="" set MAP=%MV_MAP%
if "%MAP%"=="" set MAP=MV_Stage

for %%I in ("%~dp0..\..\..\..\..") do set "PROJROOT=%%~fI"

rem ---- 外部工具：env 可覆盖（MV_UE_CMD / MV_FFMPEG / MV_PWSH），默认相对工程根推导 ----
set "UECMD=%MV_UE_CMD%"
if "%UECMD%"=="" set "UECMD=%PROJROOT%\..\..\Unreal\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe"
set "FFMPEG=%MV_FFMPEG%"
if "%FFMPEG%"=="" set "FFMPEG=%PROJROOT%\Plugins\ue5-mmd-toolkit\Tools\ffmpeg\ffmpeg.exe"
set "PWSH=%MV_PWSH%"
if "%PWSH%"=="" set "PWSH=F:\tool\dev\PowerShell7\pwsh.exe"
rem ---- FPS: 环境变量 MV_FPS 可覆盖 (须与管线 CONFIG_*["FPS"] 一致, 否则 mp4 变速) ----
if "%MV_FPS%"=="" set FPS=30
if not "%MV_FPS%"=="" set FPS=%MV_FPS%

rem Optional short-range / sample overrides. Unset = exactly the full-movie behaviour.
set EXTRA=
if not "%MV_START_FRAME%"=="" set EXTRA=!EXTRA! -MVStartFrame=%MV_START_FRAME%
if not "%MV_END_FRAME%"=="" set EXTRA=!EXTRA! -MVEndFrame=%MV_END_FRAME%
if not "%MV_AA_SAMPLES%"=="" set EXTRA=!EXTRA! -MVAASamples=%MV_AA_SAMPLES%

for %%I in ("%~dp0..\..\..\..\..") do set "PROJROOT=%%~fI"
echo [MV] Sequence=%SEQ% Resolution=%RES% Output=%OUTDIR% Map=%MAP% Extra=!EXTRA!
echo [MV] ProjectRoot=%PROJROOT%

rem ---- UE FBX 导出契约前置门禁 (本入口必然渲染, 没有只读分支) ----
rem 任意非空值都算显式跳过（1/true/yes 均可），但必须打印告警。
if not "%MV_SKIP_DOCTOR%"=="" (
    echo [MV] WARNING: MV_SKIP_DOCTOR=%MV_SKIP_DOCTOR%, 本次渲染不受 UE FBX 导出契约门禁保护
    goto :doctor_done
)
rem 每次渲染用独立输出文件，避免两个实例并发时互相覆盖，让 findstr 读到别人的结论。
set "DOCTOR_OUT=%TEMP%\mv_render_doctor_%RANDOM%_%RANDOM%.txt"
python "%PROJROOT%\MV\workflow\blender_workflow.py" --doctor --strict --root "%PROJROOT%" > "%DOCTOR_OUT%" 2>&1
if errorlevel 1 goto :doctor_fail
findstr /R /C:"VERDICT.*=PASS" "%DOCTOR_OUT%" >nul
if errorlevel 1 goto :doctor_fail
echo [MV] 前置门禁 PASS: 见 %DOCTOR_OUT%
goto :doctor_done

:doctor_fail
type "%DOCTOR_OUT%"
echo [MV] 前置门禁 FAIL: 退出码非 0 或 stdout 未确认 VERDICT=PASS, 拒绝启动 MRQ
exit /b 1

:doctor_done

rem ---- 记录渲染开始时间戳 (unix 秒): 渲染后 envelope 新鲜度校验用 ----
rem 取不到时间戳不阻断渲染, 但新鲜度校验会被跳过并告警。
set "T0="
for /f %%T in ('"%PWSH%" -NoProfile -Command "[int64](Get-Date -UFormat %%s)" 2^>nul') do set "T0=%%T"
if "%T0%"=="" echo [MV] WARNING: 取不到渲染开始时间戳, 渲染后 envelope 新鲜度校验将跳过

"%UECMD%" "%PROJROOT%\VirtualStudio.uproject" "%MAP%" -game ^
 -MoviePipelineLocalExecutorClass=/Script/MovieRenderPipelineCore.MoviePipelinePythonHostExecutor ^
 -ExecutorPythonClass=/Engine/PythonTypes.MvRenderExecutor ^
 -LevelSequence="%SEQ%" ^
 -MVRes=%RES% -MVOutDir="%OUTDIR%" !EXTRA! !UE_EXTRA! ^
 -unattended -nopause -nosplash -log

if errorlevel 1 (
    echo [MV] Render failed, check the log above
    exit /b 1
)

rem ---- mux mp4 (framerate %FPS%, PNG sequence -^> H.264) ----
for %%A in ("%SEQ%") do set SEQNAME=%%~nA

set FRAMEDIR=%OUTDIR%\%SEQNAME%
set STARTNUM=0
if not exist "%FRAMEDIR%\%SEQNAME%.0000.png" (
    rem When the short range does not start at 0, use the first PNG as ffmpeg start number.
    set "FIRSTPNG="
    for /f "delims=" %%F in ('dir /b /o:n "%FRAMEDIR%\%SEQNAME%.*.png" 2^>nul') do (
        if not defined FIRSTPNG set "FIRSTPNG=%%~nF"
    )
    if not defined FIRSTPNG (
        echo [MV] FAIL: PNG sequence not found in %FRAMEDIR%, MRQ 退出 0 但没有可用画面
        exit /b 1
    )
    for /f "tokens=2 delims=." %%N in ("!FIRSTPNG!") do set "STARTNUM=%%N"
)

echo [MV] Muxing mp4: %OUTDIR%\%SEQNAME%.mp4 (start frame !STARTNUM!)
"%FFMPEG%" -y -framerate %FPS% -start_number !STARTNUM! ^
  -i "%OUTDIR%\%SEQNAME%\%SEQNAME%.%%04d.png" ^
  -c:v libx264 -crf 17 -pix_fmt yuv420p "%OUTDIR%\%SEQNAME%.mp4"

if errorlevel 1 (
    echo [MV] FAIL: ffmpeg mux 失败
    exit /b 1
)
if not exist "%OUTDIR%\%SEQNAME%.mp4" (
    echo [MV] FAIL: ffmpeg 退出 0 却没有产出 mp4
    exit /b 1
)

rem ---- 渲染后落盘报告验收: 执行器 envelope (MVRender_*.json) 必须存在、
rem 来自本次运行 (mtime >= 渲染开始) 且 verdict=PASS。与前置门禁同受
rem MV_SKIP_DOCTOR 控制（显式跳过两侧都告警）。 ----
if not "%MV_SKIP_DOCTOR%"=="" (
    echo [MV] WARNING: MV_SKIP_DOCTOR=%MV_SKIP_DOCTOR%, 跳过渲染后 envelope 验收
    goto :report_done
)
set "MV_RENDER_T0=%T0%"
"%PWSH%" -NoProfile -Command "$ErrorActionPreference='Stop'; $root='%PROJROOT%'; $skipFresh=[string]::IsNullOrEmpty($env:MV_RENDER_T0); $t0=if($skipFresh){0}else{[int64]$env:MV_RENDER_T0}; $log=Join-Path $root 'Saved/MV/Log'; $d=Get-ChildItem -LiteralPath $log -Filter 'MVRender_*.json' -Recurse -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1; if(-not $d){Write-Host 'REPORT_VERIFY=FAIL envelope missing (执行器未落盘 MVRender_*.json)'; exit 1}; if((-not $skipFresh) -and ($d.LastWriteTimeUtc -lt [DateTimeOffset]::FromUnixTimeSeconds($t0).UtcDateTime)){Write-Host ('REPORT_VERIFY=FAIL stale (非本次运行产物): ' + $d.FullName); exit 1}; $rep=Get-Content -LiteralPath $d.FullName -Raw | ConvertFrom-Json; if($rep.verdict -ne 'PASS'){Write-Host ('REPORT_VERIFY=FAIL verdict=' + $rep.verdict + ' ' + $d.FullName); exit 1}; Write-Host ('REPORT_VERIFY=PASS ' + $d.FullName); exit 0"
if errorlevel 1 (
    echo [MV] FAIL: 渲染后 envelope 验收未通过（缺失 / 非本次运行 / 非 PASS）
    exit /b 1
)

:report_done
echo [MV] Done: %OUTDIR%\%SEQNAME%.mp4 (PNG sequence kept alongside)
endlocal & exit /b 0
