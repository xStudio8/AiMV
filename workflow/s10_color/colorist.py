# -*- coding: utf-8 -*-
"""s10 调色: 段落 light tone -> 全局色彩分级参数 (纯 Python, 不依赖 unreal)。

模块功能：读 sections.json 每段的 light(cold/neutral/warm)，按段落时长选出全片主调，
出唯一的全局调色档，写成 Saved/MV/color_grade.json，供 s11 的 pp_config.py 合并后
写入 UE PostProcessVolume。

只产出「调色类」属性(白平衡 / 饱和 / 对比 / gain / 场景色偏 / film 曲线)；
暗角、景深、bloom、运动模糊、AO、SSR 属 s11 渲染效果，本模块不碰。

shortcut: 全片只用一个主调档，不做逐段调色动画（需要主序列挂 PP 轨才有意义）。
          等 s09 分镜确定要逐段换色时，改为按段落出多档 + Sequencer PP 轨。

用法:
    python Scripts/MV/workflow/s10_color/colorist.py
"""
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_MV = os.path.dirname(os.path.dirname(_HERE))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from contract import sections as C  # noqa: E402
from contract.paths import SECTIONS_JSON, COLOR_GRADE_JSON  # noqa: E402

SCHEMA = "mv-color-grade/v1"
DEFAULT_TONE = "neutral"

# 每档调色的 UE PostProcessSettings 属性 (Vector4 / LinearColor 用 4 元 list)
GRADE = {
    "cold": {
        "white_temp": 7200.0,
        "white_tint": -2.0,
        "color_saturation": [0.96, 0.98, 1.04, 1.0],
        "color_contrast": [1.04, 1.04, 1.02, 1.0],
        "color_gain": [0.98, 0.99, 1.03, 1.0],
        "scene_color_tint": [0.95, 0.98, 1.0, 1.0],
        "film_slope": 0.92,   # UE 5.8: float, 不是 Vector4
    },
    "neutral": {
        "white_temp": 6500.0,
        "white_tint": 0.0,
        "color_saturation": [1.0, 1.0, 1.0, 1.0],
        "color_contrast": [1.0, 1.0, 1.0, 1.0],
        "color_gain": [1.0, 1.0, 1.0, 1.0],
        "scene_color_tint": [1.0, 1.0, 1.0, 1.0],
        "film_slope": 0.9,
    },
    "warm": {
        "white_temp": 5600.0,
        "white_tint": 3.0,
        "color_saturation": [1.06, 1.01, 0.95, 1.0],
        "color_contrast": [1.04, 1.02, 1.0, 1.0],
        "color_gain": [1.05, 1.0, 0.96, 1.0],
        "scene_color_tint": [1.03, 1.0, 0.96, 1.0],
        "film_slope": 0.88,
    },
}


def tone_shares(doc):
    """段落 -> [{id, tone, seconds, share}]，按 tone 累计出全片主调。"""
    out, total = [], 0.0
    for s in doc.get("sections") or []:
        sec = float(s.get("end", 0.0)) - float(s.get("start", 0.0))
        if sec <= 0:
            continue
        tone = s.get("light") if s.get("light") in GRADE else DEFAULT_TONE
        out.append({"id": s.get("id"), "tone": tone, "seconds": round(sec, 3)})
        total += sec
    for row in out:
        row["share"] = round(row["seconds"] / total, 4) if total else 0.0
    return out


def dominant_tone(rows):
    """按累计时长选主调 (并列时按 GRADE 顺序取先者, 结果稳定)。"""
    acc = {}
    for row in rows:
        acc[row["tone"]] = acc.get(row["tone"], 0.0) + row["seconds"]
    return max(GRADE, key=lambda t: (acc.get(t, 0.0), -list(GRADE).index(t)))


def build(sections_path=None, out_path=None):
    """出全局调色档并落盘，返回 dict (含 settings)。"""
    path = sections_path or SECTIONS_JSON
    doc = C.load(path)
    errs = C.validate(doc)
    if errs:
        raise ValueError("sections.json 不合法: %s" % "; ".join(errs))
    rows = tone_shares(doc)
    if not rows:
        raise ValueError("sections.json 无有效段落")
    tone = dominant_tone(rows)
    data = {
        "schema": SCHEMA,
        "song": doc.get("song"),
        "source": os.path.basename(path),
        "tone": tone,
        "tones": rows,
        "settings": dict(GRADE[tone]),
    }
    _selfcheck(data)
    out = out_path or COLOR_GRADE_JSON
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    return data


def _selfcheck(data):
    """主调必须在已知档内，settings 与该档逐项一致。"""
    assert data["tone"] in GRADE, "主调 %r 不在 GRADE" % data["tone"]
    assert data["settings"] == GRADE[data["tone"]], "settings 与主调档不一致"
    assert abs(sum(r["share"] for r in data["tones"]) - 1.0) < 0.01, "段落占比合计 != 1"


def main():
    data = build()
    print("[colorist] %s -> %s" % (data["schema"], COLOR_GRADE_JSON))
    print("  主调 = %s" % data["tone"])
    for r in data["tones"]:
        print("  %-12s %-8s %5.1fs  %4.1f%%" %
              (r["id"], r["tone"], r["seconds"], r["share"] * 100))
    print("  settings: %s" % json.dumps(data["settings"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
