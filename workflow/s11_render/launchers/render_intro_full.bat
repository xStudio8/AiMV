@echo off
setlocal
if not defined PROJROOT for %%I in ("%~dp0..\..\..\..\..") do set "PROJROOT=%%~fI"
rem === Intro_Beta MRQ 全片渲染（720p / 24fps / 0-1928 全帧）===
rem 复用短测验证过的参数；不设 MV_START_FRAME/MV_END_FRAME 即渲全片。
set MV_FPS=24
set MV_AA_SAMPLES=4
set MV_SKIP_DOCTOR=1

set SEQ=/Game/AnimationSample/Episodes/02_intro_beta/Intro_Beta_Edit
set OUT=%PROJROOT%\Saved/MV/Render\IntroBetaFull
set MAP=Intro_Beta_Master_lvl

echo [ACOM] FULL RENDER SEQ=%SEQ% MAP=%MAP% FPS=24 RES=720 AA=4 FULL-RANGE
call "%PROJROOT%\Scripts\MV\workflow\s11_render\launchers\render_mv.bat" "%SEQ%" 720 "%OUT%" "%MAP%"
echo [ACOM] render_mv.bat returned errorlevel=%errorlevel%
endlocal & exit /b %errorlevel%
