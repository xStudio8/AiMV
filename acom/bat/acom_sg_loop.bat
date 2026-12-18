@echo off
REM Per-shot rebind loop: one engine instance per shot (avoids multi-shot engine hang)
setlocal enabledelayedexpansion
set "UE=%PROJROOT%\..\..\Unreal\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe"
set "PROJ=%PROJROOT%\VirtualStudio.uproject"
set "OUTDIR=%PROJROOT%\Saved/MV/Log/MV"
if not exist "%OUTDIR%" mkdir "%OUTDIR%"
taskkill /IM UnrealEditor-Cmd.exe /F >nul 2>&1
ping -n 3 127.0.0.1 >nul 2>&1

for /f "usebackq delims=" %%s in ("%PROJROOT%\Scripts\MV\acom\_shots.txt") do (
    echo ===SHOT %%s ===
    set "ACOM_SHOT=%%s"
    set "LOG=%OUTDIR%\acom_sg_loop_%%s.log"
    "%UE%" "%PROJ%" -ExecCmds="py exec(open(r'%PROJROOT%/Scripts/MV/acom/rebind_sequences.py').read()); quit" -unattended -nopause -nosplash -NullRHI -log -ABSLOG="!LOG!"
    if exist "%PROJROOT%\Scripts\MV\acom\_rebind_out.txt" copy /Y "%PROJROOT%\Scripts\MV\acom\_rebind_out.txt" "%OUTDIR%\rebind_%%s.txt" >nul
)
echo ALL DONE
