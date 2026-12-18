@echo off
set "UE=%PROJROOT%\..\..\Unreal\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe"
set "PROJ=%PROJROOT%\VirtualStudio.uproject"
set "LOG=%PROJROOT%\Saved\MV\Log\%LOGDATE%\acom_sg_p3full.log"
set "ACOM_SHOT=02_010_0005,02_010_0010,02_010_0020,02_010_0030,02_010_0040,02_010_0050,02_010_0052,02_010_0055,02_010_0060,02_010_0062,02_010_0065,02_010_0070,02_010_0080,02_010_0090,02_010_0100,02_010_0110,02_010_0120,02_010_0130,02_010_0140,02_010_0170,02_010_0180,02_010_0190,02_010_0200,02_010_0210"
if not exist "%PROJROOT%\Saved\MV\Log\%LOGDATE%" mkdir "%PROJROOT%\Saved\MV\Log\%LOGDATE%"
taskkill /IM UnrealEditor-Cmd.exe /F >nul 2>&1
ping -n 3 127.0.0.1 >nul 2>&1
"%UE%" "%PROJ%" -ExecCmds="py exec(open(r'%PROJROOT%/Scripts/MV/acom/rebind_sequences.py').read()); quit" -unattended -nopause -nosplash -NullRHI -log -ABSLOG="%LOG%"
echo Done. See %LOG%
