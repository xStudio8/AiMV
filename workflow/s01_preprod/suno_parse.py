# -*- coding: utf-8 -*-
"""通用音乐结构解析器 (Suno → sections.json)。

目的: 把 Suno 歌曲结构(段落标签)翻译成 MV 拆分分镜需要的段落时间轴,
     产出与 contract/sections.py 完全兼容的 sections.json, 直接喂给
     mv_pipeline_sections.py 做 MV_Master 拼接。

支持三种输入 (自动识别, 也可用 --format 强制):
  1. lyrics  : Suno 歌词文本, 段落标记行 [Verse]/[Chorus]/[Bridge]/[Outro] ...
               标记行可带时间: [Chorus 0:45] 或 [Chorus] 0:45-1:10
  2. csv     : Suno结构格式.md 的表格格式  Label,Start,End  (m:ss 或 秒)
  3. json    : {"sections":[{"label":..,"start":..,"end":..}, ...]}

时间规则:
  - 有时间戳: 直接使用; 缺 end 时 end = 下一段 start; 末段 end = --duration。
  - 全无时间戳: 按 Suno 类型典型时长加权分配 --duration (见 DEFAULT_WEIGHTS),
    可用 --bpm + --bars 按小节切分(每段 bars 可在标记行给 [Chorus 16bars])。

输出字段: id/label/start/end + cam/light/template/energy (由 rules 按类型分配,
          energy 统一 1-5; 规则可用 --rules <json> 覆盖, 缺省内置 DEFAULT_RULES)。

写盘前校验: build_sections() 与 CLI 都调用 contract.sections.validate();
             --check 额外打印帧表与校验结果。
"""
import argparse
import json
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(_HERE)))  # contract 在 MV 根

from contract import sections as sections_contract  # noqa: E402

# ---------- 段落类型识别 ----------
# Suno 常见标记 -> 归一化类型 (正则, 大小写不敏感)
TYPE_PATTERNS = [
    (r"intro|前奏|instrumental[_ ]?intro", "intro"),
    (r"pre[_ -]?chorus|导歌", "prechorus"),
    (r"post[_ -]?chorus", "postchorus"),
    (r"chorus|副歌|hook", "chorus"),
    (r"verse|主歌|ver\.", "verse"),
    (r"bridge|桥段", "bridge"),
    (r"interlude|间奏", "interlude"),
    (r"breakdown", "breakdown"),
    (r"outro|尾奏|ending|end", "outro"),
    (r"instrumental|solo", "instrumental"),
]

# 类型 -> (典型时长权重, 相机模板, 灯光)  规则可被 --rules 覆盖
# energy: 段落能量 1-5 (与 contract/sections.py 及 mv_tag_dictionary.csv 同一刻度)
DEFAULT_RULES = {
    "intro":      {"weight": 0.5, "cam": "MV_Cam_Wide",  "light": "cold",    "template": "wide",  "energy": 1},
    "verse":      {"weight": 1.0, "cam": "MV_Cam_Side",   "light": "neutral", "template": "side",  "energy": 2},
    "prechorus":  {"weight": 0.6, "cam": "MV_Cam_Close",  "light": "warm",    "template": "close", "energy": 3},
    "chorus":     {"weight": 1.2, "cam": "MV_Cam_Wide",  "light": "warm",    "template": "wide",  "energy": 5},
    "postchorus": {"weight": 0.6, "cam": "MV_Cam_Close",  "light": "warm",    "template": "close", "energy": 4},
    "bridge":     {"weight": 1.0, "cam": "MV_Cam_High",   "light": "cold",    "template": "high",  "energy": 1},
    "interlude":  {"weight": 0.5, "cam": "MV_Cam_Side",   "light": "neutral", "template": "side",  "energy": 3},
    "breakdown":  {"weight": 0.8, "cam": "MV_Cam_High",   "light": "cold",    "template": "high",  "energy": 1},
    "instrumental": {"weight": 0.7, "cam": "MV_Cam_Side", "light": "neutral", "template": "side",  "energy": 3},
    "outro":      {"weight": 0.5, "cam": "MV_Cam_Close",  "light": "cold",    "template": "close", "energy": 1},
}

_TIME_RE = re.compile(r"(\d{1,2}):(\d{2})(?:\.(\d{1,3}))?")
_MARK_RE = re.compile(r"^\[([^\]]+)\]\s*(.*)$")


def normalize_type(label):
    """段落标签 -> 归一化类型; 识别不了按 verse 处理。"""
    low = label.strip().lower()
    for pat, t in TYPE_PATTERNS:
        if re.search(pat, low):
            return t
    return "verse"


def parse_time(s):
    """'m:ss' / 'm:ss.mmm' / '秒数' -> 秒(float); 解析失败返回 None。"""
    s = str(s).strip()
    m = _TIME_RE.fullmatch(s)
    if m:
        frac = m.group(3)
        return int(m.group(1)) * 60 + int(m.group(2)) + (
            int(frac) / 10 ** len(frac) if frac else 0.0)
    try:
        return float(s)
    except ValueError:
        return None


def detect_format(text):
    """粗判输入格式: json / csv / lyrics。"""
    head = text.lstrip()[:1]
    if head == "{":
        return "json"
    lines = [l for l in text.splitlines() if l.strip()]
    for l in lines:
        if re.match(r"^\s*\[", l):
            return "lyrics"
    if "," in lines[0]:
        return "csv"
    return "lyrics"


def parse_lyrics(text, duration=None, bpm=None):
    """歌词文本 -> [(label, start|None, end|None)]"""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        m = _MARK_RE.match(line)
        if not m:
            continue
        label_raw, rest = m.group(1).strip(), m.group(2).strip()
        # 行内时间: [Chorus 0:45] / [Chorus] 0:45-1:10 —— 时间戳在标记或行尾都认
        # 注意: 先把时间从标签里剥出来, 否则 "Verse 0:15" 会成为标签文本
        times = [x for x in re.findall(
            r"(\d{1,2}:\d{2}(?:\.\d{1,3})?)", label_raw + " " + rest)]
        label = _TIME_RE.sub("", label_raw).strip(" -—")
        # "16bars" 之类的节拍数标注也从标签剔除
        label = re.sub(r"\d+\s*bars?", "", label, flags=re.I).strip(" -—")
        start = end = None
        for t in times:
            v = parse_time(t)
            if v is None:
                continue
            if start is None:
                start = v
            elif end is None and v > start:
                end = v
        out.append((label, start, end))
    return [x for x in out if x[0]]


def parse_csv(text):
    """CSV (Label,Start,End) -> [(label, start, end)]"""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.lower().startswith("label"):
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 3:
            continue
        label, st, en = parts[0], parse_time(parts[1]), parse_time(parts[2])
        if st is None or en is None:
            continue
        out.append((label, st, en))
    return out


def parse_json_struct(text):
    """JSON {"sections":[{label|id,start,end}]} -> [(label, start, end)]"""
    d = json.loads(text)
    secs = d.get("sections") or d
    out = []
    for s in secs:
        label = s.get("label") or s.get("id")
        out.append((label, float(s["start"]), float(s["end"])))
    return out


def fill_missing_times(items, duration=None, bpm=None):
    """补齐缺失的 start/end。显式时间戳是权威锚点:
    - end 缺失且下一段有显式 start → end = 下一段 start
    - start 缺失且有前段 end → start = 前段 end
    - 仍缺失的区间才用类型权重分布; 末段 end = duration
    """
    n = len(items)
    if n == 0:
        return items
    starts = [it[1] for it in items]
    ends = [it[2] for it in items]

    def weight(t):
        r = DEFAULT_RULES.get(t, {})
        return r.get("weight", 1.0)

    # 1) 相邻锚点直接连接
    for i in range(n - 1):
        if ends[i] is None and starts[i + 1] is not None:
            ends[i] = starts[i + 1]
    for i in range(1, n):
        if starts[i] is None and ends[i - 1] is not None:
            starts[i] = ends[i - 1]
    if starts[0] is None:
        starts[0] = 0.0

    # 2) 仍缺 start 的段: 用权重铺满"上一个已知边界到下一个已知边界"的空隙
    for i in range(n):
        if starts[i] is not None and ends[i] is not None:
            continue
        lo = ends[i - 1] if i > 0 else 0.0
        hi = None
        for j in range(i, n):
            if starts[j] is not None and j > i:
                hi = starts[j]
                break
        if hi is None:
            for j in range(i, n):
                if ends[j] is not None:
                    hi = ends[j]
                    break
        if hi is None:
            hi = float(duration) if duration else lo + 60.0
        gap_run = list(range(i, n))
        # 连续未定段一起分
        run = []
        for j in gap_run:
            if starts[j] is None or ends[j] is None:
                run.append(j)
            else:
                break
        tw = sum(weight(normalize_type(items[j][0])) for j in run)
        cur = lo
        span_total = hi - cur
        for j in run:
            span = weight(normalize_type(items[j][0])) / tw * span_total
            if starts[j] is None:
                starts[j] = cur
            if ends[j] is None:
                ends[j] = min(cur + span, hi)
            cur = ends[j]
        break

    # 3) 末段 end 兜底
    if ends[-1] is None and duration:
        ends[-1] = float(duration)

    fixed = []
    prev_end = 0.0
    for i, (lb, _, _) in enumerate(items):
        st = starts[i] if starts[i] is not None else prev_end
        if i > 0 and st < prev_end:
            st = prev_end
        en = ends[i]
        if en is None or en <= st:
            en = st + weight(normalize_type(lb)) * 10.0
        fixed.append((lb, round(float(st), 3), round(float(en), 3)))
        prev_end = en
    return fixed


def build_sections(items, rules=None, song="untitled", audio=None, fps=30, bpm=None,
                   transition_frames=8):
    """[(label,start,end)] -> sections.json 兼容 dict；非法 energy 直接拒绝。"""
    rules = {**(DEFAULT_RULES), **(rules or {})}
    counters = {}
    sections = []
    for label, st, en in items:
        t = normalize_type(label)
        counters[t] = counters.get(t, 0) + 1
        idx = counters[t]
        sec_id = t.capitalize() if idx == 1 else "%s%d" % (t.capitalize(), idx)
        r = rules.get(t, {"cam": None, "light": "neutral", "template": "medium"})
        sections.append({
            "id": sec_id, "label": label.upper(), "start": float(st), "end": float(en),
            "cam": r.get("cam"), "light": r.get("light"), "template": r.get("template"),
            "energy": r.get("energy", 5),
        })
    data = {
        "song": song, "audio": audio, "fps": fps, "bpm": bpm,
        "transition_frames": transition_frames, "sections": sections,
    }
    errs = sections_contract.validate(data)
    if errs:
        raise ValueError("sections invalid: %s" % "; ".join(errs))
    return data


def generate_beats(fps, bpm, total_frames):
    """按 bpm 均匀网格生成拍点帧号 (0..total_frames, 含首尾)。

    纯函数, P1-2 节拍级卡点数据源。bpm 无效时返回 None。
    """
    try:
        fps = float(fps); bpm = float(bpm)
        total = int(total_frames)
    except (TypeError, ValueError):
        return None
    if fps <= 0 or bpm <= 0 or total <= 0:
        return None
    interval = fps * 60.0 / bpm
    beats = []
    f = 0
    while f <= total:
        beats.append(f)
        f = int(round(len(beats) * interval))
    return {"bpm": bpm, "frame_interval": interval, "beats": beats}


def attach_measured_beats(d, plan):
    """把 detect_bpm.py 的实测节拍计划写进 sections dict。

    plan 为 detect_bpm.build_plan 产物：{"bpm", "fps", "beats":[{"marker","frame"}]}。
    输出格式与 generate_beats 一致，供 split_shots / s09_camera 直接消费。
    sections 已有 "beats" 时不覆盖（实测优先由调用方决定是否清掉旧值）。
    """
    if not isinstance(d, dict) or not isinstance(plan, dict) or "beats" in d:
        return d
    try:
        bpm = float(plan["bpm"])
    except (KeyError, TypeError, ValueError):
        return d
    frames = sorted(int(b["frame"]) for b in plan.get("beats", [])
                    if isinstance(b, dict) and "frame" in b)
    if bpm <= 0 or not frames:
        return d
    fps = float(d.get("fps") or plan.get("fps") or 30)
    d["bpm"] = round(bpm, 2)
    d["beats"] = {"bpm": d["bpm"],
                  "frame_interval": fps * 60.0 / bpm,
                  "beats": frames}
    return d


def attach_beats(d):
    """在 sections dict 上统一附加可选 "beats" 字段 (若 bpm 可用)。"""
    if not isinstance(d, dict) or "beats" in d or d.get("bpm") is None:
        return d
    secs = d.get("sections") or []
    if not secs:
        return d
    fps = d.get("fps", 30)
    total = int(round(float(secs[-1]["end"]) * fps))
    d["beats"] = generate_beats(fps, d["bpm"], total)
    return d


def parse_any(text, duration=None, song="untitled", audio=None, fps=30, bpm=None,
              transition_frames=8, rules=None, fmt=None):
    fmt = fmt or detect_format(text)
    if fmt == "json":
        items = parse_json_struct(text)
    elif fmt == "csv":
        items = parse_csv(text)
    else:
        items = parse_lyrics(text)
    items = fill_missing_times(items, duration=duration)
    return build_sections(items, rules=rules, song=song, audio=audio, fps=fps,
                          bpm=bpm, transition_frames=transition_frames)


def cli():
    ap = argparse.ArgumentParser(description="通用音乐结构解析: Suno -> sections.json")
    ap.add_argument("input", help="歌词文本 / CSV / JSON 文件路径")
    ap.add_argument("--out", help="输出 sections.json 路径 (缺省打印到 stdout)")
    ap.add_argument("--song", default="untitled")
    ap.add_argument("--audio", default=None)
    ap.add_argument("--duration", type=float, help="歌曲总时长(秒), 无时间戳时必需")
    ap.add_argument("--fps", type=int, choices=(30,), default=30,
                    help="固定 30fps (工程全链路统一, 见分镜与音视频对齐规范)")
    ap.add_argument("--bpm", type=float, default=None)
    ap.add_argument("--transition-frames", type=int, default=8)
    ap.add_argument("--rules", help="类型规则覆盖 JSON (energy 只接受 1-5, 越界即失败)")
    ap.add_argument("--format", choices=("lyrics", "csv", "json"), help="强制输入格式")
    ap.add_argument("--check", action="store_true", help="打印帧表并校验 sections")
    args = ap.parse_args()

    text = open(args.input, encoding="utf-8").read()
    rules = json.load(open(args.rules, encoding="utf-8")) if args.rules else None
    try:
        d = parse_any(text, duration=args.duration, song=args.song, audio=args.audio,
                      fps=args.fps, bpm=args.bpm, transition_frames=args.transition_frames,
                      rules=rules, fmt=args.format)
    except ValueError as e:
        print("VALIDATE FAILED: %s" % e)
        sys.exit(1)
    d = attach_beats(d)
    errs = sections_contract.validate(d)
    if errs:
        print("VALIDATE FAILED:")
        for e in errs:
            print("  - " + e)
        sys.exit(1)
    out = json.dumps(d, ensure_ascii=False, indent=2)
    if args.check:
        print(sections_contract.frame_table(d))
        print("validate: OK")
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(out + "\n")
        print("written: %s" % args.out)
    else:
        print(out)


if __name__ == "__main__":
    cli()
