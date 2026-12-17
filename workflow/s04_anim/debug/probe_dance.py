# -*- coding: utf-8 -*-
"""探针: 采样 侠客行-all 导入后的骨骼关键帧, 与源 VMD 对比"""
import io
import os
import unreal

OUT = os.path.join(unreal.Paths.convert_relative_path_to_full(
    unreal.Paths.project_saved_dir()), "probe_dance_result.txt")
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
    p("class=%s" % anim.get_class().get_name())
    skel = anim.get_editor_property("skeleton")
    p("skeleton=%s" % skel.get_name())
    # 骨架里实际存在的骨名(抽查)
    have = []
    for b in BONES:
        try:
            ok = skel.has_bone(b) if hasattr(skel, "has_bone") else None
        except Exception:
            ok = None
        have.append((b, ok))
    p("skeleton has_bone: %s" % have)
    for b in BONES:
        try:
            pk = unreal.AnimationLibrary.get_position_keys(anim, b)
            rk = unreal.AnimationLibrary.get_rotation_keys(anim, b)
        except Exception as e:
            p("  %s: ERR %s" % (b, e))
            continue
        if not pk and not rk:
            p("  %-8s: 无轨" % b)
            continue
        def spread(vals):
            if len(vals) < 2:
                return 0.0
            return max(vals) - min(vals)
        px = spread([v.x for v in pk]); py = spread([v.y for v in pk]); pz = spread([v.z for v in pk])
        rw = spread([v.x for v in rk]); rs = spread([v.y for v in rk])
        p("  %-8s: pos=%d帧 spread=(%.2f,%.2f,%.2f)  rot=%d帧 spread=(%.4f,%.4f)" % (
            b, len(pk), px, py, pz, len(rk), rw, rs))
        # 采样前3帧与中间帧
        n = len(pk)
        for idx in sorted(set([0, n // 2, n - 1])) if n else []:
            v = pk[idx]
            p("      pos[%d/%d]=(%.2f,%.2f,%.2f)" % (idx, n, v.x, v.y, v.z))
flush()
print("[ProbeDance] done")
