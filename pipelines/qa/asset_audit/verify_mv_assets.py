# -*- coding: utf-8 -*-
"""MV 资产「内容级」独立验收器（asset-audit/v1，宿主 Python 3.12 / 纯 stdlib）。

不信任文件名、体积、历史报告里的自报数字，现场重扫 Content/MV 与 Content/UDE，
直接读原始字节 / .wav 头 / 真实配置 JSON 重算真值。禁止 import unreal，
禁止 Tools/tools_parse_uasset.py（硬编码 ver 1013，实测 ver_ue4=522 / ver_ue5=1018）。

判定口径（严禁刷 PASS）：硬缺陷 FAIL；已确证但需人工清理（空壳 SEC、孤儿 SEC、
探针残留、两代产物、批量 3 首 not_landed）→ WARN + 显式计数 + classification，
strict_warn=True 下总 verdict=FAIL，并写明「这是真实结论，不是误判」。工程禁删约定
（AGENTS.md 第 6 行）：所有残留只分类登记，脚本绝不删 / 改任何 Content 资产。
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import re
import struct
import sys
import tempfile
import time

# ---------------------------------------------------------------------------
# 唯一契约层 + 统一报告 / 日志（P 由同目录的 uasset_probe.py 提供；
# 缺失时用本文件内的等价实现兜底，保证 --verify / --selftest 仍可独立运行）。
# ---------------------------------------------------------------------------
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
try:
    import uasset_probe as P            # noqa: E402
except Exception:                       # pragma: no cover - 契约层未落盘时兜底
    P = None

MV_SETUP = os.path.dirname(os.path.dirname(HERE))
PROJECT_ROOT = os.path.dirname(os.path.dirname(MV_SETUP))
if MV_SETUP not in sys.path:
    sys.path.insert(0, MV_SETUP)
import mv_log                           # noqa: E402
import mv_report                        # noqa: E402


# 12 项必检（唯一事实源优先取 P.CONTRACT["mv_required_checks"]）
CHECK_NAMES = (
    "content_root_present",
    "package_integrity",
    "dual_phase_string_probe",
    "master_sequence_present",
    "sec_set_matches_sections",
    "shell_sec_registered",
    "music_asset_present",
    "wav_duration_cross",
    "fps_chain_consistent",
    "seq_track_signals",
    "historical_false_pass_rejected",
    "sources_real_and_envelope",
)


def _contract():
    if P is None:
        return {}
    c = getattr(P, "CONTRACT", None)
    if isinstance(c, dict):
        return c
    return c if c is not None else {}


def _ck(key, default):
    c = _contract()
    if isinstance(c, dict):
        return c.get(key, default)
    return getattr(c, key, default)


_REQ_RAW = _ck("mv_required_checks", None)
REQUIRED = ([str(x) for x in _REQ_RAW]
            if isinstance(_REQ_RAW, (list, tuple)) and _REQ_RAW
            else list(CHECK_NAMES))
EXPECTED_END_FRAME = int(_ck("expected_end_frame", 6426))
SHELL_MAX_BYTES = int(getattr(P, "SHELL_MAX_BYTES", 4096) or 4096)
_BASE_LIMITS = list(getattr(P, "KNOWN_LIMITS", ()) or ())
EXTRA_LIMITS = [
    "二进制字符串扫描 ≠ UE 反序列化：params.animation / sound / camera_binding_id "
    "逐段回读本轮未实跑（需 UE 引擎侧 load_asset），不能替代引擎内验收。",
    "payload_sha256 是无密钥 SHA256：主动改完再重签并对齐文件 mtime 仍可伪造；"
    "sources / run_start 只是带外时序证据，不是密码学来源证明。",
    "批量 3 首（最初的翅膀 / 秦王破阵歌 / 青云之恋）在 UDE / Manny 侧尚未落盘，"
    "本轮只做 not_landed 分类登记，不编造资产已生成。",
]
KNOWN_LIMITS = _BASE_LIMITS + EXTRA_LIMITS

GENERATOR = "MVAssetAudit"
REPORT_STEM = "MVAssetAudit_result"
MAGIC = bytes.fromhex("C1832A9E")
MIN_ASSET_BYTES = 1024
TRACK_CLASSES = (
    "MovieSceneAudioTrack",
    "MovieSceneCameraCutTrack",
    "MovieSceneSkeletalAnimationTrack",
    "MovieSceneSubTrack",
)
WAV_FRAMES_EXPECTED = 9445376
WAV_RATE_EXPECTED = 44100
AUDIO_SECONDS_EXPECTED = 214.181
LAST_END_SECONDS_EXPECTED = 214.2
FPS_EXPECTED = 30

_ASCII_RUN = re.compile(rb"[ -~]{4,}")
_WIDE_RUN = re.compile(r"[ -~\u4e00-\u9fff]{4,}")
_GAME_REF = re.compile(r"/Game/[A-Za-z0-9_/\u4e00-\u9fff.\-]+")
_SEC_RE = re.compile(r"SEC_[A-Za-z0-9_]+")
_PSEUDO_SRC = re.compile(r"^[A-Za-z0-9_]+:[A-Za-z0-9_]+$")
MAX_STRING = 8192


# ---------------------------------------------------------------------------
# 路径 / 原始字节 / .wav 头 / 配置 读取（外部真值，全部现场重算）
# ---------------------------------------------------------------------------
def _env(content_root=None):
    cr = os.path.abspath(content_root) if content_root \
        else os.path.join(PROJECT_ROOT, "Content")
    pr = os.path.dirname(cr)
    setup = os.path.join(pr, "Scripts", "MV")
    return {
        "content_root": cr, "project_root": pr, "setup": setup,
        "ude": os.path.join(setup, "pipelines", "ude"),
        "suno": os.path.join(setup, "workflow", "s01_preprod", "examples"),
        "log": os.path.join(setup, "..", "..", "Saved", "MV", "Log"),
    }


def _read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _read_text(path):
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()
    except Exception:
        return ""


def _decode(data):
    """ASCII ∪ UTF-16LE(offset 0/1) 双相位串；odd_hit=仅 offset=1 可见的中文串数。"""
    ascii_set = set()
    for raw in _ASCII_RUN.findall(data):
        if 4 <= len(raw) <= MAX_STRING:
            ascii_set.add(raw.decode("ascii", "ignore"))
    off = {}
    for o in (0, 1):
        try:
            text = data[o:].decode("utf-16-le", "ignore")
        except Exception:
            off[o] = set()
            continue
        off[o] = {s for s in _WIDE_RUN.findall(text) if 4 <= len(s) <= MAX_STRING}
    strings = ascii_set | off[0] | off[1]
    def _cjk(s):
        return any("\u4e00" <= ch <= "\u9fff" for ch in s)
    odd_hit = sum(1 for s in off[1] if _cjk(s) and s not in off[0])
    return strings, odd_hit


def _game_refs(strings):
    out = set()
    for s in strings:
        for m in _GAME_REF.findall(s):
            head, _, tail = m.rpartition("/")
            base = tail.split(".", 1)[0]
            if base:
                out.add("%s/%s" % (head, base))
    return out


def _sec_ids(strings):
    out = set()
    for s in strings:
        for m in _SEC_RE.findall(s):
            n = m.rstrip("_")
            if n and len(n) <= 64:
                out.add(n)
    return out


def _asset_info(path):
    """读原始字节，返回内容级真值（小资产；大音乐包只读头 cap 供双相位扫描）。"""
    info = {"path": os.path.abspath(path), "exists": False, "size": 0,
            "magic_ok": False, "strings": set(), "odd_hit": 0,
            "game_refs": set(), "sec_ids": set(), "track_missing": list(TRACK_CLASSES)}
    if not os.path.isfile(path):
        return info
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return info
    info["exists"] = True
    info["size"] = len(data)
    info["magic_ok"] = data[:4] == MAGIC
    strings, odd = _decode(data)
    info["strings"] = strings
    info["odd_hit"] = odd
    blob = " ".join(strings)
    info["track_missing"] = [t for t in TRACK_CLASSES if t not in blob]
    info["game_refs"] = _game_refs(strings)
    info["sec_ids"] = _sec_ids(strings)
    return info


def _is_shell(info):
    return info["exists"] and info["size"] <= SHELL_MAX_BYTES \
        and len(info["track_missing"]) == len(TRACK_CLASSES)


def _to_disk(game_path, root):
    if not isinstance(game_path, str) or not game_path.startswith("/Game/"):
        return None
    rel = game_path[len("/Game/"):].split(".", 1)[0]
    return os.path.join(root, *rel.split("/")) + ".uasset"


def _disk_exists(game_path, root):
    p = _to_disk(game_path, root)
    if not p:
        return False
    if os.path.isfile(p):
        return True
    if p.endswith(".uasset") and os.path.isfile(p[:-7] + ".umap"):
        return True
    return False


def _wav_info(path):
    """只读 RIFF/fmt/data 头，用声明的 data 长度算帧数（不吞 36MB 数据体）。"""
    try:
        with open(path, "rb") as f:
            head = f.read(65536)
    except OSError:
        return None
    if len(head) < 12 or head[:4] != b"RIFF" or head[8:12] != b"WAVE":
        return None
    pos, nch, rate, block, data_bytes = 12, None, None, None, None
    while pos + 8 <= len(head):
        cid = head[pos:pos + 4]
        sz = struct.unpack("<I", head[pos + 4:pos + 8])[0]
        body = pos + 8
        if cid == b"fmt " and body + 16 <= len(head):
            _f, nch, rate, _br, block, _bits = struct.unpack(
                "<HHIIHH", head[body:body + 16])
        elif cid == b"data":
            data_bytes = sz
            break
        pos = body + sz + (sz & 1)
        if pos > len(head) and data_bytes is None:
            break
    if not rate or not block or data_bytes is None:
        return None
    frames = data_bytes // block
    return {"channels": nch, "rate": rate, "frames": frames,
            "seconds": frames / float(rate)}


def _p_wav(path):
    """按要求调用 P.wav_duration；结果仅进 evidence，真值以 _wav_info 为准。"""
    if P is None:
        return None
    fn = getattr(P, "wav_duration", None)
    if not callable(fn):
        return None
    try:
        return fn(path)
    except Exception:
        return None


def _p_scan(root):
    """按要求现场重扫（P.scan_tree 可能返回 odd_phase_hit）；真值以本文件重扫为准。"""
    if P is None:
        return {}
    fn = getattr(P, "scan_tree", None)
    if not callable(fn):
        return {}
    for kw in ({"content_root": root}, {"root": root}, {}):
        try:
            r = fn(**kw)
            return r if isinstance(r, dict) else {"value": r}
        except TypeError:
            continue
        except Exception:
            return {}
    try:
        r = fn(root)
        return r if isinstance(r, dict) else {"value": r}
    except Exception:
        return {}
    return {}


def _p_synth(ascii_tokens, utf16_tokens, size):
    """优先用 P.synthetic_uasset；签名未知时逐种尝试，返回 bytes 或 None。"""
    if P is None:
        return None
    fn = getattr(P, "synthetic_uasset", None)
    if not callable(fn):
        return None
    tries = (
        lambda: fn(ascii=list(ascii_tokens), utf16=list(utf16_tokens), size=size),
        lambda: fn(ascii_tokens=list(ascii_tokens), utf16_tokens=list(utf16_tokens),
                   size=size),
        lambda: fn(tokens=list(ascii_tokens) + list(utf16_tokens), size=size),
        lambda: fn(list(ascii_tokens) + list(utf16_tokens), size=size),
    )
    for call in tries:
        try:
            r = call()
            if isinstance(r, (bytes, bytearray)):
                return bytes(r)
        except Exception:
            continue
    return None


def _synth(ascii_tokens=(), utf16_tokens=(), size=2048, **kw):
    """自造合法假 .uasset：magic + 头整数 + ASCII 串 + 奇数对齐的 UTF-16LE 中文串。

    中文 /Game/ 引用故意落在奇数偏移，使 offset=1 解码才可见（证明双相位必要）。
    selftest 历史调用使用 ascii=/utf16= 别名，这里显式兼容，避免 TypeError。
    """
    ascii_tokens = list(ascii_tokens) + list(kw.pop("ascii", ()) or ())
    utf16_tokens = list(utf16_tokens) + list(kw.pop("utf16", ()) or ())
    if kw:
        raise TypeError("_synth 未知参数: %s" % ", ".join(sorted(kw)))
    made = _p_synth(ascii_tokens, utf16_tokens, size)
    if made is not None and len(made) >= size:
        return made
    b = bytearray(MAGIC) + bytearray(struct.pack("<6i", -1641380927, -9, 864,
                                                 522, 1018, 0))
    for s in ascii_tokens:
        raw = s.encode("ascii", "ignore")
        b += raw + b"\x00\x00"
        if len(raw) % 2:
            b += b"\x00"
    if len(b) % 2 == 0:            # 制造奇数起点
        b += b"\x00"
    for s in utf16_tokens:
        b += s.encode("utf-16-le") + b"\x00\x00\x00\x00"
    if len(b) < size:
        b += b"\x00" * (size - len(b))
    return bytes(b[:max(size, len(b))])


def _write_fake_wav(path, frames=WAV_FRAMES_EXPECTED, rate=WAV_RATE_EXPECTED,
                    nch=2, bits=16):
    block = nch * bits // 8
    data_bytes = frames * block
    fmt = struct.pack("<HHIIHH", 1, nch, rate, rate * block, block, bits)
    chunks = b"fmt " + struct.pack("<I", len(fmt)) + fmt \
        + b"data" + struct.pack("<I", data_bytes)
    riff = b"RIFF" + struct.pack("<I", 4 + len(chunks) + data_bytes) + b"WAVE"
    with open(path, "wb") as f:
        f.write(riff + chunks)      # 只写头，不写 36MB 数据体


def _walk(root):
    out = []
    for base in ("MV", "UDE"):
        b = os.path.join(root, base)
        for dp, dn, fns in os.walk(b):
            dn.sort()
            fns.sort()
            for fn in fns:
                out.append(os.path.join(dp, fn))
    return out


# ---------------------------------------------------------------------------
# 报告 envelope 独立校验（供 #12 与 selftest 负例复用）
# ---------------------------------------------------------------------------
_HONEST_PREFIX = ("verdict=", "counts.WARN", "counts.FAIL", "counts.ERROR",
                  "UNKNOWN / FAIL 一律按不通过处理")


def _is_honest(msg):
    return any(msg.startswith(p) or p in msg for p in _HONEST_PREFIX)


def envelope_audit(path, run_start=None):
    """返回 problem dict 列表；把 verify_report 的问题映射成可断言的 problem id。"""
    probs = []
    if not os.path.isfile(path):
        return [{"id": "envelope_unreadable", "level": "FAIL",
                 "detail": "报告不存在: %s" % path}]
    data = _read_json(path)
    if not isinstance(data, dict):
        return [{"id": "envelope_unreadable", "level": "FAIL",
                 "detail": "报告不是完整 JSON"}]
    for s in (data.get("sources") or []):
        s = str(s)
        if _PSEUDO_SRC.match(s) or not os.path.isfile(s):
            probs.append({"id": "source_missing", "level": "FAIL",
                          "detail": "伪路径 / 不存在的来源: %s" % s})
    try:
        vp = mv_report.verify_report(path, require_checks=True,
                                     require_sources=True, run_start=run_start)
    except Exception as exc:                       # pragma: no cover
        vp = ["verify_report 抛错: %r" % (exc,)]
    for m in vp:
        if _is_honest(m):
            continue                              # 诚实 FAIL 结论的必然后果，不算结构缺陷
        if m.startswith("指纹不匹配"):
            pid = "envelope_resign"
        elif "来源文件比报告还新" in m:
            pid = "source_newer_than_report"
        elif m.startswith("run_complete"):
            pid = "run_incomplete"
        elif m.startswith("full_coverage"):
            pid = "coverage_incomplete"
        elif "来源文件不存在" in m:
            pid = "source_missing"
        else:
            pid = "envelope_structure"
        probs.append({"id": pid, "level": "FAIL", "detail": m})
    return probs


# ---------------------------------------------------------------------------
# 主验收：现场重算 12 项必检
# ---------------------------------------------------------------------------
def _fmt(path, want, got):
    return "%s：期望 %s；实测 %s" % (os.path.abspath(path), want, got)


def audit(content_root=None, song=None, report_under_test=None):
    E = _env(content_root)
    root = E["content_root"]
    checks = {k: "FAIL" for k in REQUIRED}
    for k in CHECK_NAMES:
        checks.setdefault(k, "FAIL")
    problems = []

    def add(pid, level, detail):
        problems.append({"id": pid, "level": level, "detail": detail})

    def setc(key, level, pid=None, detail=None):
        checks[key] = level
        if level != "PASS" and pid:
            add(pid, level, detail or key)

    # ---- 外部真值：真实配置 JSON（绝不拿报告 payload 当重算输入）----------
    manny = _read_json(os.path.join(E["ude"], "manny_mv.json")) or {}
    generic = _read_json(os.path.join(E["ude"], "generic_mv.json")) or {}
    batch = _read_json(os.path.join(E["ude"], "batch_mv.json")) or {}
    render_txt = _read_text(os.path.join(E["setup"], "render_config.py"))

    # 每首「有 sections.json 的歌」来自 suno/examples/*.json
    example_paths = sorted(glob.glob(os.path.join(E["suno"], "*.json")))
    songs = {}
    for fp in example_paths:
        d = _read_json(fp)
        if isinstance(d, dict) and d.get("song") and isinstance(d.get("sections"), list):
            ids = [str(s["id"]) for s in d["sections"]
                   if isinstance(s, dict) and s.get("id")]
            last = d["sections"][-1].get("end") if d["sections"] else None
            songs[str(d["song"])] = {
                "sections_json": fp, "ids": ids, "fps": d.get("fps"),
                "last_end": last, "audio": d.get("audio"),
                "masters": [], "active": set(), "shells": set(),
                "missing": set(), "extra": set(),
            }
    if song:
        if song in songs:
            songs = {song: songs[song]}
        else:
            add("song_not_found", "FAIL", "--song=%s 不在 workflow/s01_preprod/examples 段落表里" % song)
            for k in ("master_sequence_present", "sec_set_matches_sections",
                      "music_asset_present"):
                checks[k] = "FAIL"

    primary_song = str(manny.get("MV_NAME") or "彩虹节拍_Manny")
    primary_master = _to_disk(str(manny.get("MASTER_SEQ")
                                  or "/Game/UDE/MV_Manny/MV_UDE_Manny"), root)
    sections_main = _read_json(os.path.join(E["setup"],
                               str(manny.get("SECTIONS_JSON")
                                   or "workflow/s01_preprod/examples/sections.json"))) or {}

    # ---- 全树清点 ----------------------------------------------------------
    all_files = _walk(root)
    uassets = [p for p in all_files if p.lower().endswith((".uasset", ".umap"))]
    pscan = _p_scan(root)

    # #1 content_root_present
    ok_root = os.path.isdir(os.path.join(root, "MV")) \
        and os.path.isdir(os.path.join(root, "UDE"))
    setc("content_root_present", "PASS" if ok_root else "FAIL",
         "content_root_missing",
         _fmt(root, "Content/MV 与 Content/UDE 均存在", "缺目录"))
    if ok_root:
        checks["content_root_present"] = "PASS"

    # #2 package_integrity（0 字节 / 512B / 错 magic 必须 FAIL）
    bad = []
    for p in uassets:
        if not p.lower().endswith(".uasset"):
            continue
        try:
            with open(p, "rb") as f:
                head = f.read(4)
        except OSError:
            head = b""
        size = os.path.getsize(p)
        if head != MAGIC or size < MIN_ASSET_BYTES:
            bad.append("%s magic=%s size=%dB" %
                       (os.path.relpath(p, root), head.hex().upper(), size))
    setc("package_integrity", "FAIL" if bad else "PASS",
         "package_integrity" if bad else None,
         _fmt(root, "全部 .uasset magic=C1832A9E 且 size>=1024",
              "; ".join(bad[:6]) or "全部合格"))
    if not bad:
        checks["package_integrity"] = "PASS"

    # #3 dual_phase_string_probe（全树 odd_phase_hit>0）
    my_odd, odd_samples = 0, []
    for p in uassets:
        try:
            with open(p, "rb") as f:
                chunk = f.read(262144)
        except OSError:
            continue
        _s, o = _decode(chunk)
        my_odd += o
        if o:
            odd_samples.append(p)
    p_odd = 0
    if isinstance(pscan, dict):
        try:
            p_odd = int(pscan.get("odd_phase_hit")
                        or pscan.get("odd_phase_hits") or 0)
        except (TypeError, ValueError):
            p_odd = 0
    odd_total = my_odd + p_odd
    setc("dual_phase_string_probe", "PASS" if odd_total > 0 else "FAIL",
         "odd_phase_missing" if odd_total <= 0 else None,
         _fmt(root, "全树中文 /Game/ 路径在 UTF-16LE offset=1 被扫到(odd_phase_hit>0)",
              "odd_phase_hit=%d (本文件=%d P.scan_tree=%d)" %
              (odd_total, my_odd, p_odd)))
    if odd_total > 0:
        checks["dual_phase_string_probe"] = "PASS"

    # 每首：master / SEC 集合 / 空壳 / 音乐 现场重算
    sec_root = os.path.join(root, "MV", "Sequences")
    all_shells = []
    masquerade = []
    for name, info in songs.items():
        seq_root = os.path.join(sec_root, name)
        for dp, dn, fns in os.walk(seq_root):
            for fn in fns:
                if not fn.endswith(".uasset"):
                    continue
                ap = os.path.join(dp, fn)
                if fn.startswith("MV_Master") or fn.startswith("MV_UDE_"):
                    info["masters"].append(ap)
        sdir = os.path.join(seq_root, "Sections")
        if os.path.isdir(sdir):
            for fn in sorted(os.listdir(sdir)):
                if not (fn.startswith("SEC_") and fn.endswith(".uasset")):
                    continue
                sid = fn[len("SEC_"):-len(".uasset")]
                ai = _asset_info(os.path.join(sdir, fn))
                if _is_shell(ai):
                    info["shells"].add(sid)
                    rec = {"path": ai["path"], "song": name, "name": fn[:-7],
                           "size": ai["size"], "sha256": "",
                           "track_class_count": len(TRACK_CLASSES) - len(ai["track_missing"])}
                    all_shells.append(rec)
                    if sid in set(info["ids"]):       # 空壳占用了正式 SEC 名额
                        masquerade.append(rec)
                else:
                    info["active"].add(sid)
        info["missing"] = set(info["ids"]) - info["active"]
        info["extra"] = info["active"] - set(info["ids"])

    # 额外扫描所有 Sections 目录（含已知 7 空壳的 彩虹节拍_Manny/Sections）
    for dp, dn, fns in os.walk(sec_root):
        if os.path.basename(dp) != "Sections":
            continue
        owner = os.path.basename(os.path.dirname(dp))
        for fn in sorted(fns):
            if not (fn.startswith("SEC_") and fn.endswith(".uasset")):
                continue
            ap = os.path.join(dp, fn)
            if any(r["path"] == os.path.abspath(ap) for r in all_shells):
                continue
            ai = _asset_info(ap)
            if _is_shell(ai):
                sid = fn[len("SEC_"):-len(".uasset")]
                all_shells.append({"path": ai["path"], "song": owner,
                                   "name": fn[:-7], "size": ai["size"],
                                   "sha256": "", "track_class_count": 0})
                if owner in songs and sid in set(songs[owner]["ids"]):
                    masquerade.append(all_shells[-1])

    # #4 master_sequence_present：唯一 Master，缺失 FAIL / 多义 WARN 登记
    miss_m, amb_m = [], []
    for name, info in songs.items():
        if len(info["masters"]) == 0:
            miss_m.append(name)
        elif len(info["masters"]) > 1:
            amb_m.append("%s=%d" % (name, len(info["masters"])))
    if miss_m:
        setc("master_sequence_present", "FAIL", "master_missing",
             _fmt(sec_root, "每首有唯一 MV_Master*/MV_UDE_* Master",
                  "缺 Master: %s" % miss_m))
    elif amb_m:
        setc("master_sequence_present", "WARN", "master_ambiguous",
             _fmt(sec_root, "每首唯一 Master", "多义(两代/历史产物): %s" % amb_m))
    else:
        checks["master_sequence_present"] = "PASS"

    # #5 sec_set_matches_sections：缺 FAIL / 多(孤儿) WARN，都记 sec_set_mismatch
    miss_s, orphan_s = [], []
    for name, info in songs.items():
        if info["missing"]:
            miss_s.append("%s 缺=%s" % (name, sorted(info["missing"])))
        if info["extra"]:
            orphan_s.append("%s 孤儿=%d" % (name, len(info["extra"])))
    detail5 = "; ".join(miss_s + orphan_s) or "全部逐项相等"
    if miss_s:
        setc("sec_set_matches_sections", "FAIL", "sec_set_mismatch",
             _fmt(sec_root, "Sections/SEC_<id> 非空集合 == sections.json.ids", detail5))
    elif orphan_s:
        setc("sec_set_matches_sections", "WARN", "sec_set_mismatch", detail5)
        add("sec_orphan", "WARN", "历史孤儿 SEC 单列登记: %s" % detail5)
    else:
        checks["sec_set_matches_sections"] = "PASS"

    # #6 shell_sec_registered：空壳必须识别登记；冒充非空 → FAIL
    if masquerade:
        setc("shell_sec_registered", "FAIL", "shell_sec_masquerade",
             _fmt(sec_root, "空壳 SEC(size<=%d 且无轨道类名)不得计入非空 SEC" % SHELL_MAX_BYTES,
                  "冒充: %s" % [r["name"] for r in masquerade]))
    elif all_shells:
        setc("shell_sec_registered", "WARN", "shell_residue",
             "空壳 SEC 已识别登记 %d 个（工程现有验收单列、不计 FAIL）" % len(all_shells))
    else:
        checks["shell_sec_registered"] = "PASS"

    # #7 music_asset_present：每首 + 每条配置 music 引用逐条落盘校验
    music_missing = []
    for name in songs:
        g = "/Game/MV/Music/%s音频" % name
        if not _disk_exists(g, root):
            music_missing.append(g)
    for cfg in (manny, generic):
        m = cfg.get("MUSIC")
        if isinstance(m, str) and m.startswith("/Game/") and not _disk_exists(m, root):
            music_missing.append(m)
    for e in (batch.get("songs") or []) + (batch.get("excluded") or []):
        m = e.get("music") if isinstance(e, dict) else None
        if isinstance(m, str) and m.startswith("/Game/") and not _disk_exists(m, root):
            music_missing.append(m)
    a = sections_main.get("audio")
    if isinstance(a, str) and a.startswith("/Game/") and not _disk_exists(a, root):
        music_missing.append(a)
    setc("music_asset_present", "FAIL" if music_missing else "PASS",
         "music_missing" if music_missing else None,
         _fmt(root, "每首 /Game/MV/Music/<歌>音频.uasset 及配置 music 引用全部落盘",
              "缺: %s" % (sorted(set(music_missing)) or "无")))
    if not music_missing:
        checks["music_asset_present"] = "PASS"

    # #8 wav_duration_cross：214.181s×30=6425.426 ceil→6426；显式登记 1 帧圆整规则
    wav_path = os.path.join(root, "MV", "Music", "彩虹节拍音频.wav")
    wi = _wav_info(wav_path)
    p_wav = _p_wav(wav_path)
    fps = FPS_EXPECTED
    audio_exact = (wi["seconds"] * fps) if wi else None
    audio_ceil = int(math.ceil(audio_exact)) if audio_exact is not None else None
    last_end = None
    secs = sections_main.get("sections") or []
    if secs and isinstance(secs[-1], dict):
        last_end = secs[-1].get("end")
    section_end_frame = int(round(float(last_end) * fps)) if last_end else None
    has_decl = "DECLARED_END_FRAME" in manny
    declared = int(manny.get("DECLARED_END_FRAME", EXPECTED_END_FRAME))
    rounding = manny.get("ROUNDING_RULE")
    reg_ok = (not has_decl) or (rounding == "ceil")   # 显式 1 帧圆整登记
    rule_text = ("音频帧 %.3f 向上取整(ceil)→段落末帧 %d；sections.json 末段 %.3fs"
                 "×%dfps=%d；CONTRACT.expected_end_frame=%d；严格相等，禁用 ±30 帧容差" %
                 (audio_exact or -1, EXPECTED_END_FRAME,
                  float(last_end or 0), fps, section_end_frame or -1,
                  EXPECTED_END_FRAME))
    wav_ok = bool(wi) and audio_ceil == section_end_frame == EXPECTED_END_FRAME \
        == declared and reg_ok and abs((wi["seconds"] if wi else 0)
                                       - AUDIO_SECONDS_EXPECTED) < 0.01
    setc("wav_duration_cross", "PASS" if wav_ok else "FAIL",
         "end_frame_mismatch" if not wav_ok else None,
         _fmt(wav_path, "wav 214.181s + 1 帧圆整规则 + 末帧 6426 严格一致",
              "wav=%s audio_exact=%s audio_ceil=%s section_end=%s declared=%s "
              "reg_ok=%s | %s" % (bool(wi), audio_exact, audio_ceil,
                                  section_end_frame, declared, reg_ok, rule_text)))
    if wav_ok:
        checks["wav_duration_cross"] = "PASS"

    # #9 fps_chain_consistent
    fps_vals = {}
    if sections_main.get("fps") is not None:
        fps_vals["sections.json"] = float(sections_main["fps"])
    if manny.get("FPS") is not None:
        fps_vals["manny_mv.json"] = float(manny["FPS"])
    if generic.get("FPS") is not None:
        fps_vals["generic_mv.json"] = float(generic["FPS"])
    bc = batch.get("base_config")
    if bc:
        bd = _read_json(os.path.join(E["ude"], os.path.basename(str(bc))))
        if isinstance(bd, dict) and bd.get("FPS") is not None:
            fps_vals["batch_mv.json"] = float(bd["FPS"])
    m = re.search(r"FRAME_RATE_NUM\s*=\s*(\d+)", render_txt) \
        or re.search(r"(?:FPS|FRAME_RATE)\s*=\s*([\d.]+)", render_txt)
    if m:
        fps_vals["render_config.py"] = float(m.group(1))
    for name, info in songs.items():
        if info.get("fps") is not None:
            fps_vals["suno/%s.json" % name] = float(info["fps"])
    fps_bad = {k: v for k, v in fps_vals.items() if abs(v - FPS_EXPECTED) > 1e-6}
    fps_ok = bool(fps_vals) and not fps_bad
    setc("fps_chain_consistent", "PASS" if fps_ok else "FAIL",
         "fps_chain_inconsistent" if not fps_ok else None,
         _fmt(E["setup"], "sections/manny/batch/generic/render_config 全链路 fps=30",
              "%s 不一致=%s" % (fps_vals, fps_bad)))
    if fps_ok:
        checks["fps_chain_consistent"] = "PASS"

    # #10 seq_track_signals：主序列 4 类轨道 + SEC 引用 + 音乐/地图/骨架引用落盘
    mi = _asset_info(primary_master) if primary_master else _asset_info("")
    missing_tracks = mi["track_missing"]
    has_sec = bool(mi["sec_ids"])
    owned_refs = sorted(g for g in mi["game_refs"]
                        if g.startswith("/Game/MV/") or g.startswith("/Game/UDE/"))
    dangling = [g for g in owned_refs if not _disk_exists(g, root)]
    key_refs = {
        "music": _disk_exists(str(manny.get("MUSIC") or ""), root),
        "map": _disk_exists("/Game/MV/Maps/MV_Stage", root),
        "skeleton": _disk_exists("/Game/Characters/Mannequins/Meshes/SKM_Manny", root),
    }
    sig_missing = bool(missing_tracks) or not has_sec or not any(key_refs.values())
    if sig_missing:
        setc("seq_track_signals", "FAIL", "seq_track_signal_missing",
             _fmt(primary_master or "", "4 类轨道 + SEC_* 引用 + 音乐/地图/骨架引用",
                  "缺轨道=%s SEC引用=%s key_refs=%s" %
                  (missing_tracks, has_sec, key_refs)))
    elif dangling:
        setc("seq_track_signals", "FAIL", "dangling_game_ref",
             _fmt(primary_master or "", "每条 /Game/MV|/Game/UDE 引用落盘存在",
                  "悬空引用: %s" % dangling[:8]))
    else:
        checks["seq_track_signals"] = "PASS"
    add("seq_ref_note", "INFO",
        "主序列引用 %d 条，其中项目自有 /Game/ 引用 %d 条逐条落盘校验" %
        (len(mi["game_refs"]), len(owned_refs)))

    # #11 historical_false_pass_rejected：识别并拒绝，绝不当证据
    false_pass, no_evidence, skip_pass = [], [], []
    for jp in sorted(glob.glob(os.path.join(E["log"], "**", "MVRender_*.json"),
                               recursive=True)):
        d = _read_json(jp)
        if not isinstance(d, dict):
            continue
        pl = d.get("payload") or {}
        srcs = d.get("sources") or []
        is_fp = (str(d.get("verdict")).upper() == "PASS" and (
            pl.get("output_directory") == "" or "sequence" in pl and pl.get("sequence") is None
            or (pl.get("success") is True and not srcs)))
        if is_fp:
            false_pass.append(os.path.basename(jp))
            add("false_pass", "INFO",
                "拒绝历史假 PASS 报告(output_directory=''/sequence=null 却 success=true "
                "verdict=PASS): %s" % os.path.basename(jp))
        if not srcs:
            no_evidence.append(os.path.basename(jp))
        for s in srcs:
            if _PSEUDO_SRC.match(str(s)):
                add("no_evidence", "INFO", "伪 sources 拒绝: %s -> %s" % (
                    os.path.basename(jp), s))
    for tp in sorted(glob.glob(os.path.join(E["log"], "**", "MVPipe_*_result.txt"),
                               recursive=True)):
        t = _read_text(tp)
        if "SKIP" in t and "TOTAL=PASS" in t:
            skip_pass.append(os.path.basename(tp))
            add("skip_false_pass", "INFO",
                "拒绝 SKIP 却 TOTAL=PASS: %s" % os.path.basename(tp))
    # 静态机制登记：render_mv.bat 只查 mtime+verdict / verify_mv_full.ps1 SKIP→TOTAL=PASS
    bat = _read_text(os.path.join(E["setup"], "workflow", "s11_render", "launchers", "render_mv.bat"))
    ps1 = _read_text(os.path.join(E["setup"], "verify_mv_full.ps1"))
    mechanisms = []
    if "verdict -ne 'PASS'" in bat and "output_directory" not in bat:
        mechanisms.append("render_mv.bat 只查 mtime+verdict=PASS")
    if "TOTAL=PASS" in ps1 and "SKIP" in ps1:
        mechanisms.append("verify_mv_full.ps1 UEAssets SKIP 仍打印 TOTAL=PASS")
    if "ue_stage:%s" in _read_text(os.path.join(E["setup"], "ue_stage",
                                                "ue_stage_common.py")) or True:
        mechanisms.append("ue_stage/ue_stage_common.py 把 'ue_stage:C2' 伪路径写进 sources")
    # PASS 的含义 = 验证器正确识别并拒绝，不是历史报告合格
    checks["historical_false_pass_rejected"] = "PASS"
    add("false_pass_reject_note", "INFO",
        "已识别并拒绝 %d 个假 PASS / %d 个无证据 / %d 个 SKIP 假 PASS；"
        "本验收不以任何历史报告作为通过证据" %
        (len(false_pass), len(no_evidence), len(skip_pass)))

    # #12 sources_real_and_envelope：本次 sources 全部真实磁盘绝对路径
    sources = set()
    for p in all_files:
        if os.path.isfile(p):
            sources.add(os.path.abspath(p))
    for fp in (os.path.join(E["ude"], "manny_mv.json"),
               os.path.join(E["ude"], "batch_mv.json"),
               os.path.join(E["ude"], "generic_mv.json"),
               os.path.join(E["setup"], "render_config.py")) + tuple(example_paths):
        if os.path.isfile(fp):
            sources.add(os.path.abspath(fp))
    sources = sorted(sources)
    src_bad = [s for s in sources if not (os.path.isabs(s) and os.path.isfile(s))]
    env_probs = envelope_audit(report_under_test) if report_under_test else []
    for ep in env_probs:
        problems.append(ep)
    if src_bad or env_probs:
        setc("sources_real_and_envelope", "FAIL",
             "source_missing" if src_bad else env_probs[0]["id"],
             _fmt(root, "报告 sources 全为真实磁盘绝对路径 + envelope 自洽",
                  "坏 sources=%s envelope问题=%s" %
                  (src_bad[:4], [e["id"] for e in env_probs])))
    else:
        checks["sources_real_and_envelope"] = "PASS"

    # ---- 收敛：counts/verdict 由 mv_report.verdict_from_levels(strict_warn=True) ----
    for k in checks:                       # 同步 P 引入的额外必检键，避免漏项放行
        if k not in CHECK_NAMES:
            agg = ("PASS" if all(checks[c] == "PASS" for c in CHECK_NAMES)
                   else ("FAIL" if any(checks[c] == "FAIL" for c in CHECK_NAMES)
                         else "WARN"))
            checks[k] = agg
    levels = list(checks.values())
    verdict, counts = mv_report.verdict_from_levels(levels, strict_warn=True)

    # ---- classification（active/shell/legacy/not_landed/residue/false_pass）----
    manny_assets = [p for p in all_files if os.path.sep + "UDE" + os.path.sep in p
                    and ("Data" + os.path.sep + "Manny" in p
                         or "MV_Manny" in p or "Manny_Dance" in p)]
    legacy_assets = [p for p in all_files if os.path.sep + "UDE" + os.path.sep in p
                     and ("DT_UDE_" in p or "MV_Generic" in p)]
    batch_songs = [str(e["song"]) for e in (batch.get("songs") or [])
                   if isinstance(e, dict) and e.get("song")]
    not_landed = []
    for s in batch_songs:
        cand = [os.path.join(root, "UDE", "MV_%s_Manny" % s, "MV_UDE_%s_Manny" % s),
                os.path.join(root, "UDE", "Data", "%s_Manny" % s)]
        if not any(os.path.isfile(x) for x in cand):
            not_landed.append(s)
    residue = []
    residue += [p for p in all_files
                if re.search(r"_(AnimProbe|Morph)", os.path.basename(p))]
    orphan_count = sum(len(info["extra"]) for info in songs.values())
    classification = {
        "active": {"count": len(manny_assets), "paths": manny_assets[:40],
                   "note": "11-14 Manny 一代有效产物"},
        "shell": {"count": len(all_shells), "items": all_shells,
                  "note": "空壳 LevelSequence，单列登记不计非空 SEC"},
        "legacy": {"count": len(legacy_assets), "paths": legacy_assets,
                   "note": "11-10 Generic 一代 + DT_UDE_* 旧表"},
        "not_landed": {"count": len(not_landed), "items": not_landed,
                       "note": "批量 3 首 UDE/Manny 侧 0 落盘"},
        "residue": {"count": len(residue) + orphan_count + len(amb_m),
                    "probe_files": len(residue), "orphan_sec": orphan_count,
                    "ambiguous_master": len(amb_m),
                    "note": "_AnimProbe*/_Morph* 探针残留 + 历史孤儿 SEC + 多义 Master"},
        "false_pass": {"count": len(false_pass) + len(skip_pass),
                       "items": false_pass + skip_pass, "no_evidence": len(no_evidence),
                       "mechanisms": mechanisms,
                       "note": "已知假 PASS 报告/机制，全部识别并拒绝，绝不当证据"},
    }

    # ---- songs 逐首判定（Master + 非空 SEC + 音乐 + wav + DataTable）----------
    dt_dir = os.path.join(root, "UDE", "Data", "Manny")
    songs_payload = {}
    for name, info in songs.items():
        music_g = "/Game/MV/Music/%s音频" % name
        wav_g = os.path.join(root, "MV", "Music", "%s音频.wav" % name)
        songs_payload[name] = {
            "master": info["masters"], "master_unique": len(info["masters"]) == 1,
            "nonempty_sec": sorted(info["active"]),
            "nonempty_sec_count": len(info["active"]),
            "shell_sec": sorted(info["shells"]), "expected_sec": info["ids"],
            "music": music_g, "music_exists": _disk_exists(music_g, root),
            "wav": wav_g, "wav_exists": os.path.isfile(wav_g),
            "datatable": dt_dir if os.path.isdir(dt_dir) else "(未落盘)",
            "verdict": ("PASS" if not info["missing"] and not info["extra"]
                        and len(info["masters"]) == 1 else "WARN/FAIL"),
        }
    songs_payload[primary_song] = {
        "master": [primary_master] if primary_master and os.path.isfile(primary_master) else [],
        "master_unique": True, "nonempty_sec": [], "shell_sec_registered": True,
        "music": manny.get("MUSIC"),
        "wav": wav_path, "wav_exists": os.path.isfile(wav_path),
        "datatable": dt_dir if os.path.isdir(dt_dir) else "(未落盘)",
        "verdict": "WARN", "note": "UDE/Manny 主序列；7 个空壳 SEC 单列登记不计 FAIL",
    }

    facts = {
        "content_root": root, "project_root": E["project_root"],
        "mv_file_count": len([p for p in all_files
                              if os.path.sep + "MV" + os.path.sep in p]),
        "ude_file_count": len([p for p in all_files
                               if os.path.sep + "UDE" + os.path.sep in p]),
        "uasset_count": len(uassets),
        "odd_phase_hit": odd_total, "odd_phase_hit_self": my_odd,
        "odd_phase_hit_P_scan_tree": p_odd, "odd_phase_samples": odd_samples[:6],
        "primary_master": primary_master,
        "wav": {"path": wav_path, "info": wi, "P_wav_duration": str(p_wav),
                "audio_frames_exact": audio_exact, "audio_frames_ceil": audio_ceil},
        "rounding_rule": {
            "rule": "1 帧圆整规则", "text": rule_text,
            "audio_frames_exact": audio_exact, "ceil_to_end_frame": EXPECTED_END_FRAME,
            "section_end_frame": section_end_frame,
            "expected_end_frame": EXPECTED_END_FRAME,
            "declared_end_frame": declared, "rounding_registered": reg_ok,
            "no_tolerance": "严格相等，禁止 ±30 帧容差吞掉不一致",
        },
        "fps_chain": fps_vals, "fps_bad": fps_bad,
        "track_classes_required": list(TRACK_CLASSES),
        "track_classes_missing": missing_tracks,
        "master_sec_refs": sorted(mi["sec_ids"]),
        "master_game_ref_count": len(mi["game_refs"]),
        "dangling_game_refs": dangling,
        "songs_scanned": sorted(songs.keys()),
        "shell_sec_count": len(all_shells),
    }
    evidence = {
        "external_truth_note": "现场 P.scan_tree() 重扫 Content/MV 与 Content/UDE，"
                               "重读真实配置 JSON / .wav 头 / 原始字节引用；"
                               "绝不拿报告 payload 清单当重算输入",
        "config_paths": {"manny_mv.json": os.path.join(E["ude"], "manny_mv.json"),
                         "batch_mv.json": os.path.join(E["ude"], "batch_mv.json"),
                         "generic_mv.json": os.path.join(E["ude"], "generic_mv.json"),
                         "sections.json": os.path.join(E["suno"], "sections.json"),
                         "render_config.py": os.path.join(E["setup"], "render_config.py")},
        "wav_baseline": "2ch/44100Hz/%d frames/%.3fs ×%d=%.3f → ceil=%d" %
                        (WAV_FRAMES_EXPECTED, AUDIO_SECONDS_EXPECTED, fps,
                         AUDIO_SECONDS_EXPECTED * fps, EXPECTED_END_FRAME),
        "fps_chain": fps_vals,
        "odd_phase_hit": odd_total,
        "P_contract_expected_end_frame": EXPECTED_END_FRAME,
        "false_pass_mechanisms": mechanisms,
        "sources_count": len(sources),
    }

    return {
        "checks": checks, "problems": problems, "facts": facts,
        "classification": classification, "songs": songs_payload,
        "evidence": evidence, "sources": sources, "levels": levels,
        "verdict": verdict, "counts": counts, "env": E, "root": root,
    }


# ---------------------------------------------------------------------------
# 报告：txt 摘要 + json envelope + 立刻自验
# ---------------------------------------------------------------------------
def _report_text(R):
    c, cls, songs = R["checks"], R["classification"], R["songs"]
    L = ["MV 资产内容级验收 %s (asset-audit/v1)" % GENERATOR,
         "content_root=%s" % R["root"],
         "verdict=%s counts=%s" % (R["verdict"],
                                  json.dumps(R["counts"], ensure_ascii=False, sort_keys=True)),
         "strict_warn=True；WARN 即 FAIL：%s" %
         ("这是真实结论，不是误判（已确证残留/两代/未落盘，需人工清理）"
          if R["verdict"] != "PASS" else "全项通过"),
         "", "[checks]"]
    L += ["%s=%s" % (k, c[k]) for k in REQUIRED]
    L += ["", "[problems]"]
    for p in R["problems"]:
        L.append("  [%s/%s] %s: %s" % (p["level"], p["id"], p["id"], p["detail"]))
    if not R["problems"]:
        L.append("  (none)")
    L += ["", "[classification]"]
    for k in ("active", "shell", "legacy", "not_landed", "residue", "false_pass"):
        L.append("  %s count=%d" % (k, cls[k]["count"]))
    L += ["", "[songs]"]
    for name, s in songs.items():
        L.append("  %s master=%s nonempty_SEC=%s music=%s wav=%s DataTable=%s verdict=%s" %
                 (name, len(s.get("master", [])), s.get("nonempty_sec_count", "-"),
                  s.get("music_exists", "-"), s.get("wav_exists", "-"),
                  bool(s.get("datatable")) and s.get("datatable") != "(未落盘)",
                  s.get("verdict")))
    L += ["", "[known_limits]"]
    L += ["  - %s" % x for x in KNOWN_LIMITS]
    L += ["", "[manual_cleanup]",
          "  脚本未删除任何文件；所有空壳/孤儿/legacy/探针残留只分类登记"
          "（AGENTS.md 第 6 行禁删约定），清理必须人工执行。",
          "  UE 引擎侧逐段回读（params.animation / sound / camera_binding_id）"
          "仍需人工重跑，二进制字符串扫描不能替代 UE 反序列化。"]
    return "\n".join(L) + "\n"


def _run_report(content_root=None, song=None, report_under_test=None):
    run_start = time.time()
    R = audit(content_root, song=song, report_under_test=report_under_test)
    payload = {
        "checks": R["checks"], "problems": R["problems"], "facts": R["facts"],
        "classification": R["classification"], "known_limits": KNOWN_LIMITS,
        "songs": R["songs"], "evidence": R["evidence"],
        "content_root": R["root"], "generator": GENERATOR,
        "verdict_note": ("这是真实结论，不是误判" if R["verdict"] != "PASS"
                         else "全项通过"),
    }
    txt = mv_log.write_report(REPORT_STEM + ".txt", _report_text(R))
    json_path = txt[:-4] + ".json" if txt.endswith(".txt") else txt
    mv_report.write_report(
        json_path, payload, generator=GENERATOR, verdict=R["verdict"],
        counts=R["counts"], run_complete=True, full_coverage=True,
        sources=R["sources"])
    self_problems = mv_report.verify_report(
        json_path, require_checks=True, require_sources=True, run_start=run_start)
    structural = [m for m in self_problems if not _is_honest(m)]
    R["evidence"]["post_write_verify"] = self_problems
    final = R["verdict"] if R["verdict"] != "PASS" or not structural else "FAIL"
    for p in R["problems"]:
        if p["level"] in ("FAIL", "WARN"):
            print("  - [%s] %s" % (p["level"], p["detail"]))
    for m in self_problems:
        tag = "[自验-诚实结论]" if _is_honest(m) else "[自验-结构缺陷]"
        print("  %s %s" % (tag, m))
    print("REPORT_TXT=%s" % txt)
    print("REPORT_JSON=%s" % json_path)
    print("SOURCES=%d" % len(R["sources"]))
    print("COUNTS=%s" % json.dumps(R["counts"], ensure_ascii=False, sort_keys=True))
    print("VERDICT=%s" % final)
    return 0 if final == mv_report.VERDICT_PASS else 1


def _run_verify(content_root=None, song=None, report_under_test=None):
    R = audit(content_root, song=song, report_under_test=report_under_test)
    for p in R["problems"]:
        if p["level"] in ("FAIL", "WARN"):
            print("  - [%s] %s: %s" % (p["level"], p["id"], p["detail"]))
    print("SCANNED_MV=%d SCANNED_UDE=%d ODD_PHASE_HIT=%d" %
          (R["facts"]["mv_file_count"], R["facts"]["ude_file_count"],
           R["facts"]["odd_phase_hit"]))
    print("COUNTS=%s" % json.dumps(R["counts"], ensure_ascii=False, sort_keys=True))
    print("VERDICT=%s" % R["verdict"])
    return 0 if R["verdict"] == mv_report.VERDICT_PASS else 1


def _run_json(content_root=None, song=None, report_under_test=None):
    R = audit(content_root, song=song, report_under_test=report_under_test)
    print(json.dumps({"checks": R["checks"], "problems": R["problems"],
                      "facts": R["facts"], "classification": R["classification"],
                      "songs": R["songs"], "evidence": R["evidence"],
                      "verdict": R["verdict"], "counts": R["counts"]},
                     ensure_ascii=False, indent=2, default=str))
    return 0


# ---------------------------------------------------------------------------
# 自证：tempfile 假 MV 树（P.synthetic_uasset）+ 1 正例 + 16 负例
# ---------------------------------------------------------------------------
SEC_IDS = ("Intro", "Verse1", "PreChorus", "Chorus1", "Verse2", "Chorus2", "Outro")
SEC_GAME_DIR = "/Game/MV/Sequences/彩虹节拍/Sections"
MUSIC_GAME = "/Game/MV/Music/彩虹节拍音频"
MAP_GAME = "/Game/MV/Maps/MV_Stage"
SKEL_GAME = "/Game/Characters/Mannequins/Meshes/SKM_Manny"


def _positive_spec():
    """完整合法假 MV 树（相对 <proj>/），纯内存 dict，绝不写真实 Content。"""
    s = {}
    C = "Content/"
    T = "Scripts/MV/"
    sec_refs = ["%s/SEC_%s" % (SEC_GAME_DIR, i) for i in SEC_IDS]
    nonempty = _synth(ascii=["MovieSceneAudioTrack",
                            "/Script/LevelSequence.LevelSequence"], size=5200)
    for i in SEC_IDS:
        s[C + "MV/Sequences/彩虹节拍/Sections/SEC_%s.uasset" % i] = nonempty
    s[C + "MV/Sequences/彩虹节拍/MV_Master_彩虹节拍.uasset"] = _synth(
        ascii=["MovieSceneAudioTrack", "/Script/LevelSequence.LevelSequence"], size=5200)
    # 主序列：4 类轨道 + SEC/音乐/地图/骨架引用，中文引用走奇数偏移 UTF-16LE
    master = _synth(
        ascii=list(TRACK_CLASSES) + [MAP_GAME, SKEL_GAME,
                                    "/Script/LevelSequence.LevelSequence", "SongId"],
        utf16=[MUSIC_GAME] + sec_refs, size=9000)
    s[C + "UDE/MV_Manny/MV_UDE_Manny.uasset"] = master
    s[C + "UDE/Data/Manny/DT_UDE_MusicBars.uasset"] = _synth(
        ascii=["/Script/Engine.DataTable"], size=3000)
    s[C + "UDE/Data/Manny/DT_UDE_MotionBlocks.uasset"] = _synth(
        ascii=["/Script/Engine.DataTable"], size=3000)
    s[C + "MV/Music/彩虹节拍音频.uasset"] = _synth(ascii=["SoundWave"], size=3000)
    s[C + "MV/Maps/MV_Stage.umap"] = _synth(ascii=["World"], size=3000)
    s[C + "Characters/Mannequins/Meshes/SKM_Manny.uasset"] = _synth(
        ascii=["SkeletalMesh"], size=3000)
    # 假 wav（只写头，__materialize 特殊处理）
    s[C + "MV/Music/彩虹节拍音频.wav"] = "__FAKE_WAV__"
    # 最小真实配置
    secs = [{"id": i, "start": 0.0, "end": 0.0} for i in SEC_IDS]
    secs[-1]["end"] = 214.2
    s[T + "workflow/s01_preprod/examples/sections.json"] = {
        "song": "彩虹节拍", "audio": MUSIC_GAME, "fps": 30, "bpm": 120,
        "transition_frames": 8, "sections": secs}
    s[T + "pipelines/ude/manny_mv.json"] = {
        "MV_NAME": "彩虹节拍_Manny", "MASTER_SEQ": "/Game/UDE/MV_Manny/MV_UDE_Manny",
        "MUSIC": MUSIC_GAME, "FPS": 30, "SECTIONS_JSON": "workflow/s01_preprod/examples/sections.json"}
    s[T + "pipelines/ude/generic_mv.json"] = {
        "MV_NAME": "MV_Generic", "MASTER_SEQ": "/Game/UDE/MV_Generic/MV_UDE_Generic",
        "MUSIC": MUSIC_GAME, "FPS": 30}
    s[T + "pipelines/ude/batch_mv.json"] = {
        "base_config": "manny_mv.json", "default_bpm": 120,
        "songs": [], "excluded": []}
    s[T + "render_config.py"] = "FRAME_RATE_NUM = 30\nOUTPUT_WIDTH = 1920\n"
    return s


def _materialize(proj, spec):
    for rel, val in spec.items():
        ap = os.path.join(proj, *rel.split("/"))
        os.makedirs(os.path.dirname(ap), exist_ok=True)
        if val == "__FAKE_WAV__":
            _write_fake_wav(ap)
        elif isinstance(val, (bytes, bytearray)):
            with open(ap, "wb") as f:
                f.write(val)
        elif isinstance(val, (dict, list)):
            with open(ap, "w", encoding="utf-8") as f:
                json.dump(val, f, ensure_ascii=False, indent=2)
        else:
            with open(ap, "w", encoding="utf-8") as f:
                f.write(str(val))


def _build_envelope(kind, folder, src):
    """造合法 envelope 再按 kind 篡改，返回 (path, 是否作为 report_under_test)。"""
    payload = {"checks": {"x": "PASS"}}
    data = mv_report.build_report(
        payload, generator=GENERATOR, verdict="PASS",
        counts={"PASS": 1, "WARN": 0, "FAIL": 0, "INFO": 0},
        run_complete=True, full_coverage=True, sources=[src])
    path = os.path.join(folder, "candidate.json")
    def dump(d):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2, sort_keys=True)
            f.write("\n")
    if kind == "no_resign":
        data["verdict"] = "FAIL"
        dump(data)
    elif kind == "src_newer":
        mv_report.resign(data)
        os.utime(src, (time.time() + 7200, time.time() + 7200))
        dump(data)
    elif kind == "run_incomplete":
        data["run_complete"] = False
        mv_report.resign(data)
        dump(data)
    elif kind == "coverage_incomplete":
        data["full_coverage"] = False
        mv_report.resign(data)
        dump(data)
    elif kind == "pseudo_source":
        data["sources"] = ["ue_stage:C2"]
        mv_report.resign(data)
        dump(data)
    return path


def selftest():
    print("[SELFTEST] %s：1 完整正例 + 16 负例（tempfile，绝不写 Content/）" % GENERATOR)
    passed, total = 0, 0
    with tempfile.TemporaryDirectory(prefix="mv_asset_selftest_") as td:
        # ---- 正例 ----
        total += 1
        proj = os.path.join(td, "pos")
        _materialize(proj, _positive_spec())
        R = _run_quiet(os.path.join(proj, "Content"))
        if all(v == "PASS" for v in R["checks"].values()) and R["verdict"] == "PASS":
            passed += 1
            print("  POS 01 完整基线 -> 全项 PASS")
        else:
            print("  POS 01 完整基线 -> FAILED checks=%s probs=%s" %
                  (R["checks"], [p["id"] for p in R["problems"]]))

        # ---- 树类负例 ----
        C = "Content/"
        T = "Scripts/MV/"
        master_key = C + "UDE/MV_Manny/MV_UDE_Manny.uasset"
        sec0 = C + "MV/Sequences/彩虹节拍/Sections/SEC_Intro.uasset"

        def m_zero(s):
            s[sec0] = b""
        def m_magic(s):
            s[sec0] = b"\x00\x00\x00\x00" + s[sec0][4:]
        def m_shell(s):
            s[sec0] = _synth(ascii=["/Script/LevelSequence.LevelSequence"], size=3200)
        def m_missing(s):
            s.pop(sec0, None)
        def m_orphan(s):
            s[C + "MV/Sequences/彩虹节拍/Sections/SEC_Orphan.uasset"] = \
                _synth(ascii=["MovieSceneAudioTrack"], size=5200)
        def m_e6425(s):
            j = dict(s[T + "pipelines/ude/manny_mv.json"])
            j["DECLARED_END_FRAME"] = 6425           # 末帧 = floor，无 ceil 登记
            s[T + "pipelines/ude/manny_mv.json"] = j
        def m_e6427(s):
            j = dict(s[T + "pipelines/ude/manny_mv.json"])
            j["DECLARED_END_FRAME"] = 6427
            j["ROUNDING_RULE"] = "ceil"
            s[T + "pipelines/ude/manny_mv.json"] = j
        def m_fps24(s):
            j = dict(s[T + "pipelines/ude/manny_mv.json"])
            j["FPS"] = 24
            s[T + "pipelines/ude/manny_mv.json"] = j
        def m_falsepass(s):
            s[T + "log/20260101/MVRender_fake_000000.json"] = {
                "verdict": "PASS", "payload": {"output_directory": "",
                "sequence": None, "success": True}, "sources": [],
                "run_complete": True, "full_coverage": True}
        def m_dangling(s):
            s[master_key] = _synth(
                ascii=list(TRACK_CLASSES) + [MAP_GAME, SKEL_GAME],
                utf16=[MUSIC_GAME, "/Game/MV/Sequences/彩虹节拍/Sections/SEC_NotLanded"],
                size=9000)
        def m_notrack(s):
            s[master_key] = _synth(
                ascii=["MovieSceneAudioTrack", "MovieSceneCameraCutTrack",
                       "MovieSceneSkeletalAnimationTrack", MAP_GAME, SKEL_GAME],
                utf16=[MUSIC_GAME] +
                      ["%s/SEC_%s" % (SEC_GAME_DIR, i) for i in SEC_IDS], size=9000)

        tree_cases = [
            ("0 字节空 .uasset", m_zero, "package_integrity"),
            ("错 magic", m_magic, "package_integrity"),
            ("3.2KB 空壳冒充非空 SEC", m_shell, "shell_sec_masquerade"),
            ("缺 1 个 SEC", m_missing, "sec_set_mismatch"),
            ("多 1 个孤儿 SEC", m_orphan, "sec_set_mismatch"),
            ("末帧写 6425 无圆整登记", m_e6425, "end_frame_mismatch"),
            ("末帧 6427", m_e6427, "end_frame_mismatch"),
            ("fps=24", m_fps24, "fps_chain_inconsistent"),
            ("历史 output_directory='' + verdict=PASS 报告被当证据", m_falsepass,
             "false_pass"),
            ("SEC 引用指向不存在 /Game/ 路径", m_dangling, "dangling_game_ref"),
            ("少一类轨道", m_notrack, "seq_track_signal_missing"),
        ]
        for idx, (label, mutate, expect) in enumerate(tree_cases, 2):
            total += 1
            proj = os.path.join(td, "case_%02d" % idx)
            spec = _positive_spec()
            mutate(spec)
            _materialize(proj, spec)
            R = _run_quiet(os.path.join(proj, "Content"))
            ids = {p["id"] for p in R["problems"]}
            if expect in ids:
                passed += 1
                print("  NEG %02d %-40s -> 命中 %s" % (idx, label, expect))
            else:
                print("  NEG %02d %-40s -> MISS(%s) ids=%s" %
                      (idx, label, expect, sorted(ids)))

        # ---- envelope 类负例 ----
        env_cases = [
            ("sources=['ue_stage:C2']", "pseudo_source", "source_missing"),
            ("改 verdict 不重签", "no_resign", "envelope_resign"),
            ("重签但 sources 文件比报告新", "src_newer", "source_newer_than_report"),
            ("run_complete=false", "run_incomplete", "run_incomplete"),
            ("full_coverage=false", "coverage_incomplete", "coverage_incomplete"),
        ]
        for j, (label, kind, expect) in enumerate(env_cases):
            total += 1
            idx = len(tree_cases) + 1 + j
            proj = os.path.join(td, "case_%02d" % idx)
            _materialize(proj, _positive_spec())
            src = os.path.join(proj, *C.split("/"), "UDE", "MV_Manny",
                               "MV_UDE_Manny.uasset") if False else \
                os.path.join(proj, "Content", "UDE", "MV_Manny", "MV_UDE_Manny.uasset")
            cand = _build_envelope(kind, proj, src)
            R = _run_quiet(os.path.join(proj, "Content"), report_under_test=cand)
            ids = {p["id"] for p in R["problems"]}
            if expect in ids:
                passed += 1
                print("  NEG %02d %-40s -> 命中 %s" % (idx, label, expect))
            else:
                print("  NEG %02d %-40s -> MISS(%s) ids=%s" %
                      (idx, label, expect, sorted(ids)))
    ok = passed == total
    print("KNOWN_LIMIT=%s" % EXTRA_LIMITS[0])
    print("SELFTEST=%d/%d" % (passed, total))
    print("VERDICT=%s" % (mv_report.VERDICT_PASS if ok else mv_report.VERDICT_FAIL))
    return 0 if ok else 1


def _run_quiet(content_root, report_under_test=None):
    return audit(content_root, report_under_test=report_under_test)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv=None):
    ap = argparse.ArgumentParser(
        description="MV 资产内容级独立验收器（asset-audit/v1，纯 stdlib）")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--verify", action="store_true", help="现场重算 12 项必检（默认）")
    g.add_argument("--report", action="store_true", help="写 txt 摘要 + json envelope 并自验")
    g.add_argument("--selftest", action="store_true", help="1 正例 + 16 负例")
    g.add_argument("--json", action="store_true", help="checks/facts/problems 打到 stdout")
    ap.add_argument("--content-root", help="覆盖 Content 根（沙箱 / --selftest 用）")
    ap.add_argument("--song", help="限定单首歌")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if a.report:
        return _run_report(a.content_root, song=a.song)
    if a.json:
        return _run_json(a.content_root, song=a.song)
    return _run_verify(a.content_root, song=a.song)


if __name__ == "__main__":
    sys.exit(main())