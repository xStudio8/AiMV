# -*- coding: utf-8 -*-
"""多歌曲资产正确性校验（UE commandlet，只读，不写任何资产）。

逐首歌检查：sections.json / 音乐 SoundWave 与时长 / 角色模型 /
Master 序列 / SEC_* 子序列数量与播放范围 / 段落 id 与 SEC 资产对应关系。
结果写 Saved/MV/Log/<date>/multi_song_asset_verify.txt。
"""
import io
import json
import os
import sys
import time

import unreal

PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # <工程根>
MV = os.path.join(PROJ, "Scripts", "MV")
QA = os.path.join(MV, "qa")
for _d in (QA, MV):
    if _d not in sys.path:
        sys.path.insert(0, _d)

from contract import sections as sec
from mv_common import SEQX
from _verify_common import make_helpers

EX = os.path.join(MV, "workflow", "s01_preprod", "examples")
import mv_log
OUTDIR = mv_log.log_dir(stage="qa")
OUT = os.path.join(OUTDIR, "multi_song_asset_verify.txt")
with io.open(os.path.join(MV, "contract", "outfit_map.json"), encoding="utf-8") as f:
    OUTFIT = json.load(f)
# outfit_map 里的 Fritia 路径是旧值；实际 UE 资产在 /Game/Characters/NPR/
MESH_FIX = {"/Game/Characters/MMD/Fritia/Fritia": "/Game/Characters/NPR/Fritia/Fritia"}
# 默认首任歌曲；可用环境变量 MV_SONGS 覆盖（逗号分隔）
SONGS = (os.environ.get("MV_SONGS") or "彩虹节拍,秦王破阵歌,青云之恋,最初的翅膀").split(",")
L = []
TOTAL = {"ok": 0, "fail": 0}


def _record(ok, song, label):
    if ok:
        TOTAL["ok"] += 1
    else:
        TOTAL["fail"] += 1


p, chk, safe = make_helpers(L, _record, 8, 38)


def exists(path):
    return bool(unreal.EditorAssetLibrary.does_asset_exist(path))


def short(path):
    """asset object path -> plain asset name (SEC_X.SEC_X -> SEC_X)."""
    return path.rsplit("/", 1)[-1].split(".")[0]


def load(path):
    return unreal.EditorAssetLibrary.load_asset(path) if exists(path) else None


p("=" * 84)
p("多歌曲资产正确性校验  %s" % time.strftime("%Y-%m-%d %H:%M:%S"))
p("=" * 84)

for song in SONGS:
    p()
    p("-- %s --" % song)
    jp = os.path.join(EX, "sections.json" if song == "彩虹节拍" else song + ".json")
    if not os.path.isfile(jp):
        chk(False, song, "sections.json", jp)
        continue
    try:
        d = sec.load(jp)
        errs = sec.validate(d)
    except Exception as e:
        chk(False, song, "sections.json 解析", repr(e))
        continue
    chk(not errs, song, "sections.json 校验", "%d 段, errs=%s" % (len(d.get("sections", [])), errs))
    if errs:
        continue

    fps = int(d["fps"])
    music = "/Game/MV/Music/%s音频" % song
    snd = load(music)
    chk(snd is not None, song, "音乐 SoundWave", music)
    dur = safe(lambda: float(snd.get_editor_property("duration"))) if snd else None
    expect = int(dur * fps) if isinstance(dur, float) else None
    chk(expect is not None and expect > 0, song, "音乐时长",
        "%.3fs -> %s frames @%d" % (dur if dur is not None else -1, expect, fps))

    raw_mesh = (OUTFIT.get(song) or {}).get("char_mesh", "")
    mesh_path = MESH_FIX.get(raw_mesh, raw_mesh)
    chk(exists(mesh_path), song, "角色模型", mesh_path)

    sroot = "/Game/MV/Sequences/%s" % song
    secroot = sroot + "/Sections"
    masters = [x for x in unreal.EditorAssetLibrary.list_assets(secroot, False, False)
               if "MV_Master" in short(x)]
    p("      [INFO] existing masters: %s" % [short(x) for x in masters])
    chk(bool(masters), song, "Master 序列存在", "%d 个" % len(masters))
    for mp in masters:
        m = load(mp)
        ps = safe(lambda: SEQX.get_playback_start(m))
        pe = safe(lambda: SEQX.get_playback_end(m))
        tr = safe(lambda: [(str(t.get_class().get_name())) for t in SEQX.get_tracks(m)], [])
        near = isinstance(pe, int) and expect is not None and abs(pe - expect) <= max(4, int(fps * 0.1))
        chk(near, song, "Master 帧范围 %s" % short(mp),
            "%s..%s expect~%s tracks=%s" % (ps, pe, expect, tr))

    secs = [short(x) for x in 
            unreal.EditorAssetLibrary.list_assets(secroot, False, False)
            if x.rsplit("/", 1)[-1].startswith("SEC_")]
    ids = [s["id"] for s in d["sections"]]
    # 大小写归一（Prechorus / PreChorus）便于对照
    norm = {x.lower(): x for x in secs}
    missing = [sid for sid in ids if ("sec_" + sid.lower()) not in norm]
    chk(not missing, song, "SEC_* 段落齐备",
        "json=%d existing=%d missing=%s" % (len(ids), len(secs), missing))
    bad_range = []
    for sid in ids:
        if ("sec_" + sid.lower()) not in norm:
            continue
        sq = load("%s/%s" % (secroot, norm["sec_" + sid.lower()]))
        a = safe(lambda: SEQX.get_playback_start(sq))
        b = safe(lambda: SEQX.get_playback_end(sq))
        if not isinstance(b, int) or b <= 0:
            bad_range.append((sid, a, b))
    chk(not bad_range, song, "SEC_* 播放范围有效", "bad=%s" % bad_range[:6])

p()
p("=" * 84)
p("TOTAL OK=%d FAIL=%d" % (TOTAL["ok"], TOTAL["fail"]))
with io.open(OUT, "w", encoding="utf-8") as f:
    f.write("\n".join(L) + "\n")
print("\n".join(L[-6:]))
unreal.log("[MULTIVERIFY] OK=%d FAIL=%d -> %s" % (TOTAL["ok"], TOTAL["fail"], OUT))


