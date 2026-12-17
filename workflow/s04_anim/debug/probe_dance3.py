# -*- coding: utf-8 -*-
"""探针 v3: 采样 侠客行-all 骨骼姿态, 判断导入后运动数据是否存在"""
import io
import os
import unreal

OUT = os.path.join(unreal.Paths.convert_relative_path_to_full(
    unreal.Paths.project_saved_dir()), "probe_dance3_result.txt")
lines = []


def p(s):
    lines.append(str(s))


def flush():
    with io.open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


ANIM = "/Game/MV/Motions/侠客行/侠客行-all"
BONES = ["センター", "グルーブ", "腰", "上半身", "首", "頭",
         "左足", "右足", "左ひざ", "右ひざ", "左足首", "右足首",
         "左腕", "右腕", "全ての親"]

anim = unreal.EditorAssetLibrary.load_asset(ANIM)
if not anim:
    p("NOT FOUND")
else:
    skel = anim.get_editor_property("skeleton")
    p("skeleton=%s" % skel.get_name())
    # 骨骼名匹配检查
    for b in BONES:
        try:
            ok = unreal.AnimationLibrary.does_bone_name_exist(anim, b)
        except Exception as e:
            ok = "ERR:%s" % e
        p("  has bone '%s': %s" % (b, ok))
    # 采样姿态: 0 / 中 / 末 帧
    FRAMES = [0, 1800, 3600, 5400, 7400]
    for b in ["センター", "グルーブ", "左足", "右足", "左足首", "右足首", "上半身"]:
        try:
            poses = unreal.AnimationLibrary.get_bone_poses_for_frame(anim, b, FRAMES)
        except Exception as e:
            p("  %s ERR: %s" % (b, e))
            continue
        if not poses:
            p("  %s: 无数据" % b)
            continue
        p("  %s:" % b)
        for fr, t in zip(FRAMES, poses):
            loc = t.translation; rot = t.rotation
            p("    f%-5d pos=(%.2f,%.2f,%.2f) rot=(%.3f,%.3f,%.3f,%.3f)" % (
                fr, loc.x, loc.y, loc.z, rot.x, rot.y, rot.z, rot.w))
flush()
print("[ProbeDance3] done")
