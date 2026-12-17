# -*- coding: utf-8 -*-
"""预览帧像素验收：首/中/末帧角色可见、帧间有运动，并决定整段渲染门禁。

模块功能：纯标准库解码 8-bit PNG，抽样统计可见像素比例与帧间差异；
任何空舞台、帧数不足、帧间静止或报告 UNKNOWN/incomplete 都判 FAIL。
不依赖 PIL / numpy / unreal / bpy。
"""
import argparse
import collections
import json
import os
import struct
import sys
import zlib

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
CHANNELS = {0: 1, 2: 3, 4: 2, 6: 4}
VISIBLE_DELTA = 16
DEFAULT_MIN_VISIBLE = 0.01
DEFAULT_MOTION_THRESHOLD = 0.005
MAX_SAMPLES = 4096


def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _decode_png(path, max_samples=MAX_SAMPLES):
    """解码 8-bit PNG 并均匀抽样为 RGB 列表；非 8-bit 明确报错。"""
    with open(path, "rb") as f:
        data = f.read()
    if not data.startswith(PNG_SIGNATURE):
        raise ValueError("不是 PNG: %s" % path)
    pos = 8
    width = height = bit_depth = color_type = None
    idat = []
    while pos + 12 <= len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        tag = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if tag == b"IHDR":
            width, height, bit_depth, color_type, _, _, _ = struct.unpack(
                ">IIBBBBB", chunk[:13])
        elif tag == b"IDAT":
            idat.append(chunk)
        elif tag == b"IEND":
            break
    channels = CHANNELS.get(color_type)
    if not width or not height or bit_depth != 8 or channels is None:
        raise ValueError("不支持的 PNG 格式: %s (depth=%s color=%s)"
                         % (path, bit_depth, color_type))

    raw = zlib.decompress(b"".join(idat))
    stride = width * channels
    rows = []
    prev = bytearray(stride)
    pos = 0
    for _ in range(height):
        filter_type = raw[pos]
        pos += 1
        row = bytearray(raw[pos:pos + stride])
        pos += stride
        if filter_type not in (0, 1, 2, 3, 4):
            raise ValueError("未知 PNG filter=%d: %s" % (filter_type, path))
        for i in range(stride):
            a = row[i - channels] if i >= channels else 0
            b = prev[i]
            c = prev[i - channels] if i >= channels else 0
            if filter_type == 1:
                row[i] = (row[i] + a) & 0xff
            elif filter_type == 2:
                row[i] = (row[i] + b) & 0xff
            elif filter_type == 3:
                row[i] = (row[i] + ((a + b) >> 1)) & 0xff
            elif filter_type == 4:
                row[i] = (row[i] + _paeth(a, b, c)) & 0xff
        rows.append(row)
        prev = row

    count = width * height
    step = max(1, count // max_samples)
    samples = []
    for idx in range(0, count, step):
        y, x = divmod(idx, width)
        px = rows[y][x * channels:(x + 1) * channels]
        if channels >= 3:
            samples.append((int(px[0]), int(px[1]), int(px[2])))
        else:
            samples.append((int(px[0]), int(px[0]), int(px[0])))
        if len(samples) >= max_samples:
            break
    return samples


def collect_frames(folder):
    """按文件名排序收集预览 PNG；不足三帧由 verify_frames 判 FAIL。"""
    if not os.path.isdir(folder):
        return []
    return sorted(
        os.path.join(dirpath, name)
        for dirpath, _, names in os.walk(folder)
        for name in names
        if name.lower().endswith(".png"))


def _diff_ratio(left, right):
    if not left or not right or len(left) != len(right):
        return 0.0
    changed = 0
    for a, b in zip(left, right):
        if max(abs(a[i] - b[i]) for i in range(3)) > VISIBLE_DELTA:
            changed += 1
    return changed / float(len(left))


def verify_frames(frame_paths, min_visible=DEFAULT_MIN_VISIBLE,
                  motion_threshold=DEFAULT_MOTION_THRESHOLD):
    """返回 verdict / 帧统计 / 问题列表；首中末帧按传入顺序解释。"""
    paths = [str(p) for p in (frame_paths or [])]
    result = {
        "verdict": "FAIL",
        "frames": [],
        "problems": [],
        "motion_ratio": 0.0,
        "motion_pairs": {},
    }
    if len(paths) < 3:
        result["problems"].append(
            "预览帧数不足：需要首/中/末至少 3 帧，实际 %d" % len(paths))

    samples = []
    for path in paths:
        try:
            pixels = _decode_png(path)
        except Exception as exc:
            result["problems"].append("帧解码失败: %s (%s)" % (path, exc))
            samples.append([])
            continue
        if not pixels:
            result["problems"].append("帧无像素: %s" % path)
            samples.append([])
            continue
        background = collections.Counter(pixels).most_common(1)[0][0]
        visible = sum(
            1 for px in pixels
            if max(abs(px[i] - background[i]) for i in range(3)) > VISIBLE_DELTA
        ) / float(len(pixels))
        result["frames"].append({
            "path": path,
            "visible_ratio": round(visible, 6),
            "background": list(background),
        })
        samples.append(pixels)
        if visible < min_visible:
            result["problems"].append(
                "空舞台或角色不可见: %s 可见像素比例 %.4f < %.4f"
                % (path, visible, min_visible))

    if len(samples) >= 3:
        pairs = {"first_mid": _diff_ratio(samples[0], samples[1]),
                 "mid_last": _diff_ratio(samples[1], samples[2]),
                 "first_last": _diff_ratio(samples[0], samples[2])}
        result["motion_pairs"] = pairs
        result["motion_ratio"] = round(max(pairs.values()), 6)
        if result["motion_ratio"] < motion_threshold:
            result["problems"].append(
                "帧间无运动: 最大差异 %.4f < %.4f"
                % (result["motion_ratio"], motion_threshold))

    result["verdict"] = "PASS" if not result["problems"] else "FAIL"
    return result


def render_gate_decision(report, qa_result):
    """整段渲染门禁：报告必须是完整 PASS 且像素验收也必须 PASS。"""
    problems = []
    if not isinstance(report, dict):
        problems.append("报告不是 JSON 对象")
    else:
        if report.get("schema") != "mv-report/v1":
            problems.append("报告 schema 不是 mv-report/v1")
        if report.get("schema_version") != 1:
            problems.append("报告 schema_version 不是 1")
        if not report.get("run_complete"):
            problems.append("报告 run_complete 不为真")
        if not report.get("full_coverage"):
            problems.append("报告 full_coverage 不为真")
        verdict = str(report.get("verdict", "UNKNOWN")).upper()
        if verdict != "PASS":
            problems.append("报告 verdict=%s，只允许 PASS" % verdict)
        for problem in report.get("_verify_problems") or []:
            problems.append("报告验证: %s" % problem)

    qa = qa_result or {}
    if str(qa.get("verdict", "UNKNOWN")).upper() != "PASS":
        problems.append("像素验收未 PASS，禁止整段渲染")
        for item in qa.get("problems") or []:
            problems.append("像素: %s" % item)

    return {"allowed": not problems, "problems": problems}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Verify preview frame pixels")
    parser.add_argument("preview_dir", help="directory containing preview PNG frames")
    parser.add_argument("--report", help="optional JSON report path")
    parser.add_argument("--min-visible", type=float, default=DEFAULT_MIN_VISIBLE)
    parser.add_argument("--motion-threshold", type=float,
                        default=DEFAULT_MOTION_THRESHOLD)
    args = parser.parse_args(argv)

    result = verify_frames(collect_frames(args.preview_dir),
                           min_visible=args.min_visible,
                           motion_threshold=args.motion_threshold)
    print("[RENDER_QA] %s frames=%d motion=%.4f"
          % (result["verdict"], len(result["frames"]), result["motion_ratio"]))
    for problem in result["problems"]:
        print("  [FAIL] %s" % problem)
    if args.report:
        folder = os.path.dirname(os.path.abspath(args.report))
        os.makedirs(folder, exist_ok=True)
        with open(args.report, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
    return 0 if result["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
