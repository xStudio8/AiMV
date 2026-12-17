# -*- coding: utf-8 -*-
"""
无头批量导入 Assets/Animation/GASP/Animations 下的 FBX 动画（保留子目录结构）
到 /Game/Animations/GASP/Animations/<子分类>，绑定到 UE5 Manny 骨架。
用法（Git Bash，运行前必须关闭 GUI 编辑器）：
  MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL="*" DOTNET_ROOT="<UE_ROOT>/Engine/Binaries/ThirdParty/DotNet/10.0/win-x64" \
    "<UE_ROOT>/Engine/Binaries/Win64/UnrealEditor-Cmd.exe" \
    "<PROJECT>/VirtualStudio.uproject" \
    -run=pythonscript -script="<PROJECT>/Scripts/MV/workflow/s04_anim/import_gasp_animations.py" -stdout -unattended -nosplash -nullrhi
源目录可用 GASP_SRC_ROOT 覆盖；TEST=1 只导入前 2 个文件验证。
"""
import os
import unreal

# 目录重组: 自举上级目录进 sys.path (contract 在 MV 根)
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))))

from contract.paths import ASSETS


SRC_ROOT = os.environ.get("GASP_SRC_ROOT") or \
    os.path.join(ASSETS, "Animation", "GASP", "Animations")
DST_ROOT = "/Game/Animations/GASP/Animations"
# 历史硬编码 /Game/QS_MM_Sample/... 与实际落盘 /Game/Animations/QS_MM_Sample/...
# 不一致，重导会 skeleton not found 却仍继续导入（假 PASS）。改为按候选探测，
# 可用 GASP_SKELETON 显式覆盖；全部缺失即 fail-loud。
SKELETON_CANDIDATES = [
    os.environ.get("GASP_SKELETON") or "",
    "/Game/Animations/QS_MM_Sample/Demo/Characters/Manny/SKM_Manny_Skeleton",
    "/Game/QS_MM_Sample/Demo/Characters/Manny/SKM_Manny_Skeleton",
    "/Game/Characters/Mannequins/Meshes/SKM_Manny_Skeleton",
]

if not os.path.isdir(SRC_ROOT):
    unreal.log_error("GASP import: source dir not found: %s" % SRC_ROOT)
    raise SystemExit(1)

# 递归收集所有 FBX（含子目录）
fbx_files = []
for root, _dirs, files in os.walk(SRC_ROOT):
    for f in sorted(files):
        if f.lower().endswith(".fbx"):
            fbx_files.append(os.path.join(root, f))
fbx_files.sort()

# TEST=1 只导入前 2 个验证
if os.environ.get("TEST") == "1":
    fbx_files = fbx_files[:2]
unreal.log("GASP import: found %d fbx files" % len(fbx_files))
# 0 FBX 也会走到「all done, 0 imported」并退出 0，是路径漂移型假 PASS
if not fbx_files:
    unreal.log_error("GASP import: no FBX found under %s" % SRC_ROOT)
    raise SystemExit(1)

_EXPLICIT = os.environ.get("GASP_SKELETON") or ""
SKELETON = ""
skeleton_asset = None
if _EXPLICIT:
    # 显式覆盖必须单独强校验，不许静默回退到其它候选
    skeleton_asset = unreal.load_asset(_EXPLICIT)
    if skeleton_asset is None:
        unreal.log_error("GASP import: explicit GASP_SKELETON not found: %s" % _EXPLICIT)
        raise SystemExit(1)
    SKELETON = _EXPLICIT
else:
    for _cand in SKELETON_CANDIDATES:
        if not _cand:
            continue
        _obj = unreal.load_asset(_cand)
        if _obj is not None:
            SKELETON, skeleton_asset = _cand, _obj
            break
unreal.log("GASP import: skeleton resolved = %s" % (SKELETON or "NONE"))
if skeleton_asset is None:
    unreal.log_error("GASP import: no Manny skeleton found in candidates %s"
                     % [c for c in SKELETON_CANDIDATES if c])
    raise SystemExit(1)
if not isinstance(skeleton_asset, unreal.Skeleton):
    unreal.log_error("GASP import: resolved asset is not a Skeleton: %s (%s)"
                     % (SKELETON, type(skeleton_asset)))
    raise SystemExit(1)
else:
    tasks = []
    for fbx in fbx_files:
        rel = os.path.relpath(fbx, SRC_ROOT)          # 如 AimOffset/M_Neutral_AO_Crouch_X0_Y0.FBX
        sub_dir = os.path.dirname(rel).replace("\\", "/")
        name = os.path.splitext(os.path.basename(rel))[0]
        # 资产名规整：+/- 保留方向语义（p/m），其余非法字符 -> 下划线
        asset_name = name.replace("+", "p").replace("-", "m")
        asset_name = "".join(c if (c.isalnum() or c == "_") else "_" for c in asset_name)

        options = unreal.FbxImportUI()
        anim_type = next((m for m in dir(unreal.FBXImportType) if "ANIM" in m.upper()), None)
        if not anim_type:
            print("[GASP] FAIL 找不到 FBXImportType 的 ANIM 枚举")
            raise SystemExit(1)
        options.set_editor_property("mesh_type_to_import", getattr(unreal.FBXImportType, anim_type))
        options.set_editor_property("import_mesh", False)
        options.set_editor_property("import_animations", True)
        options.set_editor_property("import_materials", False)
        options.set_editor_property("import_textures", False)
        options.set_editor_property("skeleton", skeleton_asset)

        task = unreal.AssetImportTask()
        task.filename = fbx
        task.destination_path = DST_ROOT + ("/" + sub_dir if sub_dir else "")
        task.destination_name = asset_name
        task.automated = True
        task.replace_existing = True
        task.save = True
        task.options = options
        tasks.append(task)

    atools = unreal.AssetToolsHelpers.get_asset_tools()
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    # 小批量 + 批间 GC，避免 OOM（16GB 内存 + 小页面文件环境）
    batch = 20
    done = 0
    pending = []
    for task in tasks:
        # 断点续跑：已存在的资产跳过（replace_existing 场景已导入即有效）
        if ar.get_asset_by_object_path("%s/%s.%s" % (task.destination_path, task.destination_name, task.destination_name)).is_valid():
            done += 1
            continue
        pending.append(task)
    unreal.log("GASP import: %d already exist, %d to import" % (done, len(pending)))
    for i in range(0, len(pending), batch):
        atools.import_asset_tasks(pending[i:i + batch])
        unreal.SystemLibrary.collect_garbage()
        unreal.log("GASP import: batch %d/%d done" % (i // batch + 1, (len(pending) + batch - 1) // batch))
    unreal.log("GASP import: all done, %d imported, %d skipped" % (len(pending), done))
