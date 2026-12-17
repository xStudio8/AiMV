# -*- coding: utf-8 -*-
"""s09 相机: D3 相机对位。"""
import json
import os
import sys

import unreal

from workflow._runner.core import step
from workflow._runner.ue_helpers import _Holder, _use_scene_env
from ue.report import VERDICT_PASS, VERDICT_FAIL


@step("D3", "相机对位", "相机瞄准点与角色实际位置的夹角 —— 黑屏类故障的根因检查", scene="chuying")
def d3_camera_aim(ctx):
    c = _Holder()
    def validate(c):
        seq_path = c["args"].get("seq",
                                  "/Game/MV/Sequences/最初的声音/MV_Master_Chuying")
        tl_path = c["args"].get("timeline")
        if not tl_path:
            root = c["root"]
            tl_path = os.path.join(root, "Assets", "mv", "pro", "lib", "char",
                                   "SourMiku", "mv_timeline.json")
        if not os.path.isfile(tl_path):
            return VERDICT_FAIL, {"error": "时间轴不存在: %s" % tl_path}
        tl = json.load(open(tl_path, encoding="utf-8"))
        path = {int(k["frame"]): k for k in (tl.get("character") or {}).get("path") or []}
        cam = next((c2 for c2 in tl.get("cameras", [])
                    if c2.get("name") == "Camera-相机动画"), None)
        if not cam or not path:
            return VERDICT_FAIL, {"error": "时间轴缺 camera/character.path"}
        # Blender 空间的相机→角色夹角 (与 UE 无关, 用于验证时间轴本身自洽)
        worst = 0.0
        rows = []
        for k in cam.get("keys") or []:
            f = int(k["frame"])
            p = path.get(f)
            if not p:
                continue
            dx = p["loc"][0] - k["loc"][0]
            dy = p["loc"][1] - k["loc"][1]
            dz = p["loc"][2] - k["loc"][2]
            n = (dx * dx + dy * dy + dz * dz) ** 0.5
            if n < 1e-9:
                continue
            fx, fy, fz = k.get("forward") or [0, 1, 0]
            dot = (dx * fx + dy * fy + dz * fz) / n
            ang = 57.2958 * (1.0 - max(-1.0, min(1.0, dot)))
            worst = max(worst, ang)
            rows.append({"frame": f, "angle_deg": round(ang, 2)})
        rows.sort(key=lambda r: -r["angle_deg"])
        return (VERDICT_PASS if worst <= 25.0 else VERDICT_FAIL), {
            "max_angle_deg": round(worst, 2), "half_fov_deg": 30.0,
            "worst_frames": rows[:5],
            "note": "Blender 空间相机→角色夹角; >30°(半FOV) 即角色出画=黑帧"}

    def inspect(c):
        seq_path = c["args"].get("seq",
                                  "/Game/MV/Sequences/最初的声音/MV_Master_Chuying")
        seq = unreal.load_asset(seq_path)
        rows = []
        if seq:
            for b in unreal.MovieSceneSequenceExtensions.get_bindings(seq):
                for t in b.get_tracks():
                    if not isinstance(t, unreal.MovieScene3DTransformTrack):
                        continue
                    for s in unreal.MovieSceneTrackExtensions.get_sections(t):
                        try:
                            ch = list(s.get_channels_by_type(
                                unreal.MovieSceneScriptingDoubleChannel))
                        except Exception:
                            ch = list(s.get_channels())
                        rows.append({"binding": b.get_name(),
                                     "channels": len(ch),
                                     "keys": [len(list(c.get_keys())) for c in ch[:6]]})
        return VERDICT_PASS, {"sequence": seq_path, "transform_tracks": rows}

    def correct(c):
        """矫正: 同进程调用标定脚本重建相机/灯光轨 (含瞄准误差自检)。

        原实现用 subprocess 嵌套拉起 UE 进程 —— 而该脚本模块级带 sys.exit(1),
        被 import 时会杀掉宿主 UE 进程; 现改为同进程调用其 run()。
        """
        chuying_dir = os.path.join(c["setup"], "workflow", "s02_model",
                                   "adapters", "chuying")
        if chuying_dir not in sys.path:
            sys.path.insert(0, chuying_dir)
        _use_scene_env(c)
        script = os.path.join(chuying_dir, "fix_chuying_camera_aim.py")
        if not os.path.isfile(script):
            return VERDICT_FAIL, {"error": "缺少脚本: %s" % script}
        try:
            import fix_chuying_camera_aim as fca
        except Exception as e:
            return VERDICT_FAIL, {"error": "无法导入 fix_chuying_camera_aim: %r" % e}
        summary = fca.run()
        return (VERDICT_PASS if summary.get("ok") else VERDICT_FAIL), {
            "script": script,
            "fails": summary.get("fails", [])[:6],
            "log_tail": (summary.get("log") or "")[-900:]}

    def fix(c):
        return correct(c)

    c.validate = validate
    c.inspect = inspect
    c.correct = correct
    c.fix = fix
    return c
