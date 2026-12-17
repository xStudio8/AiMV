@echo off
setlocal
if not defined PROJROOT for %%I in ("%~dp0..\..\..\..\..") do set "PROJROOT=%%~fI"
rem === FirstSound MV 镜头4特写渲染验证（2100-2130，30fps）===
set MV_FPS=30
set MV_START_FRAME=2100
set MV_END_FRAME=2130
set MV_AA_SAMPLES=4
set MV_SKIP_DOCTOR=1

set SEQ=/Game/MV/FirstSound/Sequences/FIRST_Master
set OUT=%PROJROOT%\Saved/MV/Render\FirstSoundShot4
set MAP=MV_Stage

echo [ACOM] FirstSound shot4 render SEQ=%SEQ% MAP=%MAP% FPS=30 range=2100-2130
call "%PROJROOT%\Scripts\MV\workflow\s11_render\launchers\render_mv.bat" "%SEQ%" 720 "%OUT%" "%MAP%"
echo [ACOM] render returned %errorlevel%
endlocal & exit /b %errorlevel%
