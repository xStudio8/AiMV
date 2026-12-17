# -*- coding: utf-8 -*-
"""解析 VMD 文件: 统计骨骼关键帧与运动幅度, 判断足IK是否有动画"""
import io
import os
import struct
import sys

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))),
    "Assets", "VMD", "侠客行-all.vmd")  # <工程>/Assets/VMD/侠客行-all.vmd
ENCODINGS = ["shift_jis", "utf-16-le", "utf-8"]


def read_name(raw):
    for enc in ENCODINGS:
        try:
            s = raw.split(b"\x00")[0].decode(enc)
            if s:
                return s
        except Exception:
            continue
    return repr(raw[:8])


def main():
    with open(PATH, "rb") as f:
        data = f.read()

    # 自适应头部: magic 可能为 27/30 字节, 名字可为 "uint32长度+名字" 或 20字节固定
    print("magic: %r" % data[:34])
    cands = []

    def try_candidate(o, label):
        try:
            (bc,) = struct.unpack_from("<I", data, o)
            if 0 < bc < 20_000_000:
                # 验证: 第一条记录的 frame_no 应该很小
                (fn,) = struct.unpack_from("<I", data, o + 4 + 15)
                if fn < 100000:
                    cands.append((o, label, bc))
        except Exception:
            pass

    for magic_end in (25, 27, 30):
        for mode in ("len", "fixed20"):
            if mode == "len":
                try:
                    (nlen,) = struct.unpack_from("<I", data, magic_end)
                    if nlen < 256:
                        try_candidate(magic_end + 4 + nlen, "magic%d+len" % magic_end)
                except Exception:
                    pass
            else:
                try_candidate(magic_end + 20, "magic%d+fixed20" % magic_end)
    if not cands:
        print("cannot locate bone section")
        return
    off, label, bc = cands[0]
    print("bone section at offset %d (%s), keyframes=%d" % (off, label, bc))

    (bone_count,) = struct.unpack_from("<I", data, off)
    off += 4
    print("bone keyframes: %d" % bone_count)

    frames = {}
    RECORD = 15 + 4 + 12 + 16 + 64  # name + frame + pos + quat + 插值参数
    for _ in range(bone_count):
        raw = data[off:off + 15]
        name = read_name(raw)
        (frame_no,) = struct.unpack_from("<I", data, off + 15)
        px, py, pz = struct.unpack_from("<3f", data, off + 19)
        qx, qy, qz, qw = struct.unpack_from("<4f", data, off + 31)
        off += RECORD
        frames.setdefault(name, []).append((frame_no, px, py, pz, qx, qy, qz, qw))

    def spread(vals, idx):
        xs = [v[idx] for v in vals]
        return max(xs) - min(xs)

    interesting = ["左足ＩＫ", "右足ＩＫ", "センター", "グルーブ", "腰",
                   "左足D", "右足D", "左足", "右足", "左ひざD", "右ひざD",
                   "左足IK", "右足IK", "上半身", "全ての親"]
    print("total bones with keys: %d" % len(frames))
    print("bone list head: %s" % sorted(frames.keys())[:30])

    for name in interesting:
        if name in frames:
            vals = frames[name]
            print("%-8s keys=%-5d  posSpread=(%.2f, %.2f, %.2f)"
                  % (name, len(vals), spread(vals, 1), spread(vals, 2), spread(vals, 3)))
        else:
            print("%-8s NOT FOUND" % name)

    # 足ＩＫ 前几个关键帧样例
    for name in ("左足ＩＫ", "右足ＩＫ", "センター"):
        if name in frames:
            vals = sorted(frames[name])[:3] + sorted(frames[name])[-3:]
            print("--- %s sample frames ---" % name)
            for v in vals:
                print("  frame=%d pos=(%.2f, %.2f, %.2f)" % (v[0], v[1], v[2], v[3]))


main()
