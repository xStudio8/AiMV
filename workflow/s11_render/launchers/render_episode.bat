@echo off
rem ============================================================
rem 契约驱动的 MRQ 无头渲染（016）：episode.json → PNG 序列 → mp4
rem Usage: render_episode.bat <episode.json 相对/绝对路径> [720|1080] [OutputDir] [MapName]
rem Example:
rem   render_episode.bat contract/episode.json
rem   render_episode.bat contract/examples/step1_ue5.json 720
rem 契约是唯一事实源：fps/分辨率(未显式给参时)/map(未给参时)/帧段全部来自契约。
rem 执行器: Content/Python/episode_render_executor.py (EpisodeRenderExecutor)
rem Optional env vars:
rem   MV_SKIP_DOCTOR=1        跳过 doctor 前置门禁（与 render_mv.bat 同语义）
rem   MV_START_FRAME/MV_END_FRAME 已由契约帧段决定；如需更短片段直接改契约
rem   UE_EXTRA                额外 UE 参数（如 -sm5 绕过 SM6 shader 缺失）
rem ============================================================
setlocal enabledelayedexpansion

set EP_JSON=%~1
if "%EP_JSON%"=="" (
    echo Usage: render_episode.bat ^<episode.json^> [720^|1080] [OutputDir] [MapName]
    exit /b 1
)

set RES=%~2
set OUTDIR=%~3
set MAP=%~4

rem ---- 契约路径解析为绝对路径（相对路径按 Scripts/MV 解析） ----
for %%I in ("%~dp0..\..\..\..\..") do set "PROJROOT=%%~fI"
if not exist "%EP_JSON%" set "EP_JSON=%PROJROOT%\Scripts\MV\%EP_JSON%"
if not exist "%EP_JSON%" (
    echo [EpisodeRender] FAIL: 契约文件不存在: %~1
    exit /b 1
)

rem ---- 外部工具：与 render_mv.bat 同默认推导 ----
set "UECMD=%MV_UE_CMD%"
if "%UECMD%"=="" set "UECMD=%PROJROOT%\..\..\Unreal\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe"
set "FFMPEG=%MV_FFMPEG%"
if "%FFMPEG%"=="" set "FFMPEG=%PROJROOT%\Plugins\ue5-mmd-toolkit\Tools\ffmpeg\ffmpeg.exe"
set "PWSH=%MV_PWSH%"
if "%PWSH%"=="" set "PWSH=F:\tool\dev\PowerShell7\pwsh.exe"

rem ---- 契约 → UE 命令行参数（分辨率/map 由执行器从契约读取，bat 只透传） ----
set "EPABS=%EP_JSON%"
for %%J in ("%EPABS%") do set "EPABS=%%~fJ"
set "EXTRA=-MVCEpisodeJson=%EPABS%"
if not "%RES%"=="" set "EXTRA=!EXTRA! -MVRes=%RES%"
if not "%MAP%"=="" set "MAPARG=%MAP%"
if not "%OUTDIR%"=="" set "EXTRA=!EXTRA! -MVOutDir=%OUTDIR%"
rem 无参时从契约内容提取 map（bat 与执行器都不硬编码地图）
if "%MAPARG%"=="" for /f "usebackq delims=" %%M in (`python -c "import json,sys; print(json.load(open(sys.argv[1],encoding='utf-8')).get('map',''))" "%EPABS%"`) do set "MAPARG=%%M"
if "%MAPARG%"=="" (
    echo [EpisodeRender] FAIL: 契约缺 map 字段且未显式指定地图
    exit /b 1
)

echo [EpisodeRender] 契约=%EPABS% 分辨率=%RES% 输出=%OUTDIR% 地图=%MAPARG%
echo [EpisodeRender] ProjectRoot=%PROJROOT%

rem ---- 渲染开始时间戳（envelope 新鲜度校验用） ----
set "T0="
for /f %%T in ('"%PWSH%" -NoProfile -Command "[int64](Get-Date -UFormat %%s)" 2^>nul') do set "T0=%%T"

rem ---- 无头渲染：-game 模式，执行器渲染完自动 quit_editor ----
"%UECMD%" "%PROJROOT%\VirtualStudio.uproject" "%MAPARG%" -game ^
 -MoviePipelineLocalExecutorClass=/Script/MovieRenderPipelineCore.MoviePipelinePythonHostExecutor ^
 -ExecutorPythonClass=/Engine/PythonTypes.EpisodeRenderExecutor ^
 !EXTRA! !UE_EXTRA! ^
 -unattended -nopause -nosplash -log

if errorlevel 1 (
    echo [EpisodeRender] FAIL: UE 渲染进程退出码非 0
    exit /b 1
)

rem ---- ffmpeg 合成：PNG 序列 → mp4（帧率=契约 fps） ----
rem episode_id 从契约内容读取（执行器按它建输出目录，不等于 json 文件名）
for /f "usebackq delims=" %%E in (`python -c "import json,sys; print(json.load(open(sys.argv[1],encoding='utf-8'))['episode_id'])" "%EPABS%"`) do set "EPID=%%E"
rem 帧率同样来自契约：mux 帧率与渲染帧率不一致会导致成片变速
for /f "usebackq delims=" %%F in (`python -c "import json,sys; print(json.load(open(sys.argv[1],encoding='utf-8')).get('fps',30))" "%EPABS%"`) do set "EPFPS=%%F"
if "%EPFPS%"=="" set "EPFPS=30"
if "%EPID%"=="" (
    echo [EpisodeRender] FAIL: 无法从契约读取 episode_id
    exit /b 1
)
if "%OUTDIR%"=="" set "OUTDIR=%PROJROOT%\Saved\MovieRenders"
set "FRAMEDIR=%OUTDIR%\%EPID%\%EPID%"
set "STARTNUM=0"
if not exist "%FRAMEDIR%\%EPID%.0000.png" (
    rem 短帧段不从 0 开始时, 用第一张 PNG 作起点
    for /f "delims=" %%F in ('dir /b /o:n "%FRAMEDIR%\%EPID%.*.png" 2^>nul') do (
        if not defined FIRSTPNG set "FIRSTPNG=%%~nF"
    )
    if not defined FIRSTPNG (
        echo [EpisodeRender] FAIL: PNG 序列未找到: %FRAMEDIR%
        exit /b 1
    )
    for /f "tokens=2 delims=." %%N in ("!FIRSTPNG!") do set "STARTNUM=%%N"
)

echo [EpisodeRender] Muxing mp4: %OUTDIR%\%EPID%.mp4 (start frame !STARTNUM!)
"%FFMPEG%" -y -framerate %EPFPS% -start_number !STARTNUM! ^
  -i "%FRAMEDIR%\%EPID%.%%04d.png" ^
  -c:v libx264 -crf 17 -pix_fmt yuv420p "%OUTDIR%\%EPID%.mp4"
if errorlevel 1 (
    echo [EpisodeRender] FAIL: ffmpeg mux 失败
    exit /b 1
)
if not exist "%OUTDIR%\%EPID%.mp4" (
    echo [EpisodeRender] FAIL: ffmpeg 退出 0 却没有产出 mp4
    exit /b 1
)

rem ---- 渲染后 envelope 验收（与 render_mv.bat 同机制） ----
set "MV_RENDER_T0=%T0%"
"%PWSH%" -NoProfile -Command "$ErrorActionPreference='Stop'; $root='%PROJROOT%'; $t0=[int64]$env:MV_RENDER_T0; $log=Join-Path $root 'Saved/MV/Log'; $d=Get-ChildItem -LiteralPath $log -Filter 'MVRender_*.json' -Recurse -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1; if(-not $d){Write-Host 'ENVELOPE=FAIL missing'; exit 1}; if($d.LastWriteTimeUtc -lt [DateTimeOffset]::FromUnixTimeSeconds($t0).UtcDateTime){Write-Host ('ENVELOPE=FAIL stale: '+$d.FullName); exit 1}; $rep=Get-Content -LiteralPath $d.FullName -Raw | ConvertFrom-Json; if($rep.verdict -ne 'PASS'){Write-Host ('ENVELOPE=FAIL verdict='+$rep.verdict); exit 1}; Write-Host ('ENVELOPE=PASS '+$d.FullName); exit 0"
if errorlevel 1 (
    echo [EpisodeRender] FAIL: 渲染后 envelope 验收未通过
    exit /b 1
)

echo [EpisodeRender] Done: mp4 见 %OUTDIR%（ffmpeg 合成与 PNG 计数详见执行器 envelope）
endlocal & exit /b 0
