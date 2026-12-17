@echo off
setlocal
if not defined PROJROOT for %%I in ("%~dp0..\..\..\..\..") do set "PROJROOT=%%~fI"
rem === 验证新卡点：跨机位1->2切换点(帧270) ===
set MV_FPS=30
set MV_START_FRAME=255
set MV_END_FRAME=285
set MV_AA_SAMPLES=4
set MV_SKIP_DOCTOR=1
set SEQ=/Game/MV/FirstSound/Sequences/FIRST_Master
set OUT=%PROJROOT%\Saved/MV/Render\FirstSoundCutCheck
set MAP=MV_Stage
echo [ACOM] cutcheck 255-285 (切换点270)
call "%PROJROOT%\Scripts\MV\workflow\s11_render\launchers\render_mv.bat" "%SEQ%" 720 "%OUT%" "%MAP%"
echo [ACOM] render returned %errorlevel%
endlocal & exit /b %errorlevel%
