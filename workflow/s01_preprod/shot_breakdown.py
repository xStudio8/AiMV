# -*- coding: utf-8 -*-
r"""短片分段制作编排：剧情时间线 → Shot 段拆分计划 + 目录骨架。

依据《UE 音乐 MV 工业级工作流规范》：
- 歌曲结构表（制作圣经）：八段落能量结构（Intro/Verse1/PreChorus/
  Chorus1/Verse2/Bridge/Drop/Outro），能量值是灯光/FX 强度唯一依据
- 段落拆分：每段独立工程（只含该段角色/场景/特效引用），多线并行，
  缓存统一 cache/，最终 Master 合并
数据源：beat_plan.json（516 拍，171.86BPM，10.5 帧/拍@30fps）。
用法：python shot_breakdown.py（纯 stdlib）
"""
import json
import os

PLAN = r"D:\Assets\mv\workflow\04_Anim\beat_plan.json"
SHOTS = r"D:\Assets\mv\pro\shots"
FPS = 30

# 歌曲结构表（制作圣经）：段落 → 拍数占比（合计 516 拍）+ 能量/机位/灯光/FX
# 拍数按 516 总拍归一（P0 修复：380 拍缺口 136——扩段保能量语义）
STRUCTURE = [
    ("Intro",     43, 3,  "低(8秒/1-2镜)",  "静态广角",  "暗蓝冷光",   "无"),
    ("Verse1",    87, 4,  "中(每8拍1切)",   "慢推+轨道", "暖光渐入",   "微尘"),
    ("PreChorus", 43, 6,  "中高(每4拍1切)", "环绕+zoom", "色温升高",   "光带流动"),
    ("Chorus1",   87, 9,  "高(每2拍1切)",   "快切+手持", "全彩爆发",   "爆粒子+闪屏"),
    ("Verse2",    87, 5,  "中(换机位)",     "俯拍+低角", "冷调+局部光", "雨/雾"),
    ("Bridge",    43, 3,  "极低(不切镜)",   "锁机位",    "单色极简",   "慢雾"),
    ("Drop",      87, 10, "极高(每拍/半拍)", "碎切+旋转", "频闪+色相偏移", "全开"),
    ("Outro",     46, 4,  "低(渐慢)",       "拉远",      "暖光衰减",   "粒子消散"),
]
CAMS = ["Wide", "Close", "Side", "High"]  # master_cams 4 机位轮切


def log(m):
    print("[SHOT] %s" % m, flush=True)


def main():
    plan = json.load(open(PLAN, encoding="utf-8"))
    beats = plan["beats"]
    fpb = plan["frames_per_beat"]
    total_frames = int(beats[-1]["frame"] + fpb * 2)  # 2 拍尾喘息
    log("总帧数≈%d 拍=%d fpb=%.2f" % (total_frames, len(beats), fpb))

    # P1 修复：重跑不覆盖 refine_shot_cams 已吸附节拍的 cuts——
    # 若既有 json 存在则读取旧 cuts（按 shot_id 对齐，帧差小则保留）
    old_cuts = {}
    if os.path.isfile(os.path.join(SHOTS, "shots_breakdown.json")):
        try:
            old = json.load(open(os.path.join(SHOTS,
                                              "shots_breakdown.json"),
                                 encoding="utf-8"))
            for o in old.get("shots", []):
                old_cuts[o["shot_id"]] = [(c["camera"], c["frame"])
                                          for c in o.get("cuts", [])]
        except Exception:
            pass

    # 按结构表分配段落边界（拍索引）
    shots = []
    bi = 0
    shot_no = 0
    for (name, n_beats, energy, density, cam_style, light, fx) in STRUCTURE:
        seg_beats = beats[bi:bi + n_beats]
        bi += n_beats
        if not seg_beats:
            break
        shot_no += 1
        f_start = seg_beats[0]["frame"]
        f_end = int(seg_beats[-1]["frame"] + fpb)
        # 段内机位轮切（按镜头密度：低=1-2 机位，极高=每拍切）
        n_cuts = {"低": 2, "中": 4, "中高": 8, "高": 16,
                  "极高": min(32, n_beats), "极低": 1}.get(
            density.split("(")[0], 4)
        cuts = [{"cut": i + 1,
                 "frame": int(f_start + i * (f_end - f_start) / n_cuts),
                 "camera": "CAM_%s_%02d_%s"
                           % (name, i + 1, CAMS[i % len(CAMS)])}
                for i in range(n_cuts)]
        # 旧 cuts 帧吸附过则保留（按机位名对齐）
        oc = old_cuts.get(sid, []) if (sid := "SH_%s_%03d"
                                       % (name, shot_no)) else []
        if oc:
            oldmap = dict(oc)
            for c in cuts:
                if c["camera"] in oldmap:
                    c["frame"] = oldmap[c["camera"]]
        sid = "SH_%s_%03d" % (name, shot_no)
        shots.append({
            "shot_id": sid, "section": name, "energy": energy,
            "frame_start": f_start, "frame_end": f_end,
            "duration_s": round((f_end - f_start) / FPS, 2),
            "beat_range": [seg_beats[0]["marker"], seg_beats[-1]["marker"]],
            "camera_style": cam_style, "cut_count": n_cuts, "cuts": cuts,
            "lighting": light, "fx": fx,
            "assets": {"characters": [], "sets": [], "fx": [],
                       "weather": []},  # 待填：并行制作各岗位按此认领
            "cache": "cache/SH_%s_%03d/" % (name, shot_no),
            "dirs": ["Rig", "Anim", "Set", "FX", "Light", "Sim", "Render"],
        })
        # 目录骨架
        sdir = os.path.join(SHOTS, sid)
        for d in shots[-1]["dirs"]:
            os.makedirs(os.path.join(sdir, d), exist_ok=True)

    out = os.path.join(SHOTS, "shots_breakdown.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"fps": FPS, "total_frames": total_frames,
                   "bpm": plan["bpm"], "shots": shots},
                  f, ensure_ascii=False, indent=2)
    log("SUMMARY shots=%d frames=%d → %s"
        % (len(shots), total_frames, out))


main()
