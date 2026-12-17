# -*- coding: utf-8 -*-
"""验收: /Game/MV/Sequences/<MV>/Sections 下每个 SEC_* 不是"空序列"。

判定标准 (针对子序列的局部时间轴语义):
  1. playback_start == 0 且 playback_end == 该段在 master SubTrack 上的长度
     (段长 = end_frame - max(0, start_frame - transition_frames))
  2. CameraCut 轨至少 1 个 section, 且覆盖 0..playback_end (段内相对帧)
  3. 存在该段指定机位的 Possessable 绑定

结果写 log/<日期>/_verify_sections_not_empty_<HHMMSS>.txt,
首行 TOTAL=PASS / TOTAL=FAIL, 供 commandlet 环境读取 (日志输出不可靠)。

用法:
  UnrealEditor-Cmd.exe <uproject> -run=pythonscript -script=<本文件> -nullrhi -unattended -nopause
"""
import os as _os
import sys as _sys
import time

_p = _os.path.dirname(_os.path.abspath(__file__))
while _p and not _os.path.isfile(_os.path.join(_p, "mv_log.py")):
    _q = _os.path.dirname(_p)
    if _q == _p:
        break
    _p = _q
if _p and _p not in _sys.path:
    _sys.path.insert(0, _p)

import unreal

from mv_common import SEQX, TRKX
from mv_sections import load, to_frames, section_seq_path

ROOT = _p
JSON = _os.path.join(ROOT, "workflow", "s01_preprod", "examples", "sections.json")
import mv_log
OUTDIR = mv_log.log_dir(stage="qa")  # 门禁从 <date>/qa/ 读，别写 <date>/ 再靠人工拷
OUT = _os.path.join(OUTDIR, "_verify_sections_not_empty_%s.txt" % time.strftime("%H%M%S"))

L = []


def p(s):
    L.append(str(s))


d = load(JSON)
transition = int(d.get("transition_frames", 0) or 0)
frames = {sid: (st, en) for sid, st, en in to_frames(d)}
all_ok = True

for sec in d["sections"]:
    sid = sec["id"]
    st, en = frames[sid]
    expected = en - max(0, st - transition)
    path = section_seq_path(d["song"], sid)
    seq = unreal.EditorAssetLibrary.load_asset(path)
    if seq is None:
        p("[FAIL] %-10s MISSING %s" % (sid, path))
        all_ok = False
        continue

    ps = SEQX.get_playback_start(seq)
    pe = SEQX.get_playback_end(seq)
    cuts = SEQX.find_tracks_by_type(seq, unreal.MovieSceneCameraCutTrack)
    cut_ranges = []
    for t in cuts:
        for s in list(TRKX.get_sections(t)):
            try:
                cut_ranges.append((int(s.get_start_frame()), int(s.get_end_frame())))
            except Exception:
                cut_ranges.append((-1, -1))
    bind_names = [b.get_name() for b in SEQX.get_bindings(seq)]

    c1 = (ps == 0 and pe == expected)
    # 覆盖口径: 允许多机位分切(多个 section), 只要求排序后首尾覆盖 0..expected 且段间无缝隙。
    # 旧口径要求第一个 cut 单段覆盖全程, 会把正常分切布局误判 FAIL。
    c2 = False
    if cut_ranges:
        rs = sorted(cut_ranges)
        c2 = rs[0][0] <= 1 and rs[-1][1] >= expected - 1
        if c2:
            for a, b in zip(rs, rs[1:]):
                if b[0] > a[1] + 1:  # 段间出现未覆盖缝隙
                    c2 = False
                    break
    c3 = (sec["cam"] in bind_names)
    ok = c1 and c2 and c3
    all_ok = all_ok and ok
    p("[%s] %-10s playback=%s..%s (expect 0..%d) cuts=%s expect_cam=%s bound=%s"
      % ("OK  " if ok else "FAIL", sid, ps, pe, expected, cut_ranges,
         sec["cam"], c3))

p("=" * 60)
p("TOTAL=%s" % ("PASS" if all_ok else "FAIL"))

with open(OUT, "w", encoding="utf-8") as f:
    f.write("\n".join(L) + "\n")
unreal.log("[VERIFY] %s -> %s" % ("PASS" if all_ok else "FAIL", OUT))
print("[VERIFY] %s -> %s" % ("PASS" if all_ok else "FAIL", OUT))
