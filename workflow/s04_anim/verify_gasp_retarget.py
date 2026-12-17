# -*- coding: utf-8 -*-
"""验证 v2: 逐动画检查骨架绑定 + 时长 + 骨轨(多 API 尝试), 结果写 _verify_gasp_out.txt"""
import io
import unreal

# 目录重组: 自举上级目录进 sys.path (mv_log/mv_common 仍在 MV 根)
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))))


from mv_log import report_path
OUT = report_path("_verify_gasp_out.txt")
L = []


def p(m):
    L.append(str(m))


ROOT = "/Game/Characters/Motions/Retargeted_GASP"

files = unreal.EditorAssetLibrary.list_assets(ROOT, True, False)
if not files:
    p("total: 0 (目录不存在或为空)")
    with io.open(OUT, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L))
    raise SystemExit(1)
p("total: %d" % len(files))
# 先对一个动画做 API 侦察
probe = unreal.load_asset(sorted(files)[0])
if probe:
    p("methods: %s" % [m for m in dir(probe) if any(k in m.lower() for k in ("bone", "track", "frame", "length", "play"))])
    for attr in ("sequence_length", "rate_scale", "number_of_frames", "raw_animation_data"):
        try:
            p("%s = %r" % (attr, probe.get_editor_property(attr)))
        except Exception as e:
            p("%s fail: %s" % (attr, e))
    for m in ("get_play_length", "get_bone_track_names", "get_number_of_frames"):
        try:
            r = getattr(probe, m)()
            p("%s() -> %r" % (m, r if m != "get_bone_track_names" else len(r)))
        except Exception as e:
            p("%s fail: %s" % (m, e))

def motion_check(a):
    """抽查产物是否真的有骨骼运动; 返回 (轨道数, 有运动轨道数)。

    移植自 retarget_to_fbx_model.motion_check: 对每条骨轨在动画时长的
    10%/30%/60%/90% 处采样 (短动画也能取满 4 个点), 与首个采样点比较,
    任一分量差 > 0.001 即视为有运动。全部轨道静止 = 静止陷阱产物。
    """
    al = unreal.AnimationLibrary
    try:
        dur = float(a.get_editor_property("sequence_length"))
    except Exception:
        dur = 0.0
    if dur <= 0.0:
        return 0, 0
    # 采样时刻用时长比例, 各点夹紧到 [0, dur] 避免浮点越界
    times = tuple(min(f * dur, dur) for f in (0.1, 0.3, 0.6, 0.9))
    names = list(al.get_animation_track_names(a))
    moving = 0
    for n in names:
        vals = []
        for t in times:
            try:
                tr = al.get_bone_pose_for_time(a, n, t, False)
                r = tr.get_editor_property("rotation")
                v = tr.get_editor_property("translation")
                vals.append((r.x, r.y, r.z, r.w, v.x, v.y, v.z))
            except Exception:
                break
        if len(vals) == 4 and max(
                max(abs(x[k] - vals[0][k]) for k in range(7)) for x in vals[1:]) > 0.001:
            moving += 1
    return len(names), moving


ok, bad = 0, 0
still = 0  # 静止动画 (moving==0) 计数, 单独列出便于定位
for f in sorted(files):
    obj = unreal.load_asset(f)
    if obj is None:
        p("[BAD] load fail: %s" % f)
        bad += 1
        continue
    skel = obj.get_editor_property("skeleton")
    sp = skel.get_path_name() if skel else ""
    try:
        seq_len = obj.get_editor_property("sequence_length")
    except Exception:
        seq_len = -1
    nt = -1
    for m in ("get_bone_track_names",):
        try:
            nt = len(getattr(obj, m)())
            break
        except Exception:
            continue
    # 静止陷阱判定: moving==0 即 bad (骨架绑定正确也可能是全静止)
    try:
        nt2, mv = motion_check(obj)
    except Exception as e:
        nt2, mv = -1, -1
        p("[warn] motion_check fail: %s | %s" % (f, e))
    good = "MMD_Standard" in sp and seq_len > 0 and mv > 0
    p("[%s] %s | skel=%s | seq_len=%s | tracks=%s | moving=%s" % (
        "OK " if good else "BAD", f.rsplit("/", 1)[-1].split(".")[0],
        sp.rsplit("/", 1)[-1] if sp else "None", seq_len, nt, mv))
    if good:
        ok += 1
    else:
        bad += 1
        if mv == 0:
            still += 1
    # 大目录分批 GC 防环境 OOM
    if (ok + bad) % 50 == 0:
        try:
            unreal.SystemLibrary.collect_garbage()
        except Exception:
            pass

p("detail: still(静止/moving=0)=%d" % still)
p("RESULT: ok=%d bad=%d" % (ok, bad))
with io.open(OUT, "w", encoding="utf-8") as fh:
    fh.write("\n".join(L))
if bad > 0:
    raise SystemExit(1)
