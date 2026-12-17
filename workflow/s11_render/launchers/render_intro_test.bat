@echo off
setlocal
if not defined PROJROOT for %%I in ("%~dp0..\..\..\..\..") do set "PROJROOT=%%~fI"
rem === Intro_Beta MRQ 渲染（短测：角色镜头 448-460 帧）===
rem 用 render_mv.bat 的契约：序列 / 分辨率 / 输出目录 / 地图
set MV_FPS=24
set MV_START_FRAME=448
set MV_END_FRAME=460
set MV_AA_SAMPLES=4
set MV_SKIP_DOCTOR=1

set SEQ=/Game/AnimationSample/Episodes/02_intro_beta/Intro_Beta_Edit
set OUT=%PROJROOT%\Saved/MV/Render\IntroBetaTest
set MAP=Intro_Beta_Master_lvl

echo [ACOM] MRQ short-range test SEQ=%SEQ% MAP=%MAP% FPS=24 range=448-460
call "%PROJROOT%\Scripts\MV\workflow\s11_render\launchers\render_mv.bat" "%SEQ%" 720 "%OUT%" "%MAP%"
echo [ACOM] render_mv.bat returned errorlevel=%errorlevel%
endlocal & exit /b %errorlevel%
