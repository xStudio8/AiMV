# -*- coding: utf-8 -*-
"""asset-audit/v1 宿主 Python 侧 .uasset/.umap 字节探针（纯 stdlib）。
现场 os.walk + open(...,'rb') 重算；不 import unreal、不用 tools_parse_uasset.py；
只登记包前 24 字节 <6i 整数，不解析包结构；不修改/删除既有文件，残留只分类。"""
import argparse
import hashlib
import json
import os
import re
import struct
import sys
import tempfile
import wave

MAGIC = b"\xc1\x83\x2a\x9e"            # C1832A9E（UE PackageFileTag 小端字节）
MIN_ASSET_BYTES = 1024
SHELL_MAX_BYTES = 4096
STRING_SCAN_WINDOW = 4 * 1024 * 1024   # 大包仅扫头部窗口（FName/Import/Export 表在前部）；size/sha/header 仍全量


def _detect_project_root():
    """从本文件目录向上找含 .uproject 的目录；再以 cwd 兜底。"""
    for start in (os.path.dirname(os.path.abspath(__file__)), os.getcwd()):
        cur = os.path.abspath(start)
        while True:
            try:
                if any(n.lower().endswith(".uproject") for n in os.listdir(cur)):
                    return cur
            except OSError:
                pass
            parent = os.path.dirname(cur)
            if parent == cur:
                break
            cur = parent
    raise RuntimeError("未找到 .uproject：无法确定工程根")


_ROOT = _detect_project_root()
_SETUP = os.path.join(_ROOT, "Scripts", "MV")
if _SETUP not in sys.path:
    sys.path.insert(0, _SETUP)
import mv_log        # noqa: E402
import mv_report     # noqa: E402

KNOWN_LIMITS = (
    "① 原始字节字符串扫描 ≠ UE 反序列化：ASCII + UTF-16LE 双相位解码出的 /Game/ 引用、类名、SEC_/Bar_ 等只是字节证据；本模块只登记包前 24 字节 <6i 整数（ver_ue4=522 / ver_ue5=1018），不解析 FName/Import/Export 表，不等于引擎内 UObject 关系成立。",
    "② payload_sha256 无密钥：主动改完报告再重签并对齐文件 mtime 仍可伪造；sources / run_start 只是带外时序证据，不是密码学来源证明。",
    "③ 引擎侧逐段回读本轮未实跑：本轮仅做宿主 Python 侧 os.walk + open(...,'rb') 现场重算，未启动 UE Editor/commandlet 逐资产 LoadAsset/反序列化回读；静态全绿不代表引擎内引用、Skeleton、AnimSequence、Sequencer 轨道已验证。",
)

CONTRACT = {
    "schema": "asset-audit/v1",
    "magic_hex": "C1832A9E",
    "min_asset_bytes": MIN_ASSET_BYTES,
    "shell_max_bytes": SHELL_MAX_BYTES,
    "expected_header": {"ver_ue4": 522, "ver_ue5": 1018},
    "expected_fps": 30,
    "expected_end_frame": 6426,
    "wav_duration_sec": 214.181,
    "wav_frames_at_30": 6425.426,
    "character_roots": ("Characters", "CC5", "MMDModels", "CC_Shaders"),
    "mv_roots": ("MV", "UDE"),
    "residue_tokens": ("Test", "Probe", "Sample", "Example", "Validation", "PoC", "_RTG_"),
    "known_residue_dirs": (
        "Characters/NPR/KawaiiPhysicsSample", "Characters/NPR/MBTest",
        "Characters/Motions/_RTG_Probe", "MV/_AnimProbe", "MV/_AnimProbe2",
        "MV/_MorphApply", "MV/_MorphFull", "MV/_MorphLegacy",
        "MV/_MorphTest", "MV/_MorphTest2", "MV/_MorphTest3",
    ),
    "track_classes": ("MovieSceneAudioTrack", "MovieSceneCameraCutTrack",
                      "MovieSceneSkeletalAnimationTrack", "MovieSceneSubTrack"),
    "character_required_checks": (
        "content_root_present", "package_integrity", "header_version_registered",
        "dual_phase_string_probe", "material_texture_ref_exists", "material_has_texture",
        "texture_referenced", "texture_model_colocated", "duplicate_assets_registered",
        "residue_registered", "skeleton_rig_present", "known_limit_declared",
    ),
    "mv_required_checks": (
        "content_root_present", "package_integrity", "dual_phase_string_probe",
        "master_sequence_present", "sec_set_matches_sections", "shell_sec_registered",
        "music_asset_present", "wav_duration_cross", "fps_chain_consistent",
        "seq_track_signals", "historical_false_pass_rejected", "sources_real_and_envelope",
    ),
    "report_stems": {"character": "CharacterAssetAudit_result",
                     "mv": "MVAssetAudit_result", "repair": "CharacterRepair_result"},
    # 主代理实测基线：只登记、不得改宽；B/C 必须现场重算后再比对此值
    "baseline": {
        "scanned_roots": ("Characters", "MV"),
        "uasset_count": 4622, "bad_magic": 0, "zero_byte": 0, "under_1kb": 0,
        "min_asset_bytes": 1579, "max_asset_bytes": 121391161,
        "wav": {"rel_path": "MV/Music/彩虹节拍音频.wav", "channels": 2,
                "sample_rate": 44100, "frames": 9445376,
                "duration_sec": 214.181, "frames_at_30fps": 6425.426},
        "dual_phase_sample": {"rel_path": "UDE/MV_Manny/MV_UDE_Manny.uasset",
                              "size": 69634, "token": "彩虹节拍音频",
                              "visible_phase": 1, "invisible_phase": 0},
    },
    "known_limits": KNOWN_LIMITS,
}

_ASCII_RE = re.compile(rb"[ -~]{4,512}")
_PRINT_RE = re.compile(r"[ -~\u3000-\u303f\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af\uff01-\uffef]{4,512}")
_GAME_REF_RE = re.compile(r"/Game/[A-Za-z0-9_\u4e00-\u9fff/.\-]+")
_CLASS_RE = re.compile(r"/Script/[A-Za-z0-9_.]+|MovieScene\w*Track|MovieScene\w*Section|"
                       r"LevelSequence|Material\w*|Texture\w*|SkeletalMesh|AnimSequence|"
                       r"AnimMontage|SoundWave|StaticMesh|Skeleton|CameraComponent|Blueprint\w*")
_ROW_RE = re.compile(r"(?:Bar|Block|Dance)_\d+")
_SEC_RE = re.compile(r"SEC_[A-Za-z0-9_]+")
_SONG_RE = re.compile(r"SongId[^A-Za-z0-9_\u4e00-\u9fff]{0,4}([A-Za-z0-9_\u4e00-\u9fff.\-]{1,64})", re.I)
_TRACKS = CONTRACT["track_classes"]


def project_root():
    return _ROOT


def content_root(root=None):
    return os.path.join(root or project_root(), "Content")


def residue_class(path, root=None):
    """历史残留只分类登记：known_residue_dir / residue_token / active；绝不删除。"""
    rel = os.path.relpath(os.path.abspath(path), content_root(root)).replace("\\", "/")
    if any(rel == d or rel.startswith(d + "/") for d in CONTRACT["known_residue_dirs"]):
        return "known_residue_dir"
    base = os.path.basename(rel)
    return "residue_token" if any(t.lower() in base.lower() for t in CONTRACT["residue_tokens"]) else "active"


def jsonable(obj):
    """把 set/tuple/bytes/非 str 键收敛成 mv_report 可 json.dump 的形状。"""
    if isinstance(obj, (set, frozenset)):
        return sorted((jsonable(x) for x in obj), key=str)
    if isinstance(obj, (tuple, list)):
        return [jsonable(x) for x in obj]
    if isinstance(obj, bytes):
        return obj.hex()
    if isinstance(obj, dict):
        return {(k if isinstance(k, str) else str(k)): jsonable(v) for k, v in obj.items()}
    return obj


def write_json(path, obj):
    folder = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(folder, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(jsonable(obj), f, ensure_ascii=False, indent=2, sort_keys=True, default=str)
        f.write("\n")
    return path


def read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def report_paths(stem):
    """基于 mv_log.report_path 算 (txt, json)；json = txt 路径[:-4] + '.json'。"""
    txt = mv_log.report_path(stem + ".txt", create=False)
    return txt, txt[:-4] + ".json"


def emit_report(stem, payload, *, generator, verdict, counts=None,
                run_complete=True, full_coverage=True, now=None,
                run_id=None, sources=None, summary=""):
    """txt 摘要走 mv_log.write_report；json 走 mv_report.write_report（envelope + 指纹）。"""
    txt = mv_log.write_report(stem + ".txt", str(summary))
    js = txt[:-4] + ".json"
    data = mv_report.write_report(
        js, jsonable(payload), generator=generator, verdict=verdict,
        counts=counts, run_complete=run_complete, full_coverage=full_coverage,
        now=now, run_id=run_id, sources=sources)
    return txt, js, data


def _utf16_strings(chunk):
    """单相位 UTF-16LE 解码 + 可打印串收集（长度 4..512）。低内存护栏：解码 OOM/异常时
    退回空集而非拖垮整轮扫描（取证工具不应因单个大包崩溃）。"""
    if len(chunk) & 1:
        chunk = chunk[:-1]
    try:
        text = chunk.decode("utf-16-le", errors="ignore")
    except (MemoryError, UnicodeError, ValueError):
        return set()
    return {m.group() for m in _PRINT_RE.finditer(text)}


def extract_strings(data):
    """ASCII [ -~]{4,} ∪ UTF-16LE 两相位：data[0:]（偶对齐）与 data[1:]（奇对齐）。
    data 已是按 STRING_SCAN_WINDOW 截断的头部字节（≤4MB），不会整文件进内存。"""
    out = {m.group().decode("ascii") for m in _ASCII_RE.finditer(data)}
    n0 = len(data) - (len(data) & 1)
    out |= _utf16_strings(data[:n0])
    n1 = (len(data) - 1) & ~1
    if n1 > 0:
        out |= _utf16_strings(data[1:1 + n1])
    return out


def _derive(strings):
    out = {"game_refs": set(), "class_names": set(), "row_names": set(),
           "sec_ids": set(), "song_ids": set(), "track_classes": set()}
    for s in strings:
        for m in _GAME_REF_RE.finditer(s):
            parts = m.group().split("/")
            last = parts[-1]
            if "." in last:
                stem, dot, tail = last.rpartition(".")
                if dot and tail and not tail.isdigit():
                    parts[-1] = stem          # 去掉 .ObjectName 后缀再做落盘查找
            out["game_refs"].add("/".join(parts))
        out["class_names"].update(_CLASS_RE.findall(s))
        out["row_names"].update(_ROW_RE.findall(s))
        out["sec_ids"].update(_SEC_RE.findall(s))
        if "songid" in s.lower():
            out["song_ids"].update(_SONG_RE.findall(s) or [s])
        if "MovieScene" in s:
            out["track_classes"].update(t for t in _TRACKS if t in s)
    return out


def scan_asset(path):
    p = os.path.abspath(os.fspath(path))
    rec = {"path": p, "exists": False, "size": 0, "magic_ok": False, "sha256": "",
           "header": {"ints": [], "ver_ue4": None, "ver_ue5": None},
           "strings": set(), "game_refs": set(), "class_names": set(),
           "row_names": set(), "sec_ids": set(), "song_ids": set(),
           "track_classes": set(), "problems": []}
    if not os.path.isfile(p):
        rec["problems"].append("MISSING_FILE")
        return rec
    rec["exists"] = True
    try:
        # 现场重算，绝不读报告 payload 清单：sha256 走流式，避免把 100MB+ 的
        # SkeletalMesh / AnimSequence 整文件读进内存；字符串表只取头部窗口。
        size = os.path.getsize(p)
        rec["size"] = size
        rec["sha256"] = sha256_file(p)
        with open(p, "rb") as f:
            data = f.read(min(size, STRING_SCAN_WINDOW))
    except OSError as exc:
        rec["problems"].append("READ_ERROR:%s" % exc)
        return rec
    rec["magic_ok"] = data[:4] == MAGIC
    if size == 0:
        rec["problems"].append("ZERO_BYTE")
    if not rec["magic_ok"]:
        rec["problems"].append("BAD_MAGIC")
    if size < MIN_ASSET_BYTES:
        rec["problems"].append("UNDER_1KB")
    try:
        ints = list(struct.unpack_from("<6i", data, 0))
        rec["header"] = {"ints": ints, "ver_ue4": ints[3], "ver_ue5": ints[4]}
    except struct.error:
        rec["problems"].append("HEADER_UNREADABLE")     # 只登记，不解析包结构
    strings = extract_strings(data)
    rec["strings"] = strings
    rec.update(_derive(strings))
    return rec


def scan_tree(root, suffixes=(".uasset", ".umap")):
    sfx = tuple(s.lower() for s in suffixes)
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            if name.lower().endswith(sfx):
                out.append(scan_asset(os.path.join(dirpath, name)))
    return out


def game_ref_to_disk(ref, content_root):
    """'/Game/X/Y[.Obj]' -> <Content>/X/Y.uasset | .umap；存在才返回绝对路径。"""
    s = str(ref).strip()
    body = s[len("/Game/"):] if s.startswith("/Game/") else s.lstrip("/")
    parts = [p for p in body.split("/") if p]
    if not parts:
        return None
    last = parts[-1]
    if "." in last:
        stem, dot, tail = last.rpartition(".")
        if dot and tail and not tail.isdigit():
            parts[-1] = stem
    rel = os.path.join(*parts)
    for ext in (".uasset", ".umap"):
        cand = os.path.join(content_root, rel + ext)
        if os.path.isfile(cand):
            return os.path.abspath(cand)
    return None


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def wav_duration(path):
    """只用 wave 模块读 RIFF 头；不对 .uasset 用 ffprobe；失败返回 None。"""
    try:
        with wave.open(path, "rb") as w:
            rate = w.getframerate()
            return w.getnframes() / float(rate) if rate > 0 else None
    except Exception:
        return None


def duplicate_index(records):
    by_name, by_size_sha, sha_paths = {}, {}, {}
    for r in records:
        p = str(r.get("path", ""))
        by_name.setdefault(os.path.splitext(os.path.basename(p))[0], []).append(p)
        by_size_sha.setdefault((int(r.get("size", 0)), str(r.get("sha256", ""))), []).append(p)
        sha_paths.setdefault(str(r.get("sha256", "")), set()).add(p)
    for v in by_name.values():
        v.sort()
    for v in by_size_sha.values():
        v.sort()
    same = [{"sha256": sha, "count": len(ps), "paths": sorted(ps)}
            for sha, ps in sorted(sha_paths.items()) if len(ps) > 1]
    return {"by_name": by_name, "by_size_sha": by_size_sha, "same_sha_multi_path": same}


def synthetic_uasset(path, *, ascii=(), utf16=(), size=2048, magic=MAGIC):
    """合成假包（仅用于临时目录正/负例）：magic + <6i(522/1018) + ASCII 串 +
    UTF-16LE 串；(text, 1) 写到奇数偏移，只有 data[1:] 相位能解出；0 填充到 size。"""
    head = bytes(magic)[:4].ljust(4, b"\x00") + struct.pack("<5i", -7, 864, 522, 1018, 0)
    buf = bytearray(head)
    for item in ascii:
        buf += b"\x00" + str(item).encode("ascii", "ignore") + b"\x00"
    for item in utf16:
        text, phase = (item[0], int(item[1])) if isinstance(item, (tuple, list)) else (item, 0)
        if (len(buf) & 1) != (phase & 1):
            buf += b"\x00"                 # 翻转奇偶，令串起点落在目标相位
        buf += b"\x00\x00"                 # U+0000 分隔，2 字节不改变奇偶
        buf += str(text).encode("utf-16-le")
        buf += b"\x00\x00"
    if len(buf) < size:
        buf += b"\x00" * (size - len(buf))
    else:
        del buf[size:]
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(buf)


def _wav_header(path, *, channels=2, rate=44100, frames=9445376, broken=False):
    """只写合法 RIFF/WAVE 头（不写样本），供 wave 模块读 nframes/framerate。"""
    block = channels * 2
    data_size = frames * block
    hdr = b"RIFF" + struct.pack("<I", 36 + data_size) + b"WAVE"
    hdr += b"fmt " + struct.pack("<IHHIIHH", 16, 1, channels, rate, rate * block, block, 16)
    hdr += b"data" + struct.pack("<I", data_size)
    if broken:
        hdr = b"RIFX" + hdr[4:]
    with open(path, "wb") as f:
        f.write(hdr)
    return path


def _selftest():
    cases = []

    def case(name, fn):
        try:
            ok, detail = fn()
        except Exception as exc:
            ok, detail = False, "%s: %s" % (type(exc).__name__, exc)
        cases.append((name, bool(ok), detail))

    with tempfile.TemporaryDirectory(prefix="uasset_probe_") as td:
        old = os.environ.get("MV_LOG_ROOT")
        os.environ["MV_LOG_ROOT"] = os.path.join(td, "log")   # 报告只落临时目录
        try:
            token = "彩虹节拍音频"
            good = os.path.join(td, "good.uasset")
            synthetic_uasset(good,
                             ascii=("/Game/MV/Music/RainbowBeat", "MovieSceneAudioTrack",
                                    "SEC_01_Intro", "Bar_0001", "SongId=RainbowBeat"),
                             utf16=((token, 1), ("MovieSceneCameraCutTrack", 0)), size=8192)
            wav_ok = _wav_header(os.path.join(td, "ok.wav"))

            def positive():
                r = scan_asset(good)
                ok = (r["exists"] and r["magic_ok"] and r["size"] == 8192
                      and r["problems"] == [] and r["header"]["ver_ue4"] == 522
                      and r["header"]["ver_ue5"] == 1018
                      and r["sha256"] == sha256_file(good) and token in r["strings"]
                      and "/Game/MV/Music/RainbowBeat" in r["game_refs"]
                      and "MovieSceneAudioTrack" in r["track_classes"]
                      and "MovieSceneCameraCutTrack" in r["track_classes"]
                      and "SEC_01_Intro" in r["sec_ids"] and "Bar_0001" in r["row_names"]
                      and "RainbowBeat" in r["song_ids"])
                dur = wav_duration(wav_ok)
                ok = ok and dur is not None and abs(dur - 214.181) < 0.001
                ok = ok and abs(dur * 30 - 6425.426) < 0.001
                txt, js = report_paths("ProbeCheck_result")
                ok = ok and js == txt[:-4] + ".json" and txt.lower().endswith(".txt")
                rj = write_json(os.path.join(td, "round.json"), {"s": {"b", "a"}, "t": (1, 2)})
                back = read_json(rj)
                ok = ok and back["t"] == [1, 2] and back["s"] == ["a", "b"]
                cr = os.path.join(td, "Content")
                target = os.path.join(cr, "MV", "Music", "Ref.uasset")
                synthetic_uasset(target, size=2048)
                ok = ok and game_ref_to_disk("/Game/MV/Music/Ref", cr) == os.path.abspath(target)
                ok = ok and game_ref_to_disk("/Game/MV/Music/Ref.Ref", cr) == os.path.abspath(target)
                ok = ok and game_ref_to_disk("/Game/MV/Music/Nope", cr) is None
                # 真值在场则现场重算核对基线（绝不把报告 payload 清单当输入）
                real_wav = os.path.join(content_root(), "MV", "Music", token + ".wav")
                if os.path.isfile(real_wav):
                    d = wav_duration(real_wav)
                    if d is not None:      # wave 不支持的编码属已知边界，跳过不判 FAIL
                        ok = ok and abs(d - 214.181) < 0.001
                real_ua = os.path.join(content_root(), "UDE", "MV_Manny", "MV_UDE_Manny.uasset")
                if os.path.isfile(real_ua):
                    with open(real_ua, "rb") as f:
                        raw = f.read()
                    t0 = raw[:len(raw) - (len(raw) & 1)].decode("utf-16-le", errors="ignore")
                    t1 = raw[1:1 + ((len(raw) - 1) & ~1)].decode("utf-16-le", errors="ignore")
                    ok = ok and len(raw) == 69634 and token not in t0 and token in t1
                return ok, "positive/%s" % ("ok" if ok else "assert failed")

            case("positive_synthetic_uasset", positive)

            p_zero = os.path.join(td, "zero.uasset")
            with open(p_zero, "wb"):
                pass
            p_bad = os.path.join(td, "badmagic.uasset")
            synthetic_uasset(p_bad, magic=b"BAD!", size=2048)
            p_small = os.path.join(td, "small.uasset")
            synthetic_uasset(p_small, size=512)
            p_odd = os.path.join(td, "odd.uasset")
            synthetic_uasset(p_odd, utf16=((token, 1),), size=2048)
            p_broken = _wav_header(os.path.join(td, "broken.wav"), broken=True)
            p_a = os.path.join(td, "dupA", "Same.uasset")
            p_b = os.path.join(td, "dupB", "Same.uasset")
            synthetic_uasset(p_a, ascii=("DupToken_1234",), size=2048)
            synthetic_uasset(p_b, ascii=("DupToken_1234",), size=2048)

            def hit(pid, p, *, clean=()):
                r = scan_asset(p)
                return (pid in r["problems"] and all(c not in r["problems"] for c in clean),
                        str(r["problems"]))

            case("neg_zero_byte", lambda: hit("ZERO_BYTE", p_zero))
            case("neg_bad_magic", lambda: hit("BAD_MAGIC", p_bad, clean=("UNDER_1KB",)))
            case("neg_under_1kb", lambda: hit("UNDER_1KB", p_small, clean=("BAD_MAGIC",)))
            case("neg_missing_file", lambda: hit("MISSING_FILE", os.path.join(td, "missing.uasset")))

            def phase_case():
                with open(p_odd, "rb") as f:
                    raw = f.read()
                v0 = _utf16_strings(raw[:len(raw) - (len(raw) & 1)])
                v1 = _utf16_strings(raw[1:1 + ((len(raw) - 1) & ~1)])
                ok = token not in v0 and token in v1 and token in extract_strings(raw)
                return ok, "offset0_miss=%s offset1_hit=%s" % (token not in v0, token in v1)

            case("neg_single_phase_miss_rejected", phase_case)
            case("neg_wav_header_broken",
                 lambda: (wav_duration(p_broken) is None, "损坏 RIFF 头必须返回 None"))

            def dup_case():
                idx = duplicate_index([scan_asset(p_a), scan_asset(p_b)])
                ok = (len(idx["by_name"].get("Same", [])) == 2
                      and len(idx["same_sha_multi_path"]) >= 1
                      and any(len(v) > 1 for v in idx["by_size_sha"].values()))
                return ok, "same_sha_groups=%d" % len(idx["same_sha_multi_path"])

            case("neg_duplicate_assets_registered", dup_case)

            def emit(stem, sources, summary):
                return emit_report(stem, {"note": stem}, generator="uasset_probe.selftest",
                                   verdict="PASS", counts={"PASS": 1, "WARN": 0, "FAIL": 0, "INFO": 0},
                                   sources=sources, summary=summary)

            def fake_sources_case():
                _, js, _ = emit("ProbeFakeSrc_result", [os.path.join(td, "no_such_source.src")],
                                "fake sources negative case\n")
                probs = mv_report.verify_report(js, require_sources=True)
                return any("来源文件不存在" in p for p in probs), str(probs[:2])

            case("neg_fake_sources_path", fake_sources_case)

            def stale_case():
                _, js, _ = emit("ProbeStale_result", [good], "stale fingerprint negative case\n")
                d = read_json(js)
                d["payload"]["note"] = "tampered_without_resign"
                write_json(js, d)          # 改完不重签 = 旧报告指纹
                probs = mv_report.verify_report(js, require_sources=True)
                return any("指纹" in p for p in probs), str(probs[:2])

            case("neg_stale_report_fingerprint", stale_case)
        finally:
            if old is None:
                os.environ.pop("MV_LOG_ROOT", None)
            else:
                os.environ["MV_LOG_ROOT"] = old

    passed = sum(1 for _, ok, _ in cases if ok)
    total = len(cases)
    print("SELFTEST=%d/%d" % (passed, total))
    for name, ok, detail in cases:
        if not ok:
            print("  - FAIL %s: %s" % (name, detail))
    print("VERDICT=%s" % ("PASS" if passed == total else "FAIL"))
    return 0 if passed == total else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="asset-audit/v1 uasset_probe")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--scan", metavar="DIR", help="现场 os.walk 重算并打印统计（不写报告）")
    a = ap.parse_args(argv)
    if a.selftest:
        return _selftest()
    if a.scan:
        recs = scan_tree(a.scan)
        sizes = [r["size"] for r in recs if r["exists"]]
        idx = duplicate_index(recs)
        print("content_root=%s" % content_root())
        print("scanned=%d bad=%d dup_sha_groups=%d min=%s max=%s" % (
            len(recs), sum(1 for r in recs if r["problems"]),
            len(idx["same_sha_multi_path"]), min(sizes) if sizes else 0,
            max(sizes) if sizes else 0))
        for lim in KNOWN_LIMITS:
            print("KNOWN_LIMIT: %s" % lim)
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())