# -*- coding: utf-8 -*-
"""
建立解耦工作流的标准骨架包 /Game/Characters/Rig/MMD/

做法: 复制 LanRuo 的骨架与网格作为"标准骨架/标准源网格"
  - MMD_Standard_Skeleton : 今后所有舞蹈/表情动画统一导入到这个骨架
  - MMD_Standard_Mesh     : 运行时重定向节点的源网格 + 各模型 RTG 的源网格
幂等: 已存在则跳过。

运行 (先关闭 GUI 编辑器):
  UnrealEditor-Cmd.exe <uproject> -run=pythonscript -script="<本文件>" -unattended -nopause
"""

import unreal

# 目录重组: 自举上级目录进 sys.path (mv_log/mv_common 仍在 MV 根)
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))


SRC_SKELETON = "/Game/Characters/NPR/LanRuo/Rig/lanruo_Apose_Skeleton"
SRC_MESH = "/Game/Characters/NPR/LanRuo/lanruo_Apose"
DST_DIR = "/Game/Characters/Rig/MMD"
DST_SKELETON = DST_DIR + "/MMD_Standard_Skeleton"
DST_MESH = DST_DIR + "/MMD_Standard_Mesh"


def p(msg):
    print("[StdRig] %s" % msg)


def main():
    unreal.EditorAssetLibrary.make_directory(DST_DIR)

    # 骨架
    if unreal.EditorAssetLibrary.does_asset_exist(DST_SKELETON):
        p("骨架已存在, 跳过: %s" % DST_SKELETON)
    else:
        ok = unreal.EditorAssetLibrary.duplicate_asset(SRC_SKELETON, DST_SKELETON)
        p("复制骨架 %s → %s: %s" % (SRC_SKELETON, DST_SKELETON, ok))
        if not ok:
            # 失败早退也保存一次: duplicate 产生的任何部分资产不保存即丢
            unreal.EditorAssetLibrary.save_directory(DST_DIR, only_if_is_dirty=True)
            return

    # 网格 (复制后骨架引用仍指向 lanruo 骨架, 无碍: 骨骼集合相同)
    if unreal.EditorAssetLibrary.does_asset_exist(DST_MESH):
        p("网格已存在, 跳过: %s" % DST_MESH)
    else:
        ok = unreal.EditorAssetLibrary.duplicate_asset(SRC_MESH, DST_MESH)
        p("复制网格 %s → %s: %s" % (SRC_MESH, DST_MESH, ok))

    # 校验: 标准网格的骨架应等于标准骨架 (复制网格时 UE 会把骨架引用也复制为同路径)
    mesh = unreal.EditorAssetLibrary.load_asset(DST_MESH)
    if mesh:
        skel = mesh.get_editor_property("skeleton")
        p("标准网格当前骨架: %s" % (skel.get_path_name() if skel else "无"))

    # 保存 (duplicate 不落盘, 不保存则命令行会话退出即丢失)
    saved = unreal.EditorAssetLibrary.save_directory(DST_DIR, only_if_is_dirty=True)
    p("保存 %s: %s" % (DST_DIR, saved))
    p("done")


if __name__ == "__main__":
    main()
