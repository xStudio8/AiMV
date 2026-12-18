# -*- coding: utf-8 -*-
"""ACOM 换角兼容性检查（只读）: 源骨架上能否建出 IK_Mannequin 所需的同名重定向链。

运行:
  UnrealEditor-Cmd.exe VirtualStudio.uproject -run=pythonscript
    -script="Scripts/MV/acom/check_skeleton_compat.py" -unattended -nopause -nullrhi -stdout
输出: Scripts/MV/acom/_compat_report.txt
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import unreal  # noqa: E402

import acom_common as C  # noqa: E402

L = []


def p(msg=""):
    L.append(str(msg))
    unreal.log("[ACOM_COMPAT] %s" % msg)


def main():
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    manny_rig = C.load(C.MANNY_IKRIG)
    mctl = unreal.IKRigController.get_controller(manny_rig)
    manny_chains = [str(c.get_editor_property("chain_name")) for c in mctl.get_retarget_chains()]
    p("IK_Mannequin chains (%d): %s" % (len(manny_chains), manny_chains))

    ok = 0
    for entry in C.CHARS:
        cp = C.char_paths(entry)
        p("=" * 60)
        p("[%s] skel=%s" % (cp["name"], cp["skel"]))
        skel = C.load(cp["skel"])
        if skel is None:
            p("  FAIL: skeleton 不存在")
            continue
        anims = C.collect_anims(ar, cp["skel"])
        p("  anims=%d" % len(anims))
        bones = set()
        for ad in anims[:5]:
            a = C.load(str(ad.package_name))
            if a:
                bones.update(C.bone_names_from_anim(a))
        p("  bones(union of <=5 anims)=%d" % len(bones))
        chains, missing = C.resolve_chains(bones)
        p("  chains=%d/%d %s" % (len(chains), len(C.CHAIN_DEFS), chains))
        if missing:
            p("  MISSING: %s" % missing)
        unmapped = [c[0] for c in chains if c[0] not in manny_chains]
        if unmapped:
            p("  WARN 目标 IK_Mannequin 无同名链: %s" % unmapped)
        if not missing:
            ok += 1
        # 源动画本身的有效性(首支)
        if anims:
            a = C.load(str(anims[0].package_name))
            if a:
                tracks, moving = C.motion_stats(a)
                p("  sample anim %s tracks=%d moving=%d" % (
                    anims[0].package_name, tracks, moving))

    p("=" * 60)
    p("RESULT: compatible=%d/%d" % (ok, len(C.CHARS)))
    out = C.write_report(__file__, "_compat_report.txt", L)
    unreal.log("[ACOM_COMPAT] report -> %s" % out)


main()
