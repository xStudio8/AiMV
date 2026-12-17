# -*- coding: utf-8 -*-
"""标定 Blender→UE 映射并重建相机/灯光轨, 结果自带瞄准误差自检。

背景 (2026-11-13 实测): dance FBX 导入 UE 后, 角色骨骼空间与 Blender 空间的
映射不是管线写死的 rot270 (实测帧 0: UE def-pelvis 局部 (-0.0063,-1.7386,0.8767)
vs Blender 世界 (-0.0063,+1.7386,0.8754) → 映射为 (x,-y,z))。相机用错映射
会让瞄准点与角色实际位置差 60° (半 FOV 30°) → 角色出画 = 黑帧。

本脚本:
  1. 从 UE AnimSequence 逐帧求角色骨盆世界位置 (骨链合成, UE 真值);
  2. 与时间轴 character.path 最小二乘拟合仿射映射 A (Blender→UE) + 单位 scale;
  3. 用 A 重建相机 Transform 轨 (位置=A(Blender位置), 朝向=A的线性部分(Blender fwd/up)
     并做右手系修正) 与灯光轨;
  4. 回算每帧「相机→角色」与相机前向的夹角, 作为自检 (无需渲染)。

用法:
  UnrealEditor-Cmd.exe <proj> -run=pythonscript -script=<本脚本> -nullrhi -unattended -nopause
报告: Saved/MV/Log/<日期>/s09_camera/ChuyingCameraAim_result.txt
"""
import json
import math
import os
import sys
import time

import unreal

_HERE = os.path.dirname(os.path.abspath(__file__))
_SETUP = os.path.dirname(os.path.dirname(_HERE))
_ROOT = os.path.dirname(os.path.dirname(_SETUP))
if _SETUP not in sys.path:
    sys.path.insert(0, _SETUP)
from mv_log import report_path  # noqa: E402
from mv_paths import scene  # noqa: E402

SEQ = "/Game/MV/Sequences/最初的声音/MV_Master_Chuying"
TL = os.path.join(_ROOT, "Assets", "mv", "pro", "lib", "char", "SourMiku",
                   "mv_timeline.json")
MAP = os.environ.get("CHUYING_MAP") or scene("chuying")
CAM_LABEL = "CHUYING_Cam_Camera-相机动画"
LIGHT_LABEL = "CHUYING_Light_Spot-相机动画"
PELVIS = "def-pelvis"
KEY_STRIDE = 5
MAX_AIM_DEG = 25.0        # 半 FOV 30°, 留余量
MAX_RESID_CM = 30.0        # 映射拟合残差上限

LINES = []
FAILS = []
T0 = time.time()


def log(msg):
    LINES.append(str(msg))
    unreal.log("[CHUYINGAIM] %s" % msg)


def fail(msg):
    FAILS.append(msg)
    log("FAIL: %s" % msg)


def ok(msg):
    log("OK: %s" % msg)


def bone_chain(comp, bone):
    chain = [bone]
    cur = bone
    for _ in range(8):
        try:
            parent = comp.get_parent_bone(cur)
        except Exception:
            break
        if parent is None or str(parent) == str(cur):
            break
        chain.append(str(parent))
        cur = parent
    chain.reverse()
    return chain


def world_pos(anim, chain, frame):
    acc = None
    for name in chain:
        try:
            tf = unreal.AnimationLibrary.get_bone_pose_for_frame(
                anim, name, float(frame), False)
        except Exception:
            return None
        acc = tf if acc is None else acc.multiply(tf)
    if acc is None:
        return None
    v = acc.translation
    s = acc.scale3d
    return (float(v.x), float(v.y), float(v.z)), float(s.x)


def fit_affine(src, dst):
    """最小二乘拟合 dst = A·src + t (2D)。"""
    n = len(src)
    if n < 8:
        return None
    sxx = sum(p[0] * p[0] for p in src)
    sxy = sum(p[0] * p[1] for p in src)
    syy = sum(p[1] * p[1] for p in src)
    sx = sum(p[0] for p in src)
    sy = sum(p[1] for p in src)
    dx = sum(d[0] for d in dst)
    dy = sum(d[1] for d in dst)
    dxx = sum(p[0] * d[0] for p, d in zip(src, dst))
    dxy = sum(p[0] * d[1] for p, d in zip(src, dst))
    dyx = sum(p[1] * d[0] for p, d in zip(src, dst))
    dyy = sum(p[1] * d[1] for p, d in zip(src, dst))
    m = [[n, sx, sy], [sx, sxx, sxy], [sy, sxy, syy]]
    det = (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
           - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
           + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))
    if abs(det) < 1e-9:
        return None

    def solve(rhs):
        mm = [row[:] + [rhs[i]] for i, row in enumerate(m)]
        for c in range(3):
            piv = max(range(c, 3), key=lambda r: abs(mm[r][c]))
            if abs(mm[piv][c]) < 1e-12:
                return None
            mm[c], mm[piv] = mm[piv], mm[c]
            pv = mm[c][c]
            for j in range(c, 4):
                mm[c][j] /= pv
            for r in range(3):
                if r != c and mm[r][c]:
                    f = mm[r][c]
                    for j in range(c, 4):
                        mm[r][j] -= f * mm[c][j]
        return [mm[0][3], mm[1][3], mm[2][3]]

    cx = solve([dx, dxx, dyx])
    cy = solve([dy, dxy, dyy])
    if cx is None or cy is None:
        return None
    return (cx[1], cx[2], cy[1], cy[2], cx[0], cy[0])


def apply_affine(a, v):
    a11, a12, a21, a22, t1, t2 = a
    return (a11 * v[0] + a12 * v[1] + t1, a21 * v[0] + a22 * v[1] + t2)


def apply_linear(a, v, unit_scale):
    """方向向量用归一化后的线性部分映射 (Z 分量必须保留, 否则 up 轴退化)。"""
    a11, a12, a21, a22 = a[0], a[1], a[2], a[3]
    s = unit_scale if abs(unit_scale) > 1e-9 else 1.0
    return ((a11 * v[0] + a12 * v[1]) / s,
            (a21 * v[0] + a22 * v[1]) / s,
            float(v[2]))


def norm(v):
    n = math.sqrt(sum(x * x for x in v))
    return tuple(x / n for x in v) if n > 1e-9 else (0.0, 0.0, 0.0)


def dot(a, b):
    return sum(a[i] * b[i] for i in range(3))


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def sub(a, b):
    return tuple(a[i] - b[i] for i in range(3))


def main():
    log("=" * 64)
    if not os.path.isfile(TL):
        raise RuntimeError("缺少时间轴: %s" % TL)
    timeline = json.load(open(TL, encoding="utf-8"))
    path_keys = sorted((timeline.get("character") or {}).get("path") or [],
                       key=lambda k: k["frame"])
    cam_spec = next((c for c in timeline.get("cameras", [])
                     if c.get("name") == "Camera-相机动画"), None)
    if not path_keys or not cam_spec:
        raise RuntimeError("时间轴缺少 character.path 或 Camera-相机动画")
    cam_keys = sorted(cam_spec.get("keys") or [], key=lambda k: k["frame"])
    light_spec = next((l for l in timeline.get("lights", [])
                       if l.get("name") == "Spot-相机动画"), None)
    light_keys = sorted((light_spec or {}).get("keys") or [],
                        key=lambda k: k["frame"])

    seq = unreal.load_asset(SEQ)
    anim = None
    for b in unreal.MovieSceneSequenceExtensions.get_bindings(seq):
        for t in b.get_tracks():
            if isinstance(t, unreal.MovieSceneSkeletalAnimationTrack):
                for s in t.get_sections():
                    try:
                        a = s.get_editor_property("params").get_editor_property("animation")
                        if a:
                            anim = a
                    except Exception:
                        pass
    unreal.EditorLevelLibrary.load_level(MAP)
    comp = None
    for actor in unreal.EditorLevelLibrary.get_all_level_actors():
        for c in actor.get_components_by_class(unreal.SkeletalMeshComponent):
            comp = c
            break
        if comp:
            break
    if anim is None or comp is None:
        raise RuntimeError("缺少 AnimSequence 或 SkeletalMeshComponent")
    chain = bone_chain(comp, PELVIS)
    log("骨链: %s" % " -> ".join(chain))

    samples = []
    for k in path_keys:
        got = world_pos(anim, chain, int(k["frame"]))
        if not got:
            continue
        pos, scale = got
        samples.append((int(k["frame"]), k["loc"], pos, scale))
    log("采样 %d 帧 (UE 动画帧号 = 时间轴相对帧)" % len(samples))
    if len(samples) < 32:
        raise RuntimeError("可用采样不足")

    scale = samples[0][3]
    src = [(b[0], b[1]) for _, b, _, _ in samples]
    dst = [(p[0] * scale, p[1] * scale) for _, _, p, _ in samples]
    a = fit_affine(src, dst)
    if a is None:
        raise RuntimeError("映射拟合失败")
    resid = []
    for (sx, sy), (dx, dy) in zip(src, dst):
        px = a[0] * sx + a[1] * sy + a[4]
        py = a[2] * sx + a[3] * sy + a[5]
        resid.append(math.hypot(px - dx, py - dy))
    max_res = max(resid)
    log("A = [%.4f %.4f ; %.4f %.4f] t=(%.3f, %.3f) det=%.4f" %
        (a[0], a[1], a[2], a[3], a[4], a[5], a[0] * a[3] - a[1] * a[2]))
    log("映射残差 max=%.2f cm mean=%.2f cm" % (max_res, sum(resid) / len(resid)))
    if max_res > MAX_RESID_CM:
        fail("映射残差 %.2f cm 超过上限 %d (时间轴与 dance FBX 走位可能不同步)"
             % (max_res, MAX_RESID_CM))
        return

    ue_char = {f: (p[0] * scale, p[1] * scale, p[2] * scale)
               for f, _, p, _ in samples}

    def char_at(frame):
        if frame in ue_char:
            return ue_char[frame]
        best = min(samples, key=lambda s: abs(s[0] - frame))
        return (best[2][0] * scale, best[2][1] * scale, best[2][2] * scale)

    rebuilt = 0
    aim_angles = []
    for b in unreal.MovieSceneSequenceExtensions.get_bindings(seq):
        label = b.get_name()
        if label not in (CAM_LABEL, LIGHT_LABEL):
            continue
        spec = cam_keys if label == CAM_LABEL else light_keys
        if not spec:
            continue
        for t in b.get_tracks():
            if not isinstance(t, unreal.MovieScene3DTransformTrack):
                continue
            for sec in list(unreal.MovieSceneTrackExtensions.get_sections(t)):
                try:
                    unreal.MovieSceneTrackExtensions.remove_section(t, sec)
                except Exception:
                    pass
            sec = unreal.MovieSceneTrackExtensions.add_section(t)
            if sec is None:
                fail("%s: 无法新建 section" % label)
                continue
            unreal.MovieSceneSectionExtensions.set_range(sec, 0, spec[-1]["frame"])
            try:
                chans = list(sec.get_channels_by_type(
                    unreal.MovieSceneScriptingDoubleChannel))
            except Exception:
                chans = list(sec.get_channels())
            if len(chans) < 6:
                fail("%s: 通道不足 (%d)" % (label, len(chans)))
                continue
            sampled = spec[::KEY_STRIDE]
            if sampled[-1] is not spec[-1]:
                sampled.append(spec[-1])
            for k in sampled:
                f = int(k["frame"])
                fr = unreal.FrameNumber(f)
                loc = apply_affine(a, k["loc"])
                loc = (loc[0], loc[1], k["loc"][2] * scale)
                fwd_b = k.get("forward") or [0.0, 1.0, 0.0]
                up_b = k.get("up") or [0.0, 0.0, 1.0]
                # 朝向 = Blender forward 经线性映射 (Z 保留); up 同映射后正交化并做手性修正
                x = norm(apply_linear(a, fwd_b, scale))
                z = apply_linear(a, up_b, scale)
                z = tuple(z[i] - dot(z, x) * x[i] for i in range(3))
                z = norm(z)
                if z[2] < 0:
                    z = tuple(-v for v in z)
                if label == CAM_LABEL:
                    rot = unreal.MathLibrary.make_rot_from_xz(
                        unreal.Vector(*x), unreal.Vector(*z))
                    rp = math.radians(rot.pitch)
                    ry = math.radians(rot.yaw)
                    aim_angles.append(math.degrees(math.acos(
                        max(-1.0, min(1.0, dot(norm(
                            (math.cos(rp) * math.cos(ry),
                             math.cos(rp) * math.sin(ry),
                             math.sin(rp))), x))))))
                for i in range(3):
                    chans[i].add_key(fr, float(loc[i]))
                rot = unreal.MathLibrary.make_rot_from_xz(
                    unreal.Vector(*x), unreal.Vector(*z))
                for i, v in enumerate((rot.roll, rot.pitch, rot.yaw)):
                    chans[3 + i].add_key(fr, float(v))
                rebuilt += 1
    ok("重建键 %d 个" % rebuilt)

    if aim_angles:
        worst = max(aim_angles)
        avg = sum(aim_angles) / len(aim_angles)
        log("瞄准误差 max=%.2f deg mean=%.2f deg (半 FOV 30°)" % (worst, avg))
        if worst > MAX_AIM_DEG:
            fail("瞄准误差 %.2f deg 超上限 %d, 相机仍可能丢角色" % (worst, MAX_AIM_DEG))
        else:
            ok("瞄准误差在安全范围内")

    if not unreal.EditorAssetLibrary.save_asset(SEQ, only_if_is_dirty=False):
        fail("保存主序列失败")
    else:
        ok("已保存 %s" % SEQ)


def run():
    """执行标定重建并返回摘要 (供同进程调用方使用)。

    模块级原本直接执行 main() + sys.exit(1) —— 被 import 时会把宿主 UE 进程
    一起杀掉, 故改为显式入口: 命令行走 cli(), 同进程走 run()。
    """
    global T0
    T0 = time.time()
    LINES[:] = []
    FAILS[:] = []
    try:
        main()
    except Exception as e:
        import traceback
        fail("FATAL: %r" % e)
        LINES.append(traceback.format_exc())
    return {"ok": not FAILS, "fails": list(FAILS),
            "log": "\n".join(LINES)}


def cli():
    run()
    log("-" * 64)
    log("TOTAL=%s FAIL=%d elapsed=%.1fs" %
        ("PASS" if not FAILS else "FAIL", len(FAILS), time.time() - T0))
    for f in FAILS:
        log("  - %s" % f)
    out = report_path("ChuyingCameraAim_result.txt")
    with open(out, "w", encoding="utf-8") as fp:
        fp.write("\n".join(LINES) + "\n")
    unreal.log("[CHUYINGAIM] report -> %s" % out)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(cli())
