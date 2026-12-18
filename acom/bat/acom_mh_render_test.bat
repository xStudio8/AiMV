@echo off
set "UE=%PROJROOT%\..\..\Unreal\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe"
set "PROJ=%PROJROOT%\VirtualStudio.uproject"
set "OUT=%PROJROOT%\Saved\MV\Render\_MHTest"
set "LOG=%PROJROOT%\Saved\MV\Log\%LOGDATE%\acom_mh_render_test.log"
if not exist "%OUT%" mkdir "%OUT%"
if not exist "%PROJROOT%\Saved\MV\Log\%LOGDATE%" mkdir "%PROJROOT%\Saved\MV\Log\%LOGDATE%"
taskkill /IM UnrealEditor-Cmd.exe /F >nul 2>&1
ping -n 3 127.0.0.1 >nul 2>&1
"%UE%" "%PROJ%" /Game/MetaHuman/Levels/MH_Turntable -game -MoviePipelineLocalExecutorClass=/Script/MovieRenderPipelineCore.MoviePipelinePythonHostExecutor -ExecutorPythonClass=/Engine/PythonTypes.MvRenderExecutor -LevelSequence=/Game/MetaHuman/Sequencer/MetaHumanSample_Sequence -MVRes=720 -MVOutDir="%OUT%" -MVStartFrame=30 -MVEndFrame=32 -MVAASamples=4 -MVFps=30 -MVWarmUp=8 -MVQuality=compatible -unattended -nopause -nosplash -log -ABSLOG="%LOG%"
echo EXIT=%ERRORLEVEL%
echo Done. See %LOG%
