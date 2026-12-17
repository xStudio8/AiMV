# -*- coding: utf-8 -*-
"""把《最初的声音》Blender MV 的镜头/灯光/音频时间轴导出成 JSON 契约。

与 export_chuying_fbx.py 配套: 那个脚本搬「模型 + 舞蹈」, 这个脚本搬
「谁在什么时候用哪台相机、灯怎么打、音乐从哪里起」。UE 侧由
Scripts/MV/chuying/import_chuying_mv.py 消费 mv_timeline.json。

产物: Assets/mv/pro/lib/char/SourMiku/mv_timeline.json
报告: Saved/MV/Log/<YYYYMMDD>/ChuyingTimelineExport_result.txt

运行 (先关 GUI Blender):
  blender.exe -b "Assets/mv/mv_最初的声音_SourMiku.blend" ^
    --python "Scripts/MV/workflow/s02_model/adapters/chuying/export_chuying_timeline.py" -- [--sample-step 15] [--dry-run]
  (源工程由 run_chuying_pipeline.ps1 的 Resolve-MVSourceBlend 解析, 不写死)

设计要点:
  * 相机/灯光带 Child Of / Copy Location 约束, 必须取 depsgraph 求值后的
    matrix_world, 不能读原始 matrix_basis。
  * 全曲 5457 帧逐帧求值太慢, 只采样: 相关 FCurve 的关键帧 + 均匀降采样
    + 起止帧 + 镜头切换点, 并设上限 MAX_KEYS。
  * 坐标仍是 Blender 世界坐标(米, Z-up); 轴换算统一放到 UE 侧做, 便于
    用 CHUYING_AXIS 环境变量校准, 不用反复回 Blender 导数据。
   * 音频优先用渲染时生成的 mixdown (已含 VSE 的两段与中间 1.5s 空档),
     UE 里挂一条整曲音轨即可, 不必自己拼 gap。
   * 角色走位: Blender 里骨架物体本身不动, 位移由 DEF-Pelvis 等 deform 骨携带;
     UE 侧 root motion/骨平移不生效, 所以逐帧采样 DEF-Pelvis 相对 bind 的位移
     (character.path), 由 UE 导入脚本建成角色 transform 轨 (与相机同模式),
     保证角色走位与 Blender 源一致。
"""
import argparse
import json
import os
import sys
import time
import wave

import bpy

_HERE = os.path.dirname(os.path.abspath(__file__))          # .../Scripts/MV/workflow/s02_model/adapters/chuying
_SETUP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(_HERE))))                              # .../Scripts/MV
_ROOT = os.path.dirname(_SETUP)             # .../VirtualStudio
DEFAULT_OUT = os.path.join(_ROOT, "Assets", "mv", "pro", "lib", "char", "SourMiku")
BLEND_DIR = os.path.join(_ROOT, "Assets", "mv", "pro")
MIXDOWN_WAV = os.path.join(BLEND_DIR, "render", "最初的声音_audio.wav")
SOURCE_WAV = os.path.join(_ROOT, "Assets", "mv", "music", "pv_810.wav")
ACTION_NAME = "最初的声音"
ARM_NAME = "SourMiku_Rigging"
BODY_NAME = "Body"
PELVIS_BONE = "DEF-Pelvis"   # 位移载体: 导出 FBX 的根侧 deform 骨
MAX_KEYS = 1400
LOG_LINES = []


def log(msg):
    LOG_LINES.append(str(msg))
    print("[MVTIME] %s" % msg)


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--outdir", default=DEFAULT_OUT)
    p.add_argument("--sample-step", type=int, default=15,
                   help="FCurve 抽不到关键帧时的均匀采样步长(帧)")
    p.add_argument("--max-keys", type=int, default=MAX_KEYS)
    p.add_argument("--dry-run", action="store_true")
    return p.parse_args(argv)


def fcurves_of(action):
    """兼容 Blender 5.2 layered Action 与旧版 fcurves。"""
    out = []
    try:
        for layer in action.layers:
            for strip in layer.strips:
                for cb in strip.channelbags:
                    ident = cb.slot.identifier if cb.slot else ""
                    for fc in cb.fcurves:
                        out.append((ident, fc))
    except Exception:
        pass
    if not out:
        try:
            for fc in action.fcurves:
                out.append(("", fc))
        except Exception:
            pass
    return out


def slot_identifiers(obj):
    ad = getattr(obj, "animation_data", None)
    if not ad:
        return set()
    ids = set()
    try:
        if ad.action_slot:
            ids.add(ad.action_slot.identifier)
    except Exception:
        pass
    # 某些对象用 NLA / driver, 兜底按对象类型前缀猜 slot 名
    ids.add("OB" + obj.name)
    return ids


def key_frames(objects, scene, step, max_keys):
    """收集相机/灯光/角色相关 FCurve 关键帧, 再补均匀采样与首尾帧。"""
    frames = set()
    all_fc = []
    act = bpy.data.actions.get(ACTION_NAME)
    if act:
        all_fc = fcurves_of(act)
    wanted = set()
    for o in objects:
        wanted |= slot_identifiers(o)
    n_fc = 0
    for ident, fc in all_fc:
        if ident and ident not in wanted:
            continue
        n_fc += 1
        try:
            for kp in fc.keyframe_points:
                f = int(round(kp.co.x))
                if scene.frame_start <= f <= scene.frame_end:
                    frames.add(f)
        except Exception:
            pass
    log("action fcurves matched=%d / total=%d, key frames=%d" %
        (n_fc, len(all_fc), len(frames)))
    # 均匀采样兜底(约束驱动的运镜可能没有 FCurve 关键帧)
    frames.update(range(scene.frame_start, scene.frame_end + 1, max(1, step)))
    frames.add(scene.frame_start)
    frames.add(scene.frame_end)
    # timeline marker 绑定相机 = 硬切点, 切点前后各取一帧
    for m in scene.timeline_markers:
        for f in (m.frame - 1, m.frame, m.frame + 1):
            if scene.frame_start <= f <= scene.frame_end:
                frames.add(f)
    ordered = sorted(frames)
    if len(ordered) > max_keys:
        keep = {ordered[0], ordered[-1]}
        stride = float(len(ordered) - 1) / (max_keys - 2)
        for i in range(max_keys - 2):
            keep.add(ordered[int(round(i * stride))])
        for m in scene.timeline_markers:
            if scene.frame_start <= m.frame <= scene.frame_end:
                keep.add(m.frame)
        ordered = sorted(keep)
    log("sample frames=%d (step=%d, cap=%d)" % (len(ordered), step, max_keys))
    return ordered


def vec(v):
    return [round(float(v[0]), 6), round(float(v[1]), 6), round(float(v[2]), 6)]


def camera_static(obj):
    d = obj.data
    info = {
        "name": obj.name,
        "blender_type": "CAMERA",
        "hide_render": bool(obj.hide_render),
        "is_active": bpy.context.scene.camera == obj,
        "lens_mm": float(d.lens),
        "sensor_width": float(d.sensor_width),
        "sensor_fit": str(d.sensor_fit),
        "shift_x": float(d.shift_x), "shift_y": float(d.shift_y),
        "clip_start": float(d.clip_start), "clip_end": float(d.clip_end),
        "constraints": [c.type for c in obj.constraints],
    }
    try:
        info["dof"] = {
            "use_dof": bool(d.dof.use_dof),
            "focus_distance": float(d.dof.focus_distance),
            "aperture_fstop": float(d.dof.aperture_fstop),
        }
    except Exception:
        info["dof"] = None
    return info


def light_static(obj):
    d = obj.data
    return {
        "name": obj.name,
        "blender_type": d.type,
        "hide_render": bool(obj.hide_render),
        "energy": float(d.energy),
        "color": vec(d.color),
        "spot_size_deg": float(d.spot_size * 180.0 / 3.141592653589793) if d.type == "SPOT" else None,
        "spot_blend": float(d.spot_blend) if d.type == "SPOT" else None,
        "shadow_soft_size": float(getattr(d, "shadow_soft_size", 0.0)),
        "use_shadow": bool(getattr(d, "use_shadow", True)),
        "constraints": [c.type for c in obj.constraints],
    }


def wav_info(path):
    if not os.path.isfile(path):
        return None
    try:
        with wave.open(path, "rb") as w:
            sec = w.getnframes() / float(w.getframerate())
            return {"path": path, "exists": True,
                    "duration_sec": round(sec, 3), "rate": w.getframerate(),
                    "channels": w.getnchannels(), "size_mb": round(os.path.getsize(path) / 1048576.0, 2)}
    except Exception as e:
        return {"path": path, "exists": True, "error": repr(e)}


def vse_strips(scene):
    se = scene.sequence_editor
    out = []
    if not se:
        return out
    strips = None
    for attr in ("strips", "sequences", "strips_all", "sequences_all"):
        try:
            strips = list(getattr(se, attr))
            break
        except Exception:
            continue
    for x in strips or []:
        item = {"name": x.name, "type": x.type,
                "frame_start": int(getattr(x, "frame_start", 0)),
                "frame_final_start": int(x.frame_final_start),
                "frame_final_end": int(x.frame_final_end)}
        snd = getattr(x, "sound", None)
        if snd:
            item["sound"] = {"filepath": snd.filepath,
                             "abs": bpy.path.abspath(snd.filepath),
                             "exists": os.path.isfile(bpy.path.abspath(snd.filepath))}
        for k in ("frame_offset_start", "frame_offset_end", "volume", "pitch"):
            if hasattr(x, k):
                try:
                    item[k] = float(getattr(x, k))
                except Exception:
                    pass
        out.append(item)
    return out


def character_rest(arm):
    """DEF-Pelvis 在 bind 姿势下的世界位置 (位移参考系)。

    UE 里网格绑定在原点, 骨架物体不动; 角色走位 = DEF-Pelvis 相对 bind 的位移。
    """
    if arm is None:
        return None, None
    bone = arm.data.bones.get(PELVIS_BONE)
    if bone is None:
        return None, None
    rest = (arm.matrix_world @ bone.matrix_local).translation.copy()
    return PELVIS_BONE, rest


def sample_frames(scene, frames, cams, lights, arm, body, pelvis_rest):
    """逐采样帧取 depsgraph 求值后的变换/属性。"""
    cam_keys = {c.name: [] for c in cams}
    light_keys = {l.name: [] for l in lights}
    char_keys = []
    deps = bpy.context.evaluated_depsgraph_get()
    f0 = scene.frame_start
    for i, f in enumerate(frames):
        scene.frame_set(f)
        deps = bpy.context.evaluated_depsgraph_get()
        rel = f - f0
        for o in cams:
            e = o.evaluated_get(deps)
            m = e.matrix_world
            cam_keys[o.name].append({
                "frame": rel, "abs_frame": f,
                "loc": vec(m.translation),
                "forward": vec(-m.to_3x3().col[2].normalized()),
                "up": vec(m.to_3x3().col[1].normalized()),
                "rot_quat": [round(float(x), 6) for x in m.to_quaternion()],
                "lens_mm": round(float(e.data.lens), 4),
            })
        for o in lights:
            e = o.evaluated_get(deps)
            m = e.matrix_world
            light_keys[o.name].append({
                "frame": rel, "abs_frame": f,
                "loc": vec(m.translation),
                "forward": vec(-m.to_3x3().col[2].normalized()),
                "energy": round(float(e.data.energy), 4),
                "color": vec(e.data.color),
            })
        if arm is not None:
            e = arm.evaluated_get(deps)
            pb = e.pose.bones.get(PELVIS_BONE)
            if pb is not None and pelvis_rest is not None:
                w = (e.matrix_world @ pb.matrix).translation
                char_keys.append({"frame": rel, "abs_frame": f,
                                  "loc": vec(w),
                                  "disp": vec(w - pelvis_rest)})
            else:
                char_keys.append({"frame": rel, "abs_frame": f,
                                  "loc": vec(e.matrix_world.translation),
                                  "disp": [0.0, 0.0, 0.0]})
        if i and i % 300 == 0:
            log("  sampled %d/%d" % (i, len(frames)))
    return cam_keys, light_keys, char_keys


def body_metrics(body, arm):
    """角色包围盒: 给 UE 侧提供相机 look-at 高度与模型尺度基准。"""
    out = {"root": vec(arm.matrix_world.translation) if arm else [0.0, 0.0, 0.0]}
    if body:
        try:
            zs = [(body.matrix_world @ __import__("mathutils").Vector(c)).z
                  for c in body.bound_box]
            out["min_z"] = round(min(zs), 4)
            out["max_z"] = round(max(zs), 4)
            out["height"] = round(max(zs) - min(zs), 4)
        except Exception as e:
            out["error"] = repr(e)
    return out


def main():
    args = parse_args()
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    cams = [o for o in bpy.data.objects if o.type == "CAMERA"]
    lights = [o for o in bpy.data.objects if o.type == "LIGHT"]
    arm = bpy.data.objects.get(ARM_NAME)
    body = bpy.data.objects.get(BODY_NAME)
    log("=" * 64)
    log("blend       : %s" % bpy.data.filepath)
    log("scene       : %s | fps=%g | frames %d-%d" %
        (scene.name, fps, scene.frame_start, scene.frame_end))
    log("cameras     : %s" % [(c.name, c.hide_render) for c in cams])
    log("lights      : %s" % [l.name for l in lights])
    log("markers     : %s" % [(m.name, m.frame, m.camera.name if m.camera else None)
                              for m in scene.timeline_markers])
    log("active cam  : %s" % (scene.camera.name if scene.camera else None))
    strips = vse_strips(scene)
    log("vse strips  : %s" % [(s["name"], s["type"],
                              s["frame_final_start"], s["frame_final_end"])
                             for s in strips])
    if args.dry_run:
        log("DRY-RUN: 不写文件")
        return

    frames = key_frames(cams + lights + [arm] if arm else cams + lights,
                        scene, args.sample_step, args.max_keys)
    pelvis_bone, pelvis_rest = character_rest(arm)
    log("character path: bone=%s rest=%s" %
        (pelvis_bone, vec(pelvis_rest) if pelvis_rest is not None else None))
    t0 = time.time()
    cam_keys, light_keys, char_keys = sample_frames(
        scene, frames, cams, lights, arm, body, pelvis_rest)
    log("sampled in %.1fs" % (time.time() - t0))

    # 镜头切换: Blender 的 bind-camera markers 是唯一权威来源;
    # 没有 marker 时按 active camera 铺满整曲。
    cuts = []
    markers = sorted((m for m in scene.timeline_markers if m.camera),
                     key=lambda m: m.frame)
    if markers:
        for i, m in enumerate(markers):
            st = max(scene.frame_start, m.frame) - scene.frame_start
            en = (markers[i + 1].frame if i + 1 < len(markers)
                  else scene.frame_end) - scene.frame_start
            cuts.append({"frame": st, "end": en, "camera": m.camera.name,
                         "source": "bind_camera_marker"})
    active = scene.camera.name if scene.camera else None
    if not cuts:
        if not active:
            # 无 active camera 时按动画量选主机位, 否则会选中静止的固定镜头 (2026-11-12 回归)
            best, best_score = None, -1.0
            for c in cams:
                if c.hide_render:
                    continue
                keys = cam_keys.get(c.name) or []
                if len(keys) < 2:
                    continue
                xs = [k["loc"] for k in keys]
                fs = [k["forward"] for k in keys]
                score = (sum(max(p[i] for p in xs) - min(p[i] for p in xs)
                             for i in range(3))
                         + sum(max(p[i] for p in fs) - min(p[i] for p in fs)
                               for i in range(3)))
                if score > best_score:
                    best, best_score = c.name, score
            active = best
            log("active camera fallback: %s (score=%.3f)" % (active, best_score))
        if active:
            cuts = [{"frame": 0, "end": scene.frame_end - scene.frame_start,
                     "camera": active, "source": "active_camera_fallback"}]
    log("cuts        : %s" % cuts)

    mix = wav_info(MIXDOWN_WAV)
    src = wav_info(SOURCE_WAV)
    audio_file = MIXDOWN_WAV if mix and "duration_sec" in mix else SOURCE_WAV
    audio = {
        "preferred_wav": audio_file,
        "mixdown": mix, "source": src,
        "vse_strips": strips,
        "ue_strategy": "single audio section 0..end using mixdown WAV (VSE gaps already baked in)",
    }
    log("audio       : %s (%s)" % (os.path.basename(audio_file),
                                   (mix or src or {}).get("duration_sec")))

    data = {
        "generator": "Scripts/MV/workflow/s02_model/adapters/chuying/export_chuying_timeline.py",
        "source_blend": bpy.data.filepath,
        "song": "最初的声音",
        "fps": fps,
        "frame_start": scene.frame_start,
        "frame_end": scene.frame_end,
        "duration_frames": scene.frame_end - scene.frame_start,
        "duration_sec": round((scene.frame_end - scene.frame_start) / fps, 3),
        "resolution": [scene.render.resolution_x, scene.render.resolution_y,
                       scene.render.resolution_percentage],
        "coordinate_space": {
            "space": "Blender world (Z-up, meters, right-handed)",
            "ue_axis_mode": "configurable via env CHUYING_AXIS (default rot90)",
            "ue_unit_scale_cm": 100.0,
            "note": "UE 侧把 loc/forward/up 一起换算; 相机旋转用 look-at 重建, 避免手性误差",
        },
        "character": dict(body_metrics(body, arm),
                          path_bone=pelvis_bone,
                          path_rest=vec(pelvis_rest) if pelvis_rest is not None else None,
                          path=char_keys),
        "cameras": [dict(camera_static(c), keys=cam_keys[c.name]) for c in cams],
        "lights": [dict(light_static(l), keys=light_keys[l.name]) for l in lights],
        "cuts": cuts,
        "audio": audio,
        "sample_step": args.sample_step,
        "sampled_frames": len(frames),
        "limitations": [
            "MikuMikuToon / compositor bloom / 投影式卡通阴影 无法 1:1, UE 侧用材质+后处理近似",
            "Face 132+ shape keys 表情动画 UE 5.8 FBX 导入不产 Morph Target",
            "Geometry Nodes 头发 / Wiggle2 / Alembic 裙袖布料不随 FBX 导出",
            "Blender Spot 的 shadow / spot_blend 与 UE SpotLight 参数非线性等价",
            "镜头采样为关键帧+降采样, 非逐帧, UE 内为插值近似",
            "角色走位靠 character.path 位移轨 (UE root motion/骨平移不生效), 身体旋转仍由动画驱动",
        ],
    }
    os.makedirs(args.outdir, exist_ok=True)
    out = os.path.join(args.outdir, "mv_timeline.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    log("timeline -> %s (%.2f MB)" % (out, os.path.getsize(out) / 1048576.0))
    log("cameras=%d lights=%d keys=%d cuts=%d" %
        (len(cams), len(lights), len(frames), len(cuts)))
    log("DONE")


if __name__ == "__main__":
    t = time.time()
    try:
        main()
    except Exception as e:
        import traceback
        log("ERROR: %r" % e)
        LOG_LINES.append(traceback.format_exc())
    finally:
        log("elapsed %.1fs" % (time.time() - t))
        import sys
        if _SETUP not in sys.path:
            sys.path.insert(0, _SETUP)
        import mv_log
        rep = mv_log.report_path("ChuyingTimelineExport_result.txt")
        with open(rep, "w", encoding="utf-8") as f:
            f.write("\n".join(LOG_LINES) + "\n")
        print("[MVTIME] report -> %s" % rep)
