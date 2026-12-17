@echo off
for %%I in ("%~dp0..\..\..\..\..") do set "PROJROOT=%%~fI"
setlocal
REM ============================================================
REM  Headless 内存报告生成器（依赖 UnrealEditor-Cmd.exe）
REM  用法:
REM    memreport.bat                       -> 默认加载 Welcome_Level 并 memreport -full
REM    memreport.bat "<MAP>"               -> 指定关卡路径, 如 /Game/AnimationSample/Intro_Beta_Master_lvl
REM    memreport.bat "<MAP>" "<EXECCMDS>"  -> 自定义控制台命令, 如 "obj list class=StaticMesh"
REM  报告落盘: Saved\MV\Log\MemReports\<MAP>-WindowsEditor-<时间戳>
REM ============================================================
set UECMD=%PROJROOT%\..\..\Unreal\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe
set PROJECT=%PROJROOT%\VirtualStudio.uproject

set MAP=%~1
if "%MAP%"=="" set MAP=/Game/AnimationSample/Welcome_Level

set EXECCMDS=%~2
if "%EXECCMDS%"=="" set EXECCMDS=memreport -full; quit

set LOG=%PROJROOT%\Saved\MV\Log\memreport_headless.log

echo [memreport] UE      = %UECMD%
echo [memreport] PROJECT = %PROJECT%
echo [memreport] MAP     = %MAP%
echo [memreport] CMD     = %EXECCMDS%
echo [memreport] LOG     = %LOG%

"%UECMD%" "%PROJECT%" %MAP% -ExecCmds="%EXECCMDS%" -unattended -nopause -nosplash -log -NullRHI -LLM -ABSLOG=%LOG%

echo [memreport] 进程退出, exit code %ERRORLEVEL%
endlocal
