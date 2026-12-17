@echo off
setlocal
if not defined PROJROOT for %%I in ("%~dp0..\..\..\..\..") do set "PROJROOT=%%~fI"
rem === FirstSound MV 短片段渲染验证（跨机位切换点 590-620，30fps）===
set MV_FPS=30
set MV_START_FRAME=590
set MV_END_FRAME=620
set MV_AA_SAMPLES=4
set MV_SKIP_DOCTOR=1

set SEQ=/Game/MV/FirstSound/Sequences/FIRST_Master
set OUT=%PROJROOT%\Saved/MV/Render\FirstSoundTest
set MAP=MV_Stage

echo [ACOM] FirstSound test render SEQ=%SEQ% MAP=%MAP% FPS=30 range=590-620
call "%PROJROOT%\Scripts\MV\workflow\s11_render\launchers\render_mv.bat" "%SEQ%" 720 "%OUT%" "%MAP%"
echo [ACOM] render returned %errorlevel%
endlocal & exit /b %errorlevel%
