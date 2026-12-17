# -*- coding: utf-8 -*-
"""
无头导入 Content/MorroMotion/Source 下的 FBX 动画到 /Game/MorroMotion/Animations/Source。
用 UnrealEditor-Cmd + ExecutePythonScript 运行，全程无 UI 弹窗：
  - 每个任务显式设置 AutomatedAssetImportData / 骨架 / 采样率选项；
  - 挂到包内已有骨架 UE4_Mannequin_Skeleton，避免逐个询问。
用法（Git Bash）：
  MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL="*" DOTNET_ROOT="<UE_ROOT>/Engine/Binaries/ThirdParty/DotNet/10.0/win-x64" \
    "<UE_ROOT>/Engine/Binaries/Win64/UnrealEditor-Cmd.exe" \
    "<PROJECT>/VirtualStudio.uproject" \
    -run=pythonscript -script="<PROJECT>/Scripts/MV/workflow/s04_anim/import_morro_motion.py" -stdout -unattended -nosplash -nullrhi
源目录可用 MORRO_SRC_DIR 覆盖；注意：运行前必须关闭 GUI 编辑器（内存不足会 OOM）。
"""
import os
import unreal

# 目录重组: 自举上级目录进 sys.path (contract 在 MV 根)
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))))

from contract.paths import CONTENT


SRC_DIR = os.environ.get("MORRO_SRC_DIR") or \
    os.path.join(CONTENT, "MorroMotion", "Source")
DST_PATH = "/Game/MorroMotion/Animations/Source"
SKELETON = "/Game/MorroMotion/Mannequin/Character/Mesh/UE4_Mannequin_Skeleton"

if not os.path.isdir(SRC_DIR):
    unreal.log_error("MorroMotion import: source dir not found: %s" % SRC_DIR)
    raise SystemExit(1)

fbx_files = sorted(f for f in os.listdir(SRC_DIR) if f.lower().endswith(".fbx"))
# TEST=1 时只导入前 2 个文件用于验证
if os.environ.get("TEST") == "1":
    fbx_files = fbx_files[:2]
unreal.log("MorroMotion import: found %d fbx files" % len(fbx_files))
if not fbx_files:
    unreal.log_error("MorroMotion import: no FBX found under %s" % SRC_DIR)
    raise SystemExit(1)

skeleton = unreal.load_asset(SKELETON)
if skeleton is None:
    unreal.log_error("MorroMotion import: skeleton not found: %s" % SKELETON)
    raise SystemExit(1)

tasks = []
for fbx in sorted(fbx_files):
    name = os.path.splitext(fbx)[0]
    # 资产名规整：空格 -> 下划线（与包内 Dance_MoCap 命名一致）
    asset_name = "".join(c if c.isalnum() else "_" for c in name)

    options = unreal.FbxImportUI()
    fbx_type = next(m for m in dir(unreal.FBXImportType) if "ANIM" in m.upper())
    options.set_editor_property("mesh_type_to_import", getattr(unreal.FBXImportType, fbx_type))
    options.set_editor_property("import_mesh", False)
    options.set_editor_property("import_animations", True)
    options.set_editor_property("import_materials", False)
    options.set_editor_property("import_textures", False)
    options.set_editor_property("skeleton", skeleton)

    task = unreal.AssetImportTask()
    task.filename = os.path.join(SRC_DIR, fbx)
    task.destination_path = DST_PATH
    task.destination_name = asset_name
    task.automated = True      # 不弹对话框
    task.replace_existing = True
    task.save = True           # 导入后直接保存包
    task.options = options
    tasks.append(task)

atools = unreal.AssetToolsHelpers.get_asset_tools()
atools.import_asset_tasks(tasks)
unreal.log("MorroMotion import: done, %d tasks" % len(tasks))
