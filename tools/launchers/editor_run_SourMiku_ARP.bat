@echo off
for %%I in ("%~dp0..\..\..\..\..") do set "PROJROOT=%%~fI"

set WARDROBE_SONG=青云之恋

start "" "%PROJROOT%\..\..\Unreal\UE_5.8\Engine\Binaries\Win64\UnrealEditor.exe" "%PROJROOT%\VirtualStudio.uproject" -ExecutePythonScript="%PROJROOT%\Scripts\MV\cc5\ue_wardrobe_slots.py"

echo UE editor launching with slot script...

