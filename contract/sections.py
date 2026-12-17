# -*- coding: utf-8 -*-
"""MV 段落数据层: 纯 Python, 不依赖 unreal。

模块功能：读取并校验 sections.json 段落表，提供秒→帧换算、镜头切分与帧表输出。
读取/校验 sections.json (歌曲段落单一事实源), 做秒->帧换算与重叠校验,
生成段序列命名。可被 mv_timeline.py (UE 侧) 复用, 也可命令行离线 --check。

设计依据: Docs/MV音乐短片管线架构设计.md 第 3/4 节。
"""
import json
import sys

# setup_mv_project.py 建出的 4 机位 (S3 校验用, 数据层只做集合校验)
# 与 setup_mv_project.py CAMERAS 一致: Wide / Close / Side / High
KNOWN_CAMS = {"MV_Cam_Wide", "MV_Cam_Close", "MV_Cam_Side", "MV_Cam_High"}
# light 色调枚举 (与 contract/light_presets.json 的 light_tone 兼容桥一致)
KNOWN_LIGHT_TONES = {"cold", "neutral", "warm"}


class SectionsError(Exception):
    pass


def load(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
    except FileNotFoundError:
        raise SectionsError("sections.json not found: %s" % path)
    except json.JSONDecodeError as e:
        raise SectionsError("invalid JSON in %s: %s" % (path, e))
    if not isinstance(d, dict):
        raise SectionsError("sections.json root must be an object")
    return d


def validate(d):
    """返回错误列表 (空=通过)。约束见设计文档第 3 节。"""
    errs = []
    for key in ("song", "audio", "fps", "sections"):
        if key not in d:
            errs.append("missing top-level field: %s" % key)
    if errs:
        return errs
    fps = d.get("fps")
    if not isinstance(fps, (int, float)) or fps <= 0:
        errs.append("fps must be positive number")
    elif int(fps) != 30:
        errs.append("fps must be 30 (工程全链路统一 30fps, 见分镜与音视频对齐规范)")
    fps_ok = isinstance(fps, (int, float)) and not isinstance(fps, bool) and fps > 0
    bpm = d.get("bpm")
    if bpm is not None and (not isinstance(bpm, (int, float)) or bpm <= 0):
        errs.append("bpm must be positive number")
    secs = d.get("sections")
    if not isinstance(secs, list) or not secs:
        errs.append("sections must be a non-empty list")
        return errs
    ids = []
    prev_end = 0.0
    for i, s in enumerate(secs):
        tag = "section[%d]" % i
        if not isinstance(s, dict) or "id" not in s or "start" not in s or "end" not in s:
            errs.append("%s missing id/start/end" % tag)
            continue
        ids.append(s["id"])
        try:
            st = float(s["start"])
            en = float(s["end"])
        except (TypeError, ValueError):
            errs.append("%s start/end not numeric" % tag)
            continue
        if st < 0:
            errs.append("%s start < 0" % tag)
        if en <= st:
            errs.append("%s end <= start" % tag)
        elif fps_ok and int(round(en * float(fps))) - int(round(st * float(fps))) < 1:
            errs.append("%s shorter than 1 frame at %s fps" % (tag, fps))
        if i == 0 and abs(st) > 1e-6:
            errs.append("%s first section must start at 0 (got %s)" % (tag, st))
        if i > 0 and st < prev_end - 1e-6:
            errs.append("%s overlaps previous (start %s < prev_end %s)" % (tag, st, prev_end))
        if i > 0 and st > prev_end + 1e-6:
            errs.append("%s gap: start=%.3f > 上一段 end=%.3f" % (tag, st, prev_end))
        prev_end = en
        cam = s.get("cam")
        if cam is not None and cam not in KNOWN_CAMS:
            errs.append("%s unknown cam '%s' (known: %s)" % (tag, cam, sorted(KNOWN_CAMS)))
        light = s.get("light")
        if light is not None and light not in KNOWN_LIGHT_TONES:
            errs.append("%s unknown light '%s' (known: %s)" % (tag, light, sorted(KNOWN_LIGHT_TONES)))
        energy = s.get("energy")
        if energy is not None and (not isinstance(energy, (int, float)) or isinstance(energy, bool)
                                   or not 1 <= energy <= 5):
            errs.append("%s energy must be a number in [1,5] (词表口径, 与 mv_tag_dictionary.csv 一致)" % tag)
    if len(ids) != len(set(ids)):
        dup = sorted({x for x in ids if ids.count(x) > 1})
        errs.append("duplicate section id: %s" % dup)
    # 可选 beats 字段 (P1-2 节拍网格): 存在时校验, 不存在时兼容现状
    if "beats" in d:
        b = d["beats"]
        tag = "beats"
        if not isinstance(b, dict):
            errs.append("%s must be an object" % tag)
        else:
            bbpm = b.get("bpm")
            if not isinstance(bbpm, (int, float)) or isinstance(bbpm, bool) or bbpm <= 0:
                errs.append("%s.bpm must be positive number" % tag)
            fi = b.get("frame_interval")
            if not isinstance(fi, (int, float)) or isinstance(fi, bool) or fi <= 0:
                errs.append("%s.frame_interval must be positive number" % tag)
            frames = b.get("beats")
            if not isinstance(frames, list) or not frames \
                    or not all(isinstance(x, int) and not isinstance(x, bool) for x in frames):
                errs.append("%s.beats must be a non-empty list of ints" % tag)
            else:
                if frames[0] != 0:
                    errs.append("%s.beats must start at 0" % tag)
                if any(y <= x for x, y in zip(frames, frames[1:])):
                    errs.append("%s.beats must be strictly increasing" % tag)
                total = int(round(float(d["sections"][-1]["end"]) * int(d["fps"])))
                if frames[-1] > total:
                    errs.append("%s.beats last frame %d exceeds total %d" % (tag, frames[-1], total))
    return errs


def to_frames(d):
    fps = int(d["fps"])  # 调用方须保证整 fps（工程统一 30）, 非整 fps 会在此截断
    out = []
    for s in d["sections"]:
        st = int(round(float(s["start"]) * fps))
        en = int(round(float(s["end"]) * fps))
        out.append((s["id"], st, en))
    return out


def section_length_frames(d, st, en):
    """段落子序列的局部时间轴长度 = master SubTrack 上该 section 的长度。

    master 上 section 范围 = [max(0, st - transition), en]; 子序列是独立
    LevelSequence, 播放时从自身 0 帧开始, 因此长度必须与之相等, 段内内容
    也必须用「相对帧」(0..length), 不能用整曲绝对帧。
    """
    transition = int(d.get("transition_frames", 0) or 0)
    return int(en) - max(0, int(st) - transition)


def frame_table(d):
    rows = []
    rows.append("SECTION   LABEL               START(s)  END(s)   START(f)  END(f)   DUR(f)")
    rows.append("-" * 70)
    for s, (sid, st, en) in zip(d["sections"], to_frames(d)):
        rows.append("%-9s %-19s %7.1f %7.1f  %7d  %7d  %6d" % (
            sid, s.get("label", ""), float(s["start"]), float(s["end"]), st, en, en - st))
    rows.append("-" * 70)
    fps = int(d["fps"])
    total = int(round(float(d["sections"][-1]["end"]) * fps))
    rows.append("TOTAL = %d frames (song %.1fs @%dfps)" % (total, float(d["sections"][-1]["end"]), fps))
    return "\n".join(rows)


def snap_frames(frames, beat):
    """镜头长度对齐到节拍倍数 (四舍五入, 至少 1 拍)。"""
    n = max(1, int(round(frames / beat)))
    return n * beat


def split_shots(length, beats_per_shot, beat, beats=None, sec_start=0.0):
    """纯函数: 计算一个 section 内的镜头切分, 返回 [(f0, f1)] 本地帧列表。

    P1-2 节拍级卡点: 供 _camera_shots_editor (编辑器 dolly) 与
    mv_pipeline_sections_fill (无头 CameraCut) 复用, 不依赖 unreal。

    不变量 (beats_per_shot > 0 时):
      - 每镜头长度 == beats_per_shot * beat (浮点容差 1e-6), 末镜头为余数;
      - 镜头数 = ceil(length / (beats_per_shot * beat));
      - beats 只用于把每个切点吸附到最近真实拍点 (偏差 < 半拍才吸附,
        否则保留理想均匀位置), 不改变镜头数与镜头长度。
    - beats 缺失: 纯均匀网格 (snap_frames 对齐, 超限取 max_len)。
    - beats_per_shot <= 0: 整段单镜头。
    """
    import math
    length = float(length)
    if length <= 0:
        # 零/负长度段: 返回空列表 (下游不会产生零长 section)
        return []
    if beats_per_shot <= 0 or beat <= 0:
        return [(0.0, length)]
    max_len = beats_per_shot * beat
    n = max(1, int(math.ceil(length / max_len - 1e-9)))
    ideal = [min(i * max_len, length) for i in range(n + 1)]
    ideal[-1] = length
    if beats:
        local = sorted(set(float(b) - float(sec_start) for b in beats))
        half = beat * 0.5
        pts = [ideal[0]]
        for i in range(1, n):  # 内部切点吸附, 首尾固定 0/length
            b = ideal[i]
            # 在 local 中二分找最近拍点
            lo, hi = 0, len(local)
            while lo < hi:
                mid = (lo + hi) // 2
                if local[mid] < b:
                    lo = mid + 1
                else:
                    hi = mid
            best = None
            for cand in (lo - 1, lo):
                if 0 <= cand < len(local):
                    c = local[cand]
                    if best is None or abs(c - b) < abs(best - b):
                        best = c
            if best is not None and abs(best - b) < half and pts[0] < best < length:
                b = best
            if b > pts[-1]:  # 吸附后保持严格递增
                pts.append(b)
            else:
                pts.append(ideal[i])
        pts.append(length)
    else:
        pts = ideal
    return [(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]


def section_seq_name(song, sec_id):
    return "SEC_%s" % sec_id


def model_name_from_mesh(char_mesh):
    """与 mv_pipeline.derive_master_seq 同语义: 去 SKM_/SK_ 前缀与 _Apose 后缀。"""
    name = char_mesh.rsplit("/", 1)[-1]
    low = name.lower()
    if low.endswith("_apose"):
        name = name[:-len("_apose")]
        low = name.lower()
    if low.startswith("skm_"):
        name = name[4:]
    elif low.startswith("sk_"):
        name = name[3:]
    return name


def master_seq_path(song, char_mesh):
    return "/Game/MV/Sequences/%s/Sections/MV_Master_%s" % (song, model_name_from_mesh(char_mesh))


def section_seq_path(song, sec_id):
    return "/Game/MV/Sequences/%s/Sections/SEC_%s" % (song, sec_id)


def cli():
    import argparse
    p = argparse.ArgumentParser(description="check MV sections.json")
    p.add_argument("--check", "--json", dest="path", required=True, help="path to sections.json")
    args = p.parse_args()
    d = load(args.path)
    errs = validate(d)
    if errs:
        print("VALIDATION FAILED:")
        for e in errs:
            print("  - " + e)
        sys.exit(1)
    print(frame_table(d))
    print("\nOK: %d sections (master derived later from CHAR_MESH)" % len(d["sections"]))


if __name__ == "__main__":
    cli()
