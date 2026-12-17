@echo off
for %%I in ("%~dp0..\..\..\..\..") do set "PROJROOT=%%~fI"

rem 三首歌编辑器一键绑定: 活体角色 + 动画轨 (音频轨已由 commandlet 挂好)

rem 步骤:

rem 1. 本 bat 启动编辑器并自动执行 _bind_song_characters.py (spawn 三角色 + 挂动画轨 + 保存)

rem 2. 完成后控制台看 [BIND] 结果 (三首歌各 entry: binding=OK / anim=OK)

rem 3. mesh 烘焙统一骨架: RTG 双击 ExecuteBatchRetarget (GUI 一次, 统一骨架闭环)

rem 4. 入画渲染: MV_SONG=<歌名> + render_mv.bat (音频轨已挂, 音频源见设计文档第十一章)

start "" "%PROJROOT%\..\..\Unreal\UE_5.8\Engine\Binaries\Win64\UnrealEditor.exe" "%PROJROOT%\VirtualStudio.uproject" -ExecutePythonScript="%PROJROOT%\Scripts\MV\pipelines\bindings\bind_song_characters.py"

