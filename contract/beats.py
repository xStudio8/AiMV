# -*- coding: utf-8 -*-
"""beats — 节拍→强度表 纯模块 (无 unreal, 供 s07_fx / s08_light / 编辑器驱动共用)。

模块功能：从 sections.json (含可选 beats 网格与 energy 字段) 计算
     (frame, strength) 拍点强度表与离散触发帧表。
     泛化自 tools/_audio_driver_editor.py build_beats (保持返回形状兼容)。

规则 (商业级MV优化路线图 / FirstSound 歌曲结构表):
  - 小节首拍 (每 4 拍) strength 基线 1.0, 其余 0.6;
  - 段落 energy 1-5 (词表口径, 与 mv_tag_dictionary.csv 一致) 线性加权
    (0.7 + energy*0.14), 无 energy 回退 1.0;
  - 上限 1.5 (与旧驱动一致);
  - fallback: 无 beats 字段时按 bpm 均匀网格。
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, os.path.dirname(_HERE))  # Scripts/MV 根 (mv_log 用)

BEATS_PER_BAR = 4
CAP = 1.5


def _energy_mul(sec):
    e = (sec or {}).get("energy")
    if e is None:
        return 1.0
    return 0.7 + float(e) * 0.14  # 词表口径 energy 1-5: 0.84 ~ 1.4


def build_beats(d):
    """sections dict -> ([(frame, strength), ...], step)。

    与 tools/_audio_driver_editor.py build_beats 返回形状兼容, 可直接替换。
    """
    fps = int(d["fps"])
    beats = d.get("beats") or {}
    frames = beats.get("beats")
    if not frames:
        bpm = float(d.get("bpm", 120.0))
        step = max(1, int(round(fps * 60.0 / bpm)))
        total = int(round(float(d["sections"][-1]["end"]) * fps))
        frames = list(range(0, total, step))
    step = frames[1] - frames[0] if len(frames) > 1 else 1
    out = []
    for f in frames:
        sec = None
        for s in d["sections"]:
            if s["start"] * fps <= f < s["end"] * fps:
                sec = s
                break
        idx = int(round((f - (sec["start"] * fps if sec else 0)))) // step if sec else 0
        base = 1.0 if idx % BEATS_PER_BAR == 0 else 0.6
        out.append((int(f), min(base * _energy_mul(sec), CAP)))
    return out, step


def trigger_frames(d, strength_min=1.0):
    """离散触发帧表 (烟花/拍点爆发类): 只保留 strength >= strength_min 的拍帧。"""
    out, _ = build_beats(d)
    return [f for f, s in out if s >= strength_min]


def selftest():
    d = {
        "fps": 30, "bpm": 89,
        "beats": {"bpm": 89.0, "frame_interval": 20.22, "beats": [0, 20, 40, 61, 81, 101, 121, 142]},
        "sections": [
            {"id": "A", "start": 0.0, "end": 2.0, "energy": 5},
            {"id": "B", "start": 2.0, "end": 5.0, "energy": 2},
        ],
    }
    out, step = build_beats(d)
    assert step == 20, step
    assert out[0][0] == 0 and abs(out[0][1] - 1.4) < 0.02, out[0]   # 首拍 1.0*(0.7+5*.14)
    assert out[1][1] < out[0][1], "非小节首拍应弱于首拍"
    # 段落边界后 energy 降档: 帧 81 落在 B 段 (60fps? no 30fps: 2.0s=60帧)
    b_secs = [s for f, s in out if f >= 60]
    a_secs = [s for f, s in out if f < 60]
    assert a_secs and b_secs and max(b_secs) < max(a_secs), (a_secs, b_secs)
    trig = trigger_frames(d, strength_min=1.0)
    assert all(t in [f for f, _ in out] for t in trig)
    return "OK: %d beats, %d triggers, step=%d" % (len(out), len(trig), step)


if __name__ == "__main__":
    print(selftest())
