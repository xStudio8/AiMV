# -*- coding: utf-8 -*-
r"""Set 摆场精调（规范阶段：场景搭建）——环境与角色对位/尺度归一。
（原 blender/pipeline/layout.py）

blender5.3 -b --factory-startup --python workflow/s05_set/dcc_layout.py -- --shot <i>
主循环：python workflow/s05_set/dcc_layout.py（subprocess 段隔离）
"""
import os
import sys

import bpy

_HERE = os.path.dirname(os.path.abspath(__file__))
_MV_ROOT = _HERE
for _ in range(4):
    if os.path.isfile(os.path.join(_MV_ROOT, "mv_dcc_core.py")):
        break
    _MV_ROOT = os.path.dirname(_MV_ROOT)
if _MV_ROOT not in sys.path:
    sys.path.insert(0, _MV_ROOT)
import mv_dcc_core as core  # noqa: E402

SHOTS = core.SHOTS


def layout_shot(shot):
    import mathutils
    mw = mathutils.Vector
    sid = shot["shot_id"]
    fp = os.path.join(SHOTS, sid, sid + ".blend")
    if not os.path.isfile(fp):
        core.log("SET2", "%s FAIL 段工程不存在" % sid)
        return None
    core.backup_bak(fp, "set")
    bpy.ops.wm.open_mainfile(filepath=fp)
    sc = bpy.context.scene
    body = next((o for o in sc.objects if o.type == "MESH"
                 and "CH_SK" in o.name and "Body" in o.name), None)
    if body is None:
        core.log("SET2", "%s FAIL 无 Body" % sid)
        return None
    pts = [body.matrix_world @ mw(c) for c in body.bound_box]
    ground = min(p.z for p in pts)
    h = max(max(p.z for p in pts) - ground, 0.1)
    cx = (min(p.x for p in pts) + max(p.x for p in pts)) / 2
    cy = (min(p.y for p in pts) + max(p.y for p in pts)) / 2
    env = [o for o in sc.objects if o.type == "MESH"
           and "CH_SK" not in o.name
           and o.name.split(".")[0] not in ("Body", "Face")  # 排除双角色
           and o.data and len(o.data.vertices)]
    fixed = moved = scaled = 0
    for o in env:
        e = [o.matrix_world @ mw(c) for c in o.bound_box]
        ex0 = min(p.x for p in e)
        ex1 = max(p.x for p in e)
        ey0 = min(p.y for p in e)
        ey1 = max(p.y for p in e)
        ez0 = min(p.z for p in e)
        ez1 = max(p.z for p in e)
        size = max(ex1 - ex0, ey1 - ey0, ez1 - ez0)
        if size > h * 20:  # 巨物缩小
            k = h * 5 / size
            o.scale = (o.scale[0] * k, o.scale[1] * k, o.scale[2] * k)
            bpy.context.view_layer.update()
            scaled += 1
        # 脚下障碍移除（含角色中心且顶面低于腰部）
        if (ex0 <= cx <= ex1 and ey0 <= cy <= ey1
                and ez1 < ground + h * 0.5 and size > h * 0.3):
            o.location.x += ex1 - ex0 + h * 2
            moved += 1
        if abs(ez0 - ground) > h * 0.05:  # 穿地/悬空对齐
            o.location.z += ground - ez0
            fixed += 1
    bpy.ops.wm.save_as_mainfile(filepath=fp, compress=True)
    core.log("SET2", "%s fixed=%d moved=%d scaled=%d"
             % (sid, fixed, moved, scaled))
    return True


def _args(argv=None):
    if argv is None:
        args = list(sys.argv)
        return args[args.index("--") + 1:] if "--" in args else []
    args = list(argv)
    return args[args.index("--") + 1:] if "--" in args else args


def _load_plan():
    if not os.path.isfile(core.BD):
        core.log("SET2", "FAIL plan 不存在: %s" % core.BD)
        return None
    try:
        plan = core.load_plan()
    except Exception as e:
        core.log("SET2", "FAIL load_plan: %r" % e)
        return None
    if not isinstance(plan, dict) or not plan.get("shots"):
        core.log("SET2", "FAIL plan 无 shots: %s" % core.BD)
        return None
    return plan


def main(argv=None):
    args = _args(argv)
    plan = _load_plan()
    if plan is None:
        return 1
    shots = plan["shots"]
    if "--shot" in args:
        k = args.index("--shot")
        if k + 1 >= len(args):
            core.log("SET2", "FAIL --shot 缺少索引")
            return 1
        try:
            idx = int(args[k + 1])
        except ValueError:
            core.log("SET2", "FAIL --shot 非整数: %s" % args[k + 1])
            return 1
        if not 0 <= idx < len(shots):
            core.log("SET2", "FAIL --shot 越界: %d (0..%d)"
                     % (idx, len(shots) - 1))
            return 1
        idxs = [idx]
    else:
        idxs = list(range(len(shots)))
    failed = []
    for i in idxs:
        try:
            ok = layout_shot(shots[i])
        except Exception as e:
            core.log("SET2", "SHOT %d FAIL %r" % (i, e))
            ok = False
        if not ok:
            failed.append(i)
    core.log("SET2", "SUMMARY shots=%d failed=%d"
             % (len(idxs), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
