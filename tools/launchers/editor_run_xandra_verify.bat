@echo off
for %%I in ("%~dp0..\..\..\..\..") do set "PROJROOT=%%~fI"

rem XANDRA 角色中心运行时验证: 捏脸 UI + NPC 批量 + ARKit 面部

rem 1. Lvl_MAIN_CharacterCreator: 完整捏脸 UI (字段驱动 Mesh/Float/Colour/Texture)

rem 2. 保存 .xchar 预设 -> Content/XANDRA/Characters/Imported 出现预设文件

rem 3. NPC 批量: Lvl_DEMO_Game 地图 + _Master 批量生成逻辑

rem 4. ARKit 面部: LiveLink Face 源连接后 morph 驱动 (Windows 需 LiveLink Face App)

start "" "%PROJROOT%\..\..\Unreal\UE_5.8\Engine\Binaries\Win64\UnrealEditor.exe" "%PROJROOT%\VirtualStudio.uproject" "/Game/XANDRA/CharacterCreator/Maps/Lvl_MAIN_CharacterCreator" -game

