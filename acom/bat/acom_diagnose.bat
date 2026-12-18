@echo off
rem 无头运行 ACOM 诊断：自动清理残留进程 -> 用 -ExecCmds 调 py 执行脚本（只读序列资产）
set "UE=%PROJROOT%\..\..\Unreal\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe"
set "PROJ=%PROJROOT%\VirtualStudio.uproject"
set "SCRIPT=%PROJROOT%\Scripts\MV\acom\diagnose_intro_beta.py"
set "LOG=%PROJROOT%\Saved\MV\Log\%LOGDATE%\acom_diag_v4.log"

if not exist "%PROJROOT%\Saved\MV\Log\%LOGDATE%" mkdir "%PROJROOT%\Saved\MV\Log\%LOGDATE%"

taskkill /IM UnrealEditor-Cmd.exe /F >nul 2>&1
ping -n 3 127.0.0.1 >nul 2>&1

echo Running ACOM diagnose v4 ...
"%UE%" "%PROJ%" -ExecCmds="py exec(open(r'%PROJROOT%/Scripts/MV/acom/diagnose_intro_beta.py').read()); quit" -unattended -nopause -nosplash -NullRHI -log -ABSLOG="%LOG%"
echo Done. See %LOG%
