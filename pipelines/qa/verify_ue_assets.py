# -*- coding: utf-8 -*-
"""UE 侧音乐 MV 资产端到端校验（commandlet 只读，结果写文件）。

与 verify_mv_pipeline.py 互补：那个查磁盘/配置，这个在引擎里真正 load_asset，
逐个阶段检查 UE 资产的内容：
  1 素材/动画  : 模型、舞蹈动画、VMD 相机序列、骨架一致性
  2 时序/编排  : Master 播放范围与 SubTrack、7 个 SEC_* 局部时间轴与相机剪辑
  3 组装/渲染  : 音乐 SoundWave、舞台地图、渲染序列、MRQ 类可用性

结果: Saved/MV/Log/<YYYYMMDD>/MVPipe_UEAssets_result_<HHMMSS>.txt
用法:
  UnrealEditor-Cmd.exe <uproject> -run=pythonscript -script=<本文件> -nullrhi -unattended -nopause
"""
import ast
import io
import os
import sys
import time

import unreal

HERE = os.path.dirname(os.path.abspath(__file__))
MV_ROOT = os.path.dirname(HERE)
if MV_ROOT not in sys.path:
    sys.path.insert(0, MV_ROOT)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from mv_common import SEQX, TRKX
from mv_paths import scene
from mv_sections import load, to_frames, section_seq_path, section_length_frames
from _verify_common import make_helpers

import mv_log
OUTDIR = mv_log.log_dir()
OUT = os.path.join(OUTDIR, "MVPipe_UEAssets_result_%s.txt" % time.strftime("%H%M%S"))

L, FAILS = [], []


def _record(ok, stage, label):
    if not ok:
        FAILS.append("%s/%s" % (stage, label))


p, chk, safe = make_helpers(L, _record, 9, 40)


def cfg_dicts(path):
    out = {}
    with io.open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read(), path)
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id.startswith("CONFIG_"):
                    try:
                        out[t.id] = ast.literal_eval(node.value)
                    except Exception:
                        pass
    return out


CFGS = cfg_dicts(os.path.join(MV_ROOT, "mv_pipeline.py"))
CM = CFGS.get("CONFIG_MMD", {})
CU = CFGS.get("CONFIG_UE", {})
SJ = load(os.path.join(MV_ROOT, "workflow", "s01_preprod", "examples", "sections.json"))
MASTERS = [
    "/Game/MV/Sequences/彩虹节拍/MV_Master_Fritia",
    "/Game/MV/Sequences/彩虹节拍/Sections/MV_Master_lanruo",
]


def load_obj(game):
    return safe(lambda: unreal.EditorAssetLibrary.load_asset(game))


def klass(obj):
    return safe(lambda: obj.get_class().get_name(), "?")


p("=" * 78)
p("UE 资产端到端校验  %s" % time.strftime("%Y-%m-%d %H:%M:%S"))
p("=" * 78)

# ------------------------------------------------ 1 素材 / 动画
p()
p("-- 阶段 1/2  素材与动画资产 --")
paths = [
    ("舞台地图", scene("stage")),
    ("白膜预演地图", scene("block")),
    ("MMD 模型", CM.get("CHAR_MESH")),
    ("舞蹈动画", CM.get("DANCE_ANIM")),
    ("VMD 相机子序列", CM.get("CAM_SEQ")),
    ("音乐 SoundWave", CM.get("MUSIC")),
    ("UE 模型", CU.get("CHAR_MESH")),
    ("UE Master", CU.get("MASTER_SEQ")),
    ("LanRuo 模型", "/Game/Characters/NPR/LanRuo/lanruo_Apose"),
    ("VMD 舞蹈动画", "/Game/Characters/NPR/VMD/侠客行-all_bone_anim"),
]
objs = {}
for label, game in paths:
    o = load_obj(game) if game else None
    objs[label] = o
    chk(o is not None, "1-assets", label, "%s | %s" % (game, klass(o)))

mesh, anim = objs.get("MMD 模型"), objs.get("舞蹈动画")
if mesh and anim:
    ms = safe(lambda: mesh.get_editor_property("skeleton").get_path_name())
    as_ = safe(lambda: anim.get_editor_property("skeleton").get_path_name())
    chk(bool(ms) and ms == as_, "2-anim", "模型/动画 Skeleton 一致",
        "mesh=%s anim=%s" % (ms, as_))
else:
    chk(False, "2-anim", "模型/动画 Skeleton 一致", "资产加载失败")

cam = objs.get("VMD 相机子序列")
chk(cam is not None and "LevelSequence" in str(klass(cam)), "2-anim",
    "VMD 相机为 LevelSequence", klass(cam))

snd = objs.get("音乐 SoundWave")
dur = safe(lambda: float(snd.get_editor_property("duration")), None) if snd else None
chk(isinstance(dur, float) and abs(dur * 30 - 6426) <= 30, "3-timing",
    "音乐时长 ~214.2s",
    "%.3fs -> %d frames @30" % (dur, int(dur * 30)) if isinstance(dur, float)
    else "duration 不可读: %r" % dur)

# ------------------------------------------------ 2 编排
p()
p("-- 阶段 3/4  时序与编排 --")
for mp in MASTERS:
    seq = load_obj(mp)
    if seq is None:
        chk(False, "4-layout", "Master 可加载 " + mp.rsplit("/", 1)[-1], mp)
        continue
    ps = safe(lambda: SEQX.get_playback_start(seq))
    pe = safe(lambda: SEQX.get_playback_end(seq))
    subs = SEQX.find_tracks_by_type(seq, unreal.MovieSceneSubTrack)
    subsecs = []
    for t in subs:
        for s in list(TRKX.get_sections(t)):
            sub = safe(lambda: s.get_editor_property("sub_sequence"))
            subsecs.append(sub.get_path_name() if sub else None)
    cutsecs = []
    for t in SEQX.find_tracks_by_type(seq, unreal.MovieSceneCameraCutTrack):
        for s in list(TRKX.get_sections(t)):
            cutsecs.append((safe(lambda: int(s.get_start_frame()), -1),
                            safe(lambda: int(s.get_end_frame()), -1)))
    try:
        inventory = [(t.get_class().get_name(), len(list(TRKX.get_sections(t))))
                     for t in SEQX.get_tracks(seq)]
    except Exception:
        inventory = []
    binds = len(list(SEQX.get_bindings(seq)))
    short = mp.rsplit("/", 1)[-1]
    p("      [INFO] %s tracks=%s bindings=%d" % (short, inventory, binds))
    chk(pe is not None and int(pe) > 0, "4-layout", "Master 播放范围 " + short, "0..%s" % pe)
    # 两条 Master 的相机编排方式不同: Sections 版用 7 段 SubTrack,
    # MMD 版用 CameraCut 轨 (或 VMD 相机子序列); 有其一即算可渲染。
    chk(bool(subsecs) or bool(cutsecs), "4-layout", "Master 有相机编排 " + short,
        "sub=%d cut=%d %s" % (len(subsecs), len(cutsecs), cutsecs[:4]))
    # Sections 版 Master 用 7 段 SubTrack，MMD 版用 CameraCut 轨无 SubTrack：
    # 仅在有 SubTrack 时才核对引用完整性，避免把 MMD 版判 FAIL（与 163 行「有其一」口径一致）。
    if subsecs:
        chk(all(x for x in subsecs), "4-layout", "SubTrack 引用完整 " + short,
            "%d/%d" % (sum(1 for x in subsecs if x), len(subsecs)))

frames = {sid: (st, en) for sid, st, en in to_frames(SJ)}
for sec in SJ["sections"]:
    sid = sec["id"]
    st, en = frames[sid]
    expected = section_length_frames(SJ, st, en)
    seq = load_obj(section_seq_path(SJ["song"], sid))
    if seq is None:
        chk(False, "4-layout", "SEC_%s 可加载" % sid)
        continue
    ps = safe(lambda: SEQX.get_playback_start(seq))
    pe = safe(lambda: SEQX.get_playback_end(seq))
    cuts = []
    for t in SEQX.find_tracks_by_type(seq, unreal.MovieSceneCameraCutTrack):
        for s in list(TRKX.get_sections(t)):
            cuts.append((safe(lambda: int(s.get_start_frame()), -1),
                         safe(lambda: int(s.get_end_frame()), -1)))
    bind_names = [b.get_name() for b in SEQX.get_bindings(seq)]
    # 覆盖口径: 允许多机位分切(多个 cut section), 排序后首尾覆盖 0..expected 且无缝隙;
    # 旧口径要求第一个 cut 单段覆盖全程, 会把正常分切布局误判 FAIL。
    cov = False
    if cuts:
        rs = sorted(cuts)
        cov = rs[0][0] <= 1 and rs[-1][1] >= expected - 1
        if cov:
            for a, b in zip(rs, rs[1:]):
                if b[0] > a[1] + 1:
                    cov = False
                    break
    ok = (ps == 0 and pe == expected and cov
          and sec["cam"] in bind_names)
    chk(ok, "4-layout", "SEC_%s 非空" % sid,
        "playback=%s..%s expect=0..%d cuts=%s cam=%s" %
        (ps, pe, expected, cuts, sec["cam"] in bind_names))

# ------------------------------------------------ 3 渲染
p()
p("-- 阶段 5/6  组装与渲染 --")
rc_path = os.path.join(MV_ROOT, "workflow", "s11_render", "render_config.py")
# render_config 的 SEQUENCER_PATH = SONG_MASTER[MV_SONG] 是派生表达式，
# AST 常量扫描拿不到会恒判 FAIL；直接 exec 取真实值（含环境变量分支）。
rc = {}
try:
    ns = {"__file__": rc_path}
    exec(compile(io.open(rc_path, encoding="utf-8").read(), rc_path, "exec"), ns)
    for k in ("SEQUENCER_PATH", "MAP_PATH", "FRAME_RATE_NUM", "OUTPUT_FORMAT"):
        if k in ns:
            rc[k] = ns[k]
except Exception as e:
    p("      [INFO] render_config 执行失败: %s" % e)
for label, key in (("渲染序列", "SEQUENCER_PATH"), ("渲染地图", "MAP_PATH")):
    o = load_obj(rc.get(key)) if rc.get(key) else None
    chk(o is not None, "6-render", label, "%s | %s" % (rc.get(key), klass(o)))
chk(rc.get("FRAME_RATE_NUM") == 30, "6-render", "渲染帧率 = 30", str(rc.get("FRAME_RATE_NUM")))
chk(rc.get("OUTPUT_FORMAT") == "mp4", "6-render", "输出格式 mp4", str(rc.get("OUTPUT_FORMAT")))

mrq = [n for n in dir(unreal) if "MoviePipeline" in n]
p("      [INFO] MRQ 类可用数=%d (示例: %s)" % (len(mrq), mrq[:8]))

p()
p("=" * 78)
p("GENERATED=%s" % time.strftime("%Y-%m-%d %H:%M:%S"))
p("FAIL=%d" % len(FAILS))
p("TOTAL=%s" % ("PASS" if not FAILS else "FAIL"))
if FAILS:
    p("失败项: " + ", ".join(FAILS))
with io.open(OUT, "w", encoding="utf-8") as f:
    f.write("\n".join(L) + "\n")
unreal.log("[UEVERIFY] %s -> %s" % ("PASS" if not FAILS else "FAIL", OUT))
print("[UEVERIFY] %s -> %s" % ("PASS" if not FAILS else "FAIL", OUT))
# 旧版只有 print，没有非零退出码：commandlet 即使 FAIL 也 exit 0，
# 编排层无法用退出码判定，报告也从未落盘过（AGENTS.md 列为开放项）。
raise SystemExit(0 if not FAILS else 1)
