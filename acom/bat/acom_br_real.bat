@echo off
set "UE=%PROJROOT%\..\..\Unreal\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe"
set "PROJ=%PROJROOT%\VirtualStudio.uproject"
set "LOG=%PROJROOT%\Saved\MV\Log\%LOGDATE%\acom_br_real.log"
if not exist "%PROJROOT%\Saved\MV\Log\%LOGDATE%" mkdir "%PROJROOT%\Saved\MV\Log\%LOGDATE%"
taskkill /IM UnrealEditor-Cmd.exe /F >nul 2>&1
ping -n 3 127.0.0.1 >nul 2>&1
set MA_DRY_RUN=
set MA_SCAN_DIR=/Game/MV/_AnimProbe2
"%UE%" "%PROJ%" -ExecCmds="py exec(open(r'%PROJROOT%/Scripts/MV/acom/batch_reassign_materials.py').read()); quit" -unattended -nopause -nosplash -NullRHI -log -ABSLOG="%LOG%"
echo Done. See %LOG%
