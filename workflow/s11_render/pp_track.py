# -*- coding: utf-8 -*-
"""S11-2b: 把 pp_settings.json 的逐段效果写进 MV_Master 的相机 PostProcess 属性轨。

模块功能：UE 5.8 没有 MovieScenePostProcessTrack（Python/C++ 均不存在），相机剪辑段本身
也不带 post-process blend。真实可用的机制是 Sequencer 属性轨：摄像机组件的
PostProcessSettings.<字段> 可以打关键帧，引擎会自动把对应的 bOverride_<字段> 开关打开
（Engine/Source/Runtime/MovieSceneTracks/Private/Tracks/MovieScenePropertyTrack.cpp），
出片时 MRQ 逐帧求值这些轨，于是逐段 bloom / 景深真正参与渲染。

只改 /Game/MV/Sequences/彩虹节拍/MV_Master_Fritia；不动关卡、不动相机 Actor 本身。
改前必须先备份 .uasset 到 Saved/MV/_Bak/（带时间戳，只复制不移动）。可重复运行
（按属性路径找已有轨，清键后重写）。

运行（ UE 5.8 commandlet，rc=1 是既有损坏 uasset 导致，只看落盘报告）：
  UnrealEditor-Cmd.exe <uproject> -run=pythonscript -script=<本文件绝对路径> \
      -stdout -unattended -nosplash -nullrhi
"""
import datetime
import json
import os
import shutil
import unreal

MASTER = "/Game/MV/Sequences/彩虹节拍/MV_Master_Fritia.MV_Master_Fritia"
PROJ = unreal.Paths.project_dir()
SAVED = os.path.join(PROJ, "Saved", "MV")
PP_JSON = os.path.join(SAVED, "pp_settings.json")
# sections.json 是帧边界的唯一事实源（fps=30，Outro 214.2s -> 6426 帧）
SECTIONS_JSON = os.path.join(PROJ, "Scripts", "MV", "workflow", "s01_preprod",
                             "examples", "sections.json")
REPORT_DIR = os.path.join(SAVED, "Log", datetime.datetime.now().strftime("%Y%m%d"))

# Python 字段名 -> PostProcessSettings 的 C++ 字段名（属性轨用 C++ 名）
FIELDS = {
    "bloom_intensity": "BloomIntensity",
    "depth_of_field_fstop": "DepthOfFieldFstop",
    "depth_of_field_focal_distance": "DepthOfFieldFocalDistance",
    "depth_of_field_sensor_width": "DepthOfFieldSensorWidth",
    "motion_blur_amount": "MotionBlurAmount",
    "vignette_intensity": "VignetteIntensity",
    "ambient_occlusion_intensity": "AmbientOcclusionIntensity",
    "screen_space_reflection_intensity": "ScreenSpaceReflectionIntensity",
}
# 自检量程：UE 5.8 实测 SSR 0..100，其余 0..1
RANGES = {"motion_blur_amount": (0.0, 1.0), "vignette_intensity": (0.0, 1.0),
          "ambient_occlusion_intensity": (0.0, 1.0),
          "screen_space_reflection_intensity": (0.0, 100.0)}
DISPLAY = "PP_%s"

S = unreal.MovieSceneSequenceExtensions
BE = unreal.MovieSceneBindingExtensions
TE = unreal.MovieSceneTrackExtensions
SE = unreal.MovieSceneSectionExtensions
PE = unreal.MovieScenePropertyTrackExtensions


def build_plan():
    """[(frame, {cpp_name: value})]，每段起点一个 CONSTANT 键；含自检。"""
    with open(SECTIONS_JSON, "r", encoding="utf-8") as f:
        doc = json.load(f)
    with open(PP_JSON, "r", encoding="utf-8") as f:
        pp = json.load(f)
    fps = float(doc.get("fps") or 30.0)
    by_id = {p["id"]: p for p in pp.get("sections") or []}
    plan = []
    for s in doc.get("sections") or []:
        p = by_id.get(s.get("id"))
        if p is None:
            continue
        frame = int(round(float(s["start"]) * fps))
        vals = {}
        for py, cpp in FIELDS.items():
            v = p.get(py)
            assert v is not None, "段 %s 缺字段 %s" % (s["id"], py)
            if py in RANGES:
                lo, hi = RANGES[py]
                assert lo <= float(v) <= hi, "段 %s 字段 %s 越界: %s" % (s["id"], py, v)
            vals[cpp] = float(v)
        plan.append((frame, vals, s["id"]))
    # 自检：段数一致、帧严格递增、首帧 0
    assert len(plan) == len(by_id) == 7, "逐段数不是 7: %d" % len(plan)
    assert plan[0][0] == 0, "首段不从 0 帧开始"
    assert all(plan[i][0] < plan[i + 1][0] for i in range(len(plan) - 1)), "帧边界非递增"
    return plan, doc


def camera_component_bindings(seq):
    """返回 (binding, 名字) 列表：CineCameraComponent binding 或 CineCameraActor 的子组件。"""
    out = []
    for b in S.get_bindings(seq):
        cls = str(BE.get_possessed_object_class(b))
        name = str(BE.get_name(b))
        if "Cam" not in name:
            continue
        if "CineCameraComponent" in cls:
            out.append((b, name))
        elif "CineCameraActor" in cls:
            for kid in BE.get_child_possessables(b):
                kcls = str(BE.get_possessed_object_class(kid))
                if "CineCameraComponent" in kcls:
                    out.append((kid, name + "/CameraComponent"))
    return out


def _find_track(binding, path):
    for t in BE.get_tracks(binding):
        if not isinstance(t, unreal.MovieSceneFloatTrack):
            continue
        if PE.get_property_path(t) == path:
            return t
    return None


def backup_master():
    """写前复制 Master 的 .uasset 到 Saved/MV/_Bak/（时间戳，只复制不移动/删除）。"""
    src = os.path.join(PROJ, "Content", "MV", "Sequences", "彩虹节拍",
                       "MV_Master_Fritia.uasset")
    if not os.path.isfile(src):
        return None
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    dst_dir = os.path.join(SAVED, "_Bak")
    os.makedirs(dst_dir, exist_ok=True)
    dst = os.path.join(dst_dir, "MV_Master_Fritia_before_pp_track_%s.uasset" % stamp)
    shutil.copy2(src, dst)
    return dst


def apply(save=True):
    """写轨并保存；返回报告 dict。"""
    backup = backup_master() if save else None
    assert not save or backup, "Master 备份失败，停止写轨"
    plan, doc = build_plan()
    seq = unreal.load_asset(MASTER)
    assert seq is not None, "无法加载 %s" % MASTER
    end = int(round(float(doc["sections"][-1]["end"]) * float(doc["fps"])))
    cams = camera_component_bindings(seq)
    assert cams, "Master 上没有相机组件 binding"
    report = {"master": MASTER, "backup": backup,
              "plan": [{"id": n, "frame": f, "values": v} for f, v, n in plan],
              "end_frame": end, "bindings": [], "tracks": 0, "keys": 0,
              "saved": False}
    C = unreal.MovieSceneKeyInterpolation.CONSTANT
    U = unreal.MovieSceneTimeUnit.DISPLAY_RATE
    for binding, cname in cams:
        report["bindings"].append(cname)
        for py, cpp in FIELDS.items():
            path = "PostProcessSettings." + cpp
            track = _find_track(binding, path)
            if track is None:
                track = BE.add_track(binding, unreal.MovieSceneFloatTrack)
                PE.set_property_name_and_path(track, cpp, path)
                TE.set_display_name(track, DISPLAY % cpp)
            assert PE.get_property_path(track) == path, "属性路径写错: %s" % path
            secs = list(TE.get_sections(track))
            sec = secs[0] if secs else TE.add_section(track)
            SE.set_range(sec, 0, end)
            ch = list(sec.get_all_channels())[0]
            # 幂等：清掉旧键再按逐段值重写
            for k in list(ch.get_keys()):
                ch.remove_key(k)
            for frame, vals, _n in plan:
                ch.add_key(unreal.FrameNumber(frame), vals[cpp], 0.0, U, C)
            report["tracks"] += 1
            report["keys"] += ch.get_num_keys()
    if save:
        report["saved"] = bool(unreal.EditorAssetLibrary.save_asset(
            MASTER.rsplit(".", 1)[0]))
    os.makedirs(REPORT_DIR, exist_ok=True)
    out = os.path.join(REPORT_DIR, "pp_track_apply.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    unreal.log("[PP_TRACK] apply -> %s (tracks=%d keys=%d saved=%s backup=%s)"
               % (out, report["tracks"], report["keys"], report["saved"], backup))
    return report


def main():
    r = apply()
    print("[PP_TRACK] %d bindings, %d tracks, %d keys, saved=%s" %
          (len(r["bindings"]), r["tracks"], r["keys"], r["saved"]))
    return 0 if r["saved"] else 1


main()
