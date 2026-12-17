# -*- coding: utf-8 -*-
r"""段落拆分（结构表驱动）——可独立运行。（原 blender/pipeline/breakdown.py）

blender5.3 -b --factory-startup --python workflow/s01_preprod/dcc_breakdown.py
"""
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_MV_ROOT = _HERE
for _ in range(4):
    if os.path.isfile(os.path.join(_MV_ROOT, "mv_dcc_core.py")):
        break
    _MV_ROOT = os.path.dirname(_MV_ROOT)
sys.path.insert(0, _MV_ROOT)

from mv_dcc_core import SHOTS  # noqa: E402

# 歌曲结构表（制作圣经）——516 拍归一（P0-1 修复版）
STRUCTURE = [
    ("Intro", 43, 3, "低(8秒/1-2镜)", "静态广角", "暗蓝冷光", "无"),
    ("Verse1", 87, 4, "中(每8拍1切)", "慢推+轨道", "暖光渐入", "微尘"),
    ("PreChorus", 43, 6, "中高(每4拍1切)", "环绕+zoom", "色温升高", "光带流动"),
    ("Chorus1", 87, 9, "高(每2拍1切)", "快切+手持", "全彩爆发", "爆粒子+闪屏"),
    ("Verse2", 87, 5, "中(换机位)", "俯拍+低角", "冷调+局部光", "雨/雾"),
    ("Bridge", 43, 3, "极低(不切镜)", "锁机位", "单色极简", "慢雾"),
    ("Drop", 87, 10, "极高(每拍/半拍)", "碎切+旋转", "频闪+色相偏移", "全开"),
    ("Outro", 39, 4, "低(渐慢)", "拉远", "暖光衰减", "粒子消散"),
]
CAMS = ["Wide", "Close", "Side", "High"]


def log(m):
    print("[SHOT] %s" % m, flush=True)


def build(plan_path=None):
    plan = json.load(open(plan_path or
                          os.path.join(os.path.dirname(SHOTS),
                                       "04_Anim", "beat_plan.json"),
                          encoding="utf-8"))
    beats = plan["beats"]
    fpb = plan["frames_per_beat"]
    total_frames = int(beats[-1]["frame"] + fpb * 2)  # 2 拍尾喘息口径

    old_cuts = {}
    old_fp = os.path.join(SHOTS, "shots_breakdown.json")
    if os.path.isfile(old_fp):  # P1 防覆盖：保留已吸附节拍的 cuts
        try:
            old = json.load(open(old_fp, encoding="utf-8"))
            for o in old.get("shots", []):
                old_cuts[o["shot_id"]] = [(c["camera"], c["frame"])
                                          for c in o.get("cuts", [])]
        except Exception:
            pass

    shots = []
    bi = 0
    shot_no = 0
    for (name, n_beats, energy, density, cam_style, light, fx) in STRUCTURE:
        seg = beats[bi:bi + n_beats]
        bi += n_beats
        if not seg:
            break
        shot_no += 1
        f_start = seg[0]["frame"]
        f_end = int(seg[-1]["frame"] + fpb)
        n_cuts = {"低": 2, "中": 4, "中高": 8, "高": 16,
                  "极高": min(32, n_beats), "极低": 1}.get(
            density.split("(")[0], 4)
        sid = "SH_%s_%03d" % (name, shot_no)
        cuts = [{"cut": i + 1,
                 "frame": int(f_start + i * (f_end - f_start) / n_cuts),
                 "camera": "CAM_%s_%02d_%s"
                           % (name, i + 1, CAMS[i % len(CAMS)])}
                for i in range(n_cuts)]
        # 旧 cuts 帧吸附过则保留
        oc = dict(old_cuts.get(sid, []))
        if oc:
            for c in cuts:
                if c["camera"] in oc:
                    c["frame"] = oc[c["camera"]]
        shots.append({
            "shot_id": sid, "section": name, "energy": energy,
            "frame_start": f_start, "frame_end": f_end,
            "duration_s": round((f_end - f_start) / 30, 2),
            "beat_range": [seg[0]["marker"], seg[-1]["marker"]],
            "camera_style": cam_style, "cut_count": n_cuts, "cuts": cuts,
            "lighting": light, "fx": fx, "assets": {},
            "cache": "cache/SH_%s_%03d/" % (name, shot_no),
            "dirs": ["Rig", "Anim", "Set", "FX", "Light", "Sim", "Render"],
        })
        sdir = os.path.join(SHOTS, sid)
        for d in shots[-1]["dirs"]:
            os.makedirs(os.path.join(sdir, d), exist_ok=True)

    out = os.path.join(SHOTS, "shots_breakdown.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"fps": 30, "total_frames": total_frames,
                   "bpm": plan["bpm"], "shots": shots},
                  f, ensure_ascii=False, indent=2)
    log("SUMMARY shots=%d frames=%d → %s" % (len(shots), total_frames, out))


if __name__ == "__main__":
    build()
