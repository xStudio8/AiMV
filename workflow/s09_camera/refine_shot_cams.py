# -*- coding: utf-8 -*-
r"""段内机位精调：切镜点吸附 171.86 BPM 节拍 + 机位朝向校验（subprocess 段隔离）。

数据源：
  beat_plan.json 的 beats[].frame（516 拍真实帧位，10.47 帧/拍@30fps）
  shots_breakdown.json 的 cuts[].frame（当前均分切镜点）
策略：
  ① 每段 cuts[].frame 吸附到最近拍帧——差 <8 帧内吸附，超差保留原帧并 WARN；
  ② 同步更新段工程 timeline marker（marker 名=机位名）与 shots_breakdown
    的 cuts 帧号（json 回写）；
  ③ 段内相机朝向角色 bbox 中心——偏差 >30° 修正 rotation_look_at
    （只调朝向，不做运镜 K 帧）；
  ④ 缓入缓出：机位既有 K 帧插值统一 BEZIER/AUTO 手柄（不新增 K 帧）。
坑位全套：subprocess 每段独立进程内存隔离；模块级函数内 import bpy；
timeline marker；备份 .bak_cams 幂等。
用法（blender 内单段）：--python refine_shot_cams.py -- --shot <i>
主循环（系统 python）：python refine_shot_cams.py
输出：[RC] <sid> snaps=N warns=W lookfix=K ；主循环 [RC] SUMMARY built=N
"""
import json
import os
import shutil
import subprocess
import sys

# <工程根>（本文件在 workflow/s09_camera/ 下，上溯 2 级到 Scripts/MV）
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
try:
    _MV_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if _MV_ROOT not in sys.path:
        sys.path.insert(0, _MV_ROOT)
    from contract.paths import BLENDER_CMD as _BLENDER_CMD
except Exception:
    _BLENDER_CMD = os.environ.get("MV_BLENDER", "")

BD = r"D:\Assets\mv\pro\shots\shots_breakdown.json"
SHOTS = r"D:\Assets\mv\pro\shots"
BEATS = r"D:\Assets\mv\workflow\04_Anim\beat_plan.json"
BLENDER = os.environ.get("MV_BLENDER") or _BLENDER_CMD
SNAP_TOL = 8  # 帧：差 <8 才吸附
LOOK_TOL_DEG = 30.0


def log(m):
    print("[RC] %s" % m, flush=True)


def load_beat_frames():
    return [b["frame"] for b in json.load(open(BEATS, encoding="utf-8"))["beats"]]


def refine_shot(shot, beat_frames, bd_data):
    """单段处理：返回 (snaps, warns, lookfix) 或 None（失败）。

    吸附结果同步：段工程 timeline marker + shots_breakdown.json 的 cuts 帧号。
    """
    import bpy
    import math
    from mathutils import Vector

    sid = shot["shot_id"]
    fp = os.path.join(SHOTS, sid, sid + ".blend")
    if not os.path.isfile(fp):
        log("%s FAIL 段工程不存在" % sid)
        return None
    bak = fp + ".bak_cams"
    if not os.path.exists(bak):
        shutil.copy2(fp, bak)
    bpy.ops.wm.open_mainfile(filepath=fp)
    sc = bpy.context.scene

    snaps = warns = lookfix = 0
    # look_at 目标：角色 Body bbox 中心
    body = next((o for o in sc.objects
                 if o.type == "MESH" and "Body" in o.name), None)
    target = None
    if body:
        pts = [body.matrix_world @ Vector(c) for c in body.bound_box]
        target = Vector((sum(p.x for p in pts) / 8,
                         sum(p.y for p in pts) / 8,
                         sum(p.z for p in pts) / 8))

    # ① 切镜点吸附（先算全部新帧，marker 与 json 用同一结果）
    new_frames = []
    for cut in shot["cuts"]:
        f = cut["frame"]
        nf = min(beat_frames, key=lambda b: abs(b - f))
        d = abs(nf - f)
        if d < SNAP_TOL and nf != f:
            snaps += 1
            new_frames.append(nf)
        else:
            if d >= SNAP_TOL:
                log("%s WARN cut%d frame=%d 最近拍 %d 差 %d>=%d 保留原帧"
                    % (sid, cut["cut"], f, nf, d, SNAP_TOL))
                warns += 1
            new_frames.append(f)

    # ② marker 帧（marker 名=机位名，缺则补建）
    cams = {o.name: o for o in sc.objects if o.type == "CAMERA"}
    for cut, nf in zip(shot["cuts"], new_frames):
        cam = cut["camera"]
        mk = next((m for m in sc.timeline_markers if m.name == cam), None)
        if mk:
            mk.frame = nf
        else:
            sc.timeline_markers.new(name=cam, frame=nf)

    # ③④ 机位：缓入缓出插值 + 朝向校验
    for cut, nf in zip(shot["cuts"], new_frames):
        co = cams.get(cut["camera"])
        if not co:
            log("%s WARN 相机 %s 不在段工程" % (sid, cut["camera"]))
            warns += 1
            continue
        # 缓入缓出：既有 K 帧统一 BEZIER + AUTO 手柄（不新增 K 帧）
        ad = co.animation_data
        if ad and ad.action:
            # P1-6：5.2+ Action 分层 API——action.fcurves 不存在，
            #须经 layers[].strips[].channelbags[].fcurves 遍历
            for layer in ad.action.layers:
                for strip in layer.strips:
                    for cb in strip.channelbags:
                        for fc in cb.fcurves:
                            for kp in fc.keyframe_points:
                                kp.interpolation = 'BEZIER'
                                kp.handle_left_type = 'AUTO'
                                kp.handle_right_type = 'AUTO'
        # 朝向校验（无角色目标则跳过）
        if target is None:
            continue
        sc.frame_set(nf)
        bpy.context.view_layer.update()
        d = (target - co.matrix_world.translation).normalized()
        fwd = co.matrix_world.to_quaternion() @ Vector((0, 0, -1))
        ang = math.degrees(fwd.angle(d))
        if ang > LOOK_TOL_DEG:
            q = d.to_track_quat('-Z', 'Y')
            co.rotation_euler = q.to_euler()
            lookfix += 1

    bpy.ops.wm.save_as_mainfile(filepath=fp, compress=True)

    # ② json 回写（cuts 帧变化才写，缩小落盘窗口）
    if new_frames != [c["frame"] for c in shot["cuts"]]:
        for cut, nf in zip(shot["cuts"], new_frames):
            cut["frame"] = nf
        with open(BD, "w", encoding="utf-8") as f:
            json.dump(bd_data, f, ensure_ascii=False, indent=2)

    log("%s snaps=%d warns=%d lookfix=%d" % (sid, snaps, warns, lookfix))
    return (snaps, warns, lookfix)


def main():
    beat_frames = load_beat_frames()
    # 坑：bpy 只在 blender 内有——单段模式才碰工程文件
    if "--shot" in sys.argv:
        i = int(sys.argv[sys.argv.index("--shot") + 1])
        bd_data = json.load(open(BD, encoding="utf-8"))
        refine_shot(bd_data["shots"][i], beat_frames, bd_data)
        log("SUMMARY built=1")
        return
    # 主循环：subprocess 每段独立进程（内存隔离防 OOM）
    bd_data = json.load(open(BD, encoding="utf-8"))
    beat_frames = [b["frame"] for b in json.load(
        open(os.path.join(os.path.dirname(BD), "..", "04_Anim",
                          "beat_plan.json"),
             encoding="utf-8"))["beats"]]
    # 终局修复：cuts 帧强制 clamp 到段范围（旧边界值越界清零）
    for shot in bd_data["shots"]:
        for c in shot["cuts"]:
            c["frame"] = max(shot["frame_start"],
                             min(shot["frame_end"], c["frame"]))
    with open(BD, "w", encoding="utf-8") as f:
        json.dump(bd_data, f, ensure_ascii=False, indent=2)
    total = ok = 0
    for i in range(len(bd_data["shots"])):
        r = subprocess.run([BLENDER, "-b", "-noaudio", "--factory-startup",
                            "--python", os.path.abspath(__file__),
                            "--", "--shot", str(i)],
                           capture_output=True, text=True)
        out = (r.stdout or "") + (r.stderr or "")
        for line in out.splitlines():
            if line.startswith("[RC]") and ("FAIL" in line
                                            or "snaps=" in line):
                print(line, flush=True)
        if r.returncode == 0 and "snaps=" in out:
            ok += 1
        total += 1
    log("SUMMARY built=%d/%d" % (ok, total))


main()
