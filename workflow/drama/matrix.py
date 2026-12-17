# -*- coding: utf-8 -*-
"""短剧矩阵验收（Blender 无头）：D1~D6 六视图机判 master。

对标参考项目 stages/matrix.py（S1~S6），drama 侧差异：
  S5_MusicTiming → D3_Voice（对白轨覆盖率）；S2 → D2_RigPerf（逐镜表演）。
任何视图 FAIL → 退出码 1；--fix 把交付规格幂等写回（D1 断链只报不修）。

用法:
  blender -b <master.blend> -noaudio --python drama/matrix.py [-- --fix]
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import bpy  # noqa: E402

import common  # noqa: E402

MATRIX_STAGES = ("D1_Assembly", "D2_RigPerf", "D3_Voice",
                 "D4_Light", "D5_Render", "D6_Delivery")

do_fix = False


def log(m):
    print("[DSTEP] %s" % m, flush=True)


# ---------------------------------------------------------------- D1 装配
def check_assembly(levels):
    missing = []
    fp = bpy.data.filepath
    for coll, kind in ((bpy.data.libraries, "lib"),
                       (bpy.data.images, "img"),
                       (bpy.data.cache_files, "abc"),
                       (bpy.data.sounds, "snd")):
        for item in coll:
            p = getattr(item, "filepath", "")
            packed = getattr(item, "packed_file", None)
            if not p or (p.startswith("//") and packed):
                continue
            ap = common.abspath_in_blend(p, library=getattr(item, "library", None))
            if ap and not os.path.isfile(ap):
                missing.append("%s:%s" % (kind, os.path.basename(ap)))
    if missing:
        levels.append(("D1_missing", "FAIL", "%d 断链: %s" % (
            len(missing), ", ".join(missing[:5]))))
    else:
        levels.append(("D1_missing", "PASS", "库/贴图/缓存/音频无断链"))
    return missing


# ---------------------------------------------------------------- D2 表演
def check_rig_perf(levels):
    armatures = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    actions = [a for a in bpy.data.actions if a.frames and a.frames[-1] > a.frames[0]]
    levels.append(("D2_armature", "PASS" if armatures else "WARN",
                   "%d 骨架" % len(armatures)))
    levels.append(("D2_actions", "PASS" if actions else "WARN",
                   "%d 动作（无骨架短剧允许 INFO 级空表）" % len(actions)))


# ---------------------------------------------------------------- D3 对白
def check_voice(levels):
    sc = bpy.context.scene
    cov, spans = common.strip_union_coverage(sc)
    if cov is None:
        levels.append(("D3_coverage", "WARN", "无 sequence_editor（尚未装配对白）"))
        return
    level = common.coverage_level(cov)
    levels.append(("D3_coverage", level,
                   "对白并集覆盖率 %.1f%% (%d 段)" % (cov * 100, len(spans))))


# ---------------------------------------------------------------- D4 灯光
def check_light(levels):
    sc = bpy.context.scene
    lights = [o for o in bpy.data.objects if o.type == "LIGHT"]
    levels.append(("D4_lights", "PASS" if lights else "WARN", "%d 盏" % len(lights)))
    world = sc.world
    levels.append(("D4_world", "PASS" if world and world.use_nodes else "WARN",
                   "World 节点" if world else "无 World（黑底设计可接受）"))


# ---------------------------------------------------------------- D5 渲染
def check_render(levels):
    from config.spec import SPEC
    sc = bpy.context.scene
    r = sc.render
    ok_fmt = (r.image_settings.file_format == SPEC["file_format"]
              and r.image_settings.color_mode == SPEC["color_mode"])
    levels.append(("D5_output", "PASS" if ok_fmt else "FAIL",
                   "%s %s" % (r.image_settings.file_format,
                              r.image_settings.color_mode)))
    levels.append(("D5_res", "PASS" if (r.resolution_x, r.resolution_y) ==
                   tuple(SPEC["res"][:2]) else "FAIL",
                   "%dx%d" % (r.resolution_x, r.resolution_y)))


# ---------------------------------------------------------------- D6 交付
def check_delivery(levels):
    sc = bpy.context.scene
    out = common.spec_check_scene(sc)
    levels.extend(("D6_" + n, lv, d) for n, lv, d in out)
    if do_fix:
        changes = common.apply_spec(sc)
        levels.append(("D6_fix", "PASS", "幂等写回 %d 项" % len(changes or {})))
        out2 = common.revalidate(common.spec_check_scene, [sc], prefix="D6_recheck")
        levels.extend(("D6_" + n, lv, d) for n, lv, d in out2)


def main():
    global do_fix
    argv = common.argv_after_dashdash()
    do_fix = "--fix" in argv
    levels = []
    check_assembly(levels)
    check_rig_perf(levels)
    check_voice(levels)
    check_light(levels)
    check_render(levels)
    check_delivery(levels)
    for stage in MATRIX_STAGES:
        log("stage=%s" % stage)
    common.finish("matrix", levels, {"mode": "matrix", "fix": do_fix},
                  suffix="matrix")


if __name__ == "__main__":
    main()
