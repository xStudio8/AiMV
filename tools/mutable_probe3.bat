@echo off
for %I in ("%~dp0..\..\..") do set "PROJROOT=%~fI"
set "UE=%PROJROOT%\..\..\Unreal\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe"
set "PROJ=D:\Unreal\MutableSample\MutableSample.uproject"
set "LOG=%PROJROOT%\Saved\MV\Log\mutable_probe3.log"
taskkill /IM UnrealEditor-Cmd.exe /F >nul 2>&1
ping -n 3 127.0.0.1 >nul 2>&1
"%UE%" "%PROJ%" -ExecCmds="py exec(open(r'%PROJROOT%/Scripts/MV/tools/mutable_probe3.py').read()); quit" -unattended -nopause -nosplash -NullRHI -log -ABSLOG="%LOG%"
echo Done. See %LOG%
