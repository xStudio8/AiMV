# -*- coding: utf-8 -*-
"""UDE 批量音乐 MV 的跨案例契约层（单一事实源）。

纯 stdlib，不 import unreal：既被 UE commandlet 侧的 build_batch_mv.py /
build_manny_mv.py 引用，也被宿主侧的 verify_ude_batch.py / 门禁引用。

钉死六件事：
  1. derive_paths(song) / derive_config(...) —— 全工程唯一的路径与配置派生，
     审计 facts、生成 cfg、外部验收器一律调用它，禁止各自拼字符串模板。
  2. REQUIRED_*_CHECKS —— 固定必检项集合；缺键、非法等级、空集合一律 FAIL，
     INFO 只作备注、不参与 eligible / verdict。
  3. levels_verdict / verify_bundle —— 结论由 mv_report 的现有契约现场重算，
     并叠加独立的磁盘真值清点，不信任 writer 自报值。
  4. run_id 链 —— 本次运行的 ContentAudit / 各单曲 / UDE_BatchMV 共用同一
     run_id，配合 run_start + sources 做带外时序证据。
  5. ASSET_LAYOUT —— 显式登记 legacy(单曲实跑) 与 batch(3 首歌隔离) 两套
     并存布局；本轮不强行统一（会废弃已落盘资产），改为登记 + 交叉验证。
  6. disk_truth —— 不再「存在即 PASS」：逐个 .uasset 用
     verify_ude_assets.scan_asset 验 size/magic/类名信号/行名，
     SEC 文件名集合与 sections.json 的 sections[].id 逐项相等，
     并把可重算的 content 事实交给外部验收器。

CLI:
    python ude_batch_contract.py --selftest
    python ude_batch_contract.py --paths 最初的翅膀
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
MV_SETUP = os.path.dirname(os.path.dirname(HERE))


def _detect_project_root():
    """从 MV 向上找含 .uproject 的工程根，不硬编码目录层级。

    本文件位于 <root>/Scripts/MV/pipelines/ude/，早期按 dirname(MV_SETUP) 取根会
    错落到 <root>/Tools，导致 Content 路径整体偏移、磁盘真值永远判未落盘。
    """
    p = os.path.abspath(MV_SETUP)
    for _ in range(8):
        try:
            if any(f.endswith(".uproject") for f in os.listdir(p)):
                return p
        except OSError:
            pass
        parent = os.path.dirname(p)
        if parent == p:
            break
        p = parent
    return os.path.dirname(os.path.dirname(MV_SETUP))


PROJECT_ROOT = _detect_project_root()
CONTENT_ROOT = os.path.join(PROJECT_ROOT, "Content")
# 日志统一出口: Saved/MV/Log/<日期>/<阶段>/
if MV_SETUP not in sys.path:
    sys.path.insert(0, MV_SETUP)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import mv_report  # noqa: E402  统一报告契约，纯 stdlib

# --------------------------------------------------------------------------
# 资产内容判据模块（并行子代理产出，接口已钉死；纯 stdlib）
#   scan_asset(path) -> dict，固定键：
#     path/exists/size/magic_ok/sha256/game_refs/row_names/class_names/
#     song_ids/problems，其中 4 个集合是 set[str]
#   verify_ude_assets(content_root=None) -> (checks, facts, problems)
# import 失败必须优雅降级为 FAIL，不能静默放行；--selftest 可注入假实现。
# --------------------------------------------------------------------------
UA = None
_UA_IMPORT_ERROR = ""
try:
    import verify_ude_assets as UA  # noqa: E402
except Exception as _exc:  # pragma: no cover - 宿主独立跑时可能尚未产出
    UA = None
    _UA_IMPORT_ERROR = "%s: %s" % (type(_exc).__name__, _exc)
_UA_OVERRIDE = None

UA_MODULE_NAME = "verify_ude_assets"
MIN_ASSET_BYTES = 1024                    # UA.MIN_ASSET_BYTES 的兜底
UASSET_MAGIC = b"\xc1\x83\x2a\x9e"       # C1832A9E
_UA_SCAN_KEYS = ("path", "exists", "size", "magic_ok", "sha256",
                 "game_refs", "row_names", "class_names", "song_ids",
                 "problems")

SUFFIX = "_Manny"
LEVELS = ("PASS", "FAIL", "WARN", "INFO")

# 跨案例显式共享（本次不重新生成，报告里必须登记来源）与逐案例隔离。
SHARED_KEYS = ("STAGE_MAP", "CHAR_MESH", "SOURCE_MESH", "RTARGETER",
               "SOURCE_ANIMS", "RETARGETED_PATH", "ACTOR_LABEL",
               "CAMERAS", "LIGHTING", "BARS_PER_BLOCK", "SPAWN_LOC", "SPAWN_YAW")
ISOLATED_KEYS = ("MV_NAME", "MASTER_SEQ", "DATA_DIR", "SECTIONS_JSON",
                 "MUSIC", "BPM", "FPS", "TAG")

# 每首候选歌的体检必检项：一个都不能少，等级只允许 PASS / FAIL。
REQUIRED_AUDIT_CHECKS = (
    "music_exists", "music_soundwave", "music_duration", "duration_match",
    "sections_file", "sections_valid", "sections_loadable", "camera_names",
    "song_audio_identity", "bpm_consistent", "fps_consistent", "paths_match",
    "char_mesh", "dance_assets", "stage_map", "retargeter",
    "ude_row_structs", "required_cfg_keys", "audio_duplicates",
)

# 单曲生成器必须交给 mv_common.finish(checks=...) 的产物层必检项。
REQUIRED_SINGLE_CHECKS = (
    "data_table_rows", "data_table_fields", "dance_animation_bindings",
    "camera_cut_bindings", "audio_soundwave", "sub_sequences", "markers",
    "master_playback_end", "assets_saved",
)

# 生成 cfg 的必填键（资产路径 + 结构参数）。
REQUIRED_CFG_KEYS = (
    "MV_NAME", "MASTER_SEQ", "DATA_DIR", "SECTIONS_JSON", "MUSIC", "BPM", "FPS",
    "STAGE_MAP", "CHAR_MESH", "SOURCE_MESH", "RTARGETER", "SOURCE_ANIMS",
    "RETARGETED_PATH", "ACTOR_LABEL", "CAMERAS", "LIGHTING", "BARS_PER_BLOCK",
    "SPAWN_LOC", "SPAWN_YAW",
)

AUDIT_REPORT_STEM = "ContentAudit_result"
BATCH_REPORT_STEM = "UDE_BatchMV_result"

MANNY_CONFIG = os.path.join(HERE, "manny_mv.json")
BATCH_CONFIG = os.path.join(HERE, "batch_mv.json")
GENERIC_CONFIG = os.path.join(HERE, "generic_mv.json")

# --------------------------------------------------------------------------
# 双布局显式登记（不得强行统一：legacy 已有 15+ 个落盘资产，工程禁止删除）
# --------------------------------------------------------------------------
LEGACY_SONG = "彩虹节拍"

LEGACY_MANNY_PATHS = {
    "MASTER_SEQ": "/Game/UDE/MV_Manny/MV_UDE_Manny",
    "DATA_DIR": "/Game/UDE/Data/Manny",
    "SECTIONS_DIR": "/Game/MV/Sequences/彩虹节拍_Manny/Sections",
    "RETARGETED_PATH": "/Game/UDE/Motions/Manny_Dance",
    "SECTIONS_JSON": "workflow/s01_preprod/examples/sections.json",
}

LEGACY_GENERIC_PATHS = {
    "MASTER_SEQ": "/Game/UDE/MV_Generic/MV_UDE_Generic",
    "DATA_DIR": "/Game/UDE/Data",
    "DANCE_ANIM": "/Game/Characters/NPR/VMD/侠客行-all_bone_anim",
    "CHAR_MESH": "/Game/Characters/NPR/LanRuo/lanruo_Apose",
    "STAGE_MAP": "/Game/MV/Maps/MV_Stage",
}

BATCH_PATH_TEMPLATE = {
    "song": "<song>",
    "MV_NAME": "<song>_Manny",
    "MASTER_SEQ": "/Game/UDE/MV_<song>_Manny/MV_UDE_<song>",
    "DATA_DIR": "/Game/UDE/Data/<song>_Manny",
    "SECTIONS_DIR": "/Game/MV/Sequences/<song>_Manny/Sections",
    "RETARGETED_PATH": "/Game/UDE/Motions/Manny_Dance",
    "SECTIONS_JSON": "workflow/s01_preprod/examples/<song>.json",
    "TAG": "UDE_MV_<song>",
    "SINGLE_REPORT_STEM": "UDE_MV_<song>_result",
}

SHARED_ANIM_ASSETS = (
    "/Game/UDE/Motions/Manny_Dance/Anim_High_Rhythm_Dance_01",
    "/Game/UDE/Motions/Manny_Dance/Anim_High_Rhythm_Dance_05",
    "/Game/UDE/Motions/Manny_Dance/Anim_High_Rhythm_Dance_08",
    "/Game/UDE/Motions/Manny_Dance/Anim_High_Rhythm_Dance_11",
    "/Game/UDE/Motions/Manny_Dance/Anim_Mid_Rhythm_Dance_01",
    "/Game/UDE/Motions/Manny_Dance/Anim_Mid_Rhythm_Dance_05",
    "/Game/UDE/Motions/Manny_Dance/Anim_Mid_Rhythm_Dance_10",
    "/Game/UDE/Motions/Manny_Dance/Anim_Moonwalk_Dance_01",
    "/Game/UDE/Motions/Manny_Dance/Anim_Short_Dance_01",
    "/Game/UDE/Motions/Manny_Dance/Anim_Short_Dance_08",
    "/Game/UDE/Motions/Manny_Dance/Anim_Slow_Rhythm_Dance_01",
    "/Game/UDE/Motions/Manny_Dance/Anim_Slow_Rhythm_Dance_03",
)

LEGACY_LAYOUT = "legacy_manny"
BATCH_LAYOUT = "batch_isolated"
ALLOWED_LAYOUTS = (LEGACY_LAYOUT, BATCH_LAYOUT)

ASSET_LAYOUT = {
    "description": "显式登记两套并存布局；本轮不强行统一，由验收器交叉验证",
    "legacy_manny": LEGACY_MANNY_PATHS,
    "legacy_generic": LEGACY_GENERIC_PATHS,
    "batch_template": BATCH_PATH_TEMPLATE,
    "shared_anim_assets": SHARED_ANIM_ASSETS,
    "allowed_layouts": ALLOWED_LAYOUTS,
    "legacy_song": LEGACY_SONG,
}

# 内容信号（基于「信号存在」，不硬编码 18 个真实资产，临时假树同样可用）
MASTER_LEVEL_SCRIPT_SIGNAL = "/Script/LevelSequence"
MASTER_TRACK_SIGNALS = (
    "MovieSceneAudioTrack",
    "MovieSceneCameraCutTrack",
    "MovieSceneSkeletalAnimationTrack",
)
TABLE_STRUCT_SIGNALS = ("MusicBarRow", "MotionBlockRow")
TABLE_NAMES = ("DT_UDE_MusicBars", "DT_UDE_MotionBlocks")

# --selftest 用的合法假资产信号集合（ASCII + UTF-16LE 写入）
SELFTEST_ASSET_TOKENS = (
    "/Script/LevelSequence", "MovieSceneAudioTrack",
    "MovieSceneCameraCutTrack", "MovieSceneSkeletalAnimationTrack",
    "MusicBarRow", "MotionBlockRow", "Bar_0001", "Block_0001",
    "/Game/UDE/MV_SelfTest/MV_UDE_SelfTest", "UDE_MV_SelfTest",
)


# --------------------------------------------------------------------------
# 0. UA 注入 / 假实现（--selftest 自包含，不依赖并行子代理是否已落盘）
# --------------------------------------------------------------------------
def set_ua_module(module):
    """注入 scan_asset 实现（--selftest 用）；传 None 恢复默认 import。"""
    global _UA_OVERRIDE
    _UA_OVERRIDE = module
    return _UA_OVERRIDE


def get_ua_module():
    return _UA_OVERRIDE if _UA_OVERRIDE is not None else UA


def ua_status():
    mod = get_ua_module()
    if mod is None:
        return ("unavailable", _UA_IMPORT_ERROR or "verify_ude_assets 不可导入")
    if _UA_OVERRIDE is not None:
        return ("selftest_stub", "注入的纯 stdlib 假实现")
    return (UA_MODULE_NAME, "真实模块")


def _ua_min_bytes():
    mod = get_ua_module()
    v = getattr(mod, "MIN_ASSET_BYTES", None) if mod is not None else None
    try:
        n = int(v)
        return n if n > 0 else MIN_ASSET_BYTES
    except Exception:
        return MIN_ASSET_BYTES


def make_selftest_ua():
    """纯 stdlib 的 verify_ude_assets 假实现，供两个文件 --selftest 注入。

    与真模块接口一致：scan_asset(path)->dict（4 个集合为 set[str]）、
    verify_ude_assets(content_root=None)->(checks, facts, problems)、常量。
    只读原始字节做 ASCII + UTF-16LE 双扫描，不解析包结构。
    """
    min_bytes = MIN_ASSET_BYTES
    magic = UASSET_MAGIC

    def _strings(buf, minlen=4):
        found = set()
        cur = []
        for b in buf:                       # ASCII
            if 32 <= b < 127:
                cur.append(chr(b))
            else:
                if len(cur) >= minlen:
                    found.add("".join(cur))
                cur = []
        if len(cur) >= minlen:
            found.add("".join(cur))
        for off in (0, 1):                 # UTF-16LE（两种对齐都扫）
            cur = []
            i, n = off, len(buf)
            while i + 1 < n:
                lo, hi = buf[i], buf[i + 1]
                if hi == 0 and 32 <= lo < 127:
                    cur.append(chr(lo))
                    i += 2
                    continue
                if len(cur) >= minlen:
                    found.add("".join(cur))
                cur = []
                i += 2 if hi == 0 else 1
            if len(cur) >= minlen:
                found.add("".join(cur))
        return found

    class _Stub(object):
        MIN_ASSET_BYTES = min_bytes
        EXPECTED_UASSET_COUNT = 18
        EXPECTED_SEC_IDS = frozenset()
        REQUIRED_ASSET_CHECKS = ()
        UASSET_MAGIC = magic

        @staticmethod
        def scan_asset(path):
            out = {"path": str(path), "exists": False, "size": 0,
                   "magic_ok": False, "sha256": "",
                   "game_refs": set(), "row_names": set(),
                   "class_names": set(), "song_ids": set(), "problems": []}
            try:
                with open(path, "rb") as f:
                    buf = f.read()
            except Exception as exc:
                out["problems"].append("无法读取: %r" % (exc,))
                return out
            out["exists"] = True
            out["size"] = len(buf)
            out["magic_ok"] = buf[:4] == magic
            out["sha256"] = hashlib.sha256(buf).hexdigest()
            for s in _strings(buf):
                if "/" in s and ("/Game" in s or "/Script" in s or "Game/" in s):
                    out["game_refs"].add(s)
                if any(t in s for t in ("Bar_", "Block_", "RowName", "Row_")):
                    out["row_names"].add(s)
                if any(t in s for t in ("MovieScene", "LevelSequence",
                                        "MusicBarRow", "MotionBlockRow",
                                        "DataTable", "Struct")):
                    out["class_names"].add(s)
                if "UDE_MV_" in s or "MV_UDE_" in s:
                    out["song_ids"].add(s)
            if not out["magic_ok"]:
                out["problems"].append("magic 不是 C1832A9E")
            for k in ("game_refs", "row_names", "class_names", "song_ids"):
                if not isinstance(out[k], set):
                    out[k] = set(out[k])
            return out

        @staticmethod
        def verify_ude_assets(content_root=None):
            return ({}, {"stub": True}, [])

    return _Stub()


def write_selftest_uasset(path, tokens=None, *, empty=False):
    """造带合法 C1832A9E magic + 类名/行名/Game 引用信号的假 .uasset。"""
    folder = os.path.dirname(os.path.abspath(path))
    if folder:
        os.makedirs(folder, exist_ok=True)
    if empty:
        with open(path, "wb"):
            pass
        return path
    toks = list(SELFTEST_ASSET_TOKENS if tokens is None else tokens)
    text = " ".join(str(t) for t in toks)
    blob = bytearray(UASSET_MAGIC)
    blob += b"\x00" * 8
    blob += text.encode("ascii", "ignore")
    blob += b"\x00" * 8
    blob += text.encode("utf-16-le")
    need = int(_ua_min_bytes()) + 16
    if len(blob) < need:
        blob += b"\x00" * (need - len(blob))
    with open(path, "wb") as f:
        f.write(bytes(blob))
    return path


def _read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f), []
    except Exception as exc:
        return None, ["JSON 不可读: %s (%r)" % (path, exc)]


# --------------------------------------------------------------------------
# 1. 唯一路径 / 配置派生
# --------------------------------------------------------------------------
def _expand_template(song):
    name = "%s%s" % (song, SUFFIX)
    out = {}
    for k, tpl in BATCH_PATH_TEMPLATE.items():
        out[k] = (tpl.replace("<name>", name).replace("<song>", song)
                  if isinstance(tpl, str) else tpl)
    return out


def derive_paths(song):
    """返回该歌曲的全部输出路径。禁止在别处再拼这些字符串模板。"""
    p = _expand_template(song)
    p["song"] = song
    return p


def derive_config(base, entry, default_bpm):
    """由 base(manny_mv.json) + 单首 entry 派生完整 cfg；不修改 base。

    base 的 ISOLATED_KEYS 与 derive_paths 派生值不同时，不再静默覆盖：
    把逐键差异显式登记进 cfg["LAYOUT_TRANSITION"]（只允许两套布局）。
    """
    p = derive_paths(entry["song"])
    cfg = dict(base)
    diff = {}
    for k in ISOLATED_KEYS:
        if k in p and k in cfg and cfg[k] != p[k]:
            diff[k] = {"base": cfg[k], "derived": p[k]}
    cfg.update({
        "MV_NAME": p["MV_NAME"],
        "MASTER_SEQ": p["MASTER_SEQ"],
        "DATA_DIR": p["DATA_DIR"],
        "SECTIONS_JSON": p["SECTIONS_JSON"],
        "MUSIC": entry["music"],
        "BPM": int(entry.get("bpm") or default_bpm),
    })
    cfg["LAYOUT_TRANSITION"] = {
        "from": LEGACY_LAYOUT,
        "to": BATCH_LAYOUT,
        "layouts": list(ALLOWED_LAYOUTS),
        "allowed_layouts": list(ALLOWED_LAYOUTS),
        "keys": diff,
        "note": "base(manny_mv.json) 的 ISOLATED_KEYS 与 derive_paths 派生值不同，"
                "显式登记而非静默覆盖；只允许 legacy_manny / batch_isolated 两套布局",
    }
    return cfg


def sections_abs_path(rel, root=None):
    base = root or MV_SETUP
    return rel if os.path.isabs(rel) else os.path.join(base, rel)


_GAME_PREFIX = "/Game/"


def _game_rel(game_path, api):
    """非 /Game/ 前缀必须显式报错，绝不静默 split 出工程外路径。"""
    if not isinstance(game_path, str) or not game_path.startswith(_GAME_PREFIX):
        raise ValueError(
            "%s: 期望以 '/Game/' 开头的资产路径，实测 %r；"
            "拒绝静默 split 产生工程外路径" % (api, game_path))
    rel = game_path[len(_GAME_PREFIX):].lstrip("/")
    if not rel:
        raise ValueError("%s: 期望 '/Game/<子路径>'，实测 %r（空相对路径）"
                         % (api, game_path))
    return rel


def game_to_disk(game_path, content_root=None):
    """'/Game/X/Y' -> <Content>/X/Y.uasset"""
    root = content_root or CONTENT_ROOT
    rel = _game_rel(game_path, "game_to_disk")
    return os.path.join(root, *rel.split("/")) + ".uasset"


def game_dir_to_disk(game_dir, content_root=None):
    """'/Game/X/Y' -> <Content>/X/Y/（目录）"""
    root = content_root or CONTENT_ROOT
    rel = _game_rel(game_dir, "game_dir_to_disk")
    return os.path.join(root, *rel.split("/"))


def envelope_path_from_txt(txt_path):
    return txt_path[:-4] + ".json" if txt_path.endswith(".txt") else txt_path


# --------------------------------------------------------------------------
# 2. 必检项 / verdict 现场重算
# --------------------------------------------------------------------------
def audit_checks_template():
    """每首体检的 checks 全部预置 FAIL：漏写一项即为 FAIL，不可能缺键放行。"""
    return {k: "FAIL" for k in REQUIRED_AUDIT_CHECKS}


def single_checks_template():
    return {k: "FAIL" for k in REQUIRED_SINGLE_CHECKS}


def required_batch_checks(songs, eligible):
    keys = ["coverage", "audit_report_verified", "batch_sources"]
    keys += ["audit::%s" % s for s in songs]
    for s in eligible:
        keys += ["generate::%s" % s, "single_report::%s" % s, "disk::%s" % s]
    return tuple(keys)


def batch_checks_template(songs, eligible):
    return {k: "FAIL" for k in required_batch_checks(songs, eligible)}


def levels_verdict(checks, required=(), strict_warn=True):
    """返回 (verdict, counts, problems)。缺必检项 / 非法等级 / 空集合一律 FAIL。

    verdict 本身复用 mv_report.verdict_from_levels（唯一事实源），不另造口径；
    这里只补「必检项齐全」与「等级合法」两类前置条件。
    """
    problems = []
    if not isinstance(checks, dict) or not checks:
        return mv_report.VERDICT_FAIL, {k: 0 for k in LEVELS}, \
            ["checks 为空或不是对象，无法确认任何检查"]
    missing = [k for k in required if k not in checks]
    if missing:
        problems.append("缺必检项(%d): %s" % (len(missing), ", ".join(missing)))
    illegal = sorted("%s=%r" % (k, v) for k, v in checks.items()
                     if str(v).upper() not in LEVELS)
    if illegal:
        problems.append("非法检查等级: %s" % ", ".join(illegal))
    verdict, counts = mv_report.verdict_from_levels(
        [str(v).upper() for v in checks.values()], strict_warn=strict_warn)
    if problems:
        verdict = mv_report.VERDICT_FAIL
    return verdict, counts, problems


def eligible_of(checks):
    """INFO / WARN 一律不算合格；必检项不齐也不算。"""
    if not isinstance(checks, dict):
        return False
    if any(k not in checks for k in REQUIRED_AUDIT_CHECKS):
        return False
    return all(str(v).upper() == "PASS" for v in checks.values())


# --------------------------------------------------------------------------
# 3. 独立磁盘真值（逐文件内容判据 + 集合逐项相等，不再「存在即 PASS」）
# --------------------------------------------------------------------------
def _as_str_set(v):
    if isinstance(v, (set, frozenset, list, tuple)):
        return set(str(x) for x in v)
    if isinstance(v, dict):
        return set(str(x) for x in v.keys())
    return set()


def _signal_strings(scan):
    out = set()
    for k in ("game_refs", "row_names", "class_names", "song_ids"):
        out |= _as_str_set(scan.get(k))
    return out


def _signal_hits(scan, tokens):
    strs = _signal_strings(scan)
    return {t: any(t in s for s in strs) for t in tokens}


def _scan_uasset(path, problems):
    mod = get_ua_module()
    if mod is None or not hasattr(mod, "scan_asset"):
        problems.append(
            "%s: 期望 verify_ude_assets.scan_asset 可读原始字节做内容判据，"
            "实测模块不可用（%s）；本文件一律判 FAIL，不静默放行"
            % (path, _UA_IMPORT_ERROR or "未 import"))
        return None
    try:
        s = mod.scan_asset(path)
    except Exception as exc:
        problems.append("%s: 期望 scan_asset 正常返回 dict，实测抛异常 %r"
                        % (path, exc))
        return None
    if not isinstance(s, dict):
        problems.append("%s: 期望 scan_asset 返回 dict，实测 %r"
                        % (path, type(s).__name__))
        return None
    missing = [k for k in _UA_SCAN_KEYS if k not in s]
    if missing:
        problems.append("%s: 期望 scan_asset 返回固定键 %s，实测缺 %s"
                        % (path, ", ".join(_UA_SCAN_KEYS), ", ".join(missing)))
        return None
    for k in ("game_refs", "row_names", "class_names", "song_ids"):
        if not isinstance(s.get(k), (set, frozenset)):
            problems.append("%s: 期望 scan_asset[%s] 是 set[str]，实测 %r"
                            % (path, k, type(s.get(k)).__name__))
    return s


def _inspect_asset(path, problems, *, tokens=(), need_rows=False, label=""):
    rec = {"label": label, "path": path, "exists": False, "size": 0,
           "magic_ok": False, "sha256": "", "class_names": [], "game_refs": [],
           "row_names": [], "song_ids": [], "row_count": 0,
           "signals": {}, "size_ok": False, "signal_ok": False,
           "rows_ok": False, "min_bytes": _ua_min_bytes()}
    if not os.path.isfile(path):
        problems.append("%s: 期望存在合法 .uasset 文件（非空壳），实测文件不存在"
                        % path)
        return rec
    rec["exists"] = True
    scan = _scan_uasset(path, problems)
    if scan is None:
        return rec
    try:
        size = int(scan.get("size") or 0)
    except Exception:
        size = 0
    magic = bool(scan.get("magic_ok"))
    rec["size"] = size
    rec["magic_ok"] = magic
    rec["sha256"] = str(scan.get("sha256") or "")
    rec["class_names"] = sorted(_as_str_set(scan.get("class_names")))
    rec["game_refs"] = sorted(_as_str_set(scan.get("game_refs")))
    rec["row_names"] = sorted(_as_str_set(scan.get("row_names")))
    rec["song_ids"] = sorted(_as_str_set(scan.get("song_ids")))
    rec["row_count"] = len(_as_str_set(scan.get("row_names")))
    minb = rec["min_bytes"]
    if size < minb or not magic:
        problems.append(
            "%s: 期望 size>=%d 且 magic_ok=True（合法 C1832A9E .uasset，"
            "不允许 0 字节空壳 / 空表），实测 size=%d magic_ok=%s sha256=%s"
            % (path, minb, size, magic, rec["sha256"] or "<空>"))
    else:
        rec["size_ok"] = True
    hits = _signal_hits(scan, tokens) if tokens else {}
    rec["signals"] = hits
    missing = [t for t, ok in hits.items() if not ok]
    if missing:
        problems.append(
            "%s: 期望命中类名/引用信号 %s，实测缺失 %s（已命中 %s）"
            % (path, list(tokens), missing,
               [t for t, ok in hits.items() if ok]))
    else:
        rec["signal_ok"] = True
    if need_rows:
        if rec["row_count"] <= 0:
            problems.append(
                "%s: 期望 DataTable row_names 非空（至少 1 个行名），"
                "实测 row_names=[] row_count=0（空表不得放行）" % path)
        else:
            rec["rows_ok"] = True
    else:
        rec["rows_ok"] = True
    return rec


def content_root_problems(root=None):
    """独立校验 Content 根是否指向真实工程（挡住目录层级算错导致的假 FAIL/假 PASS）。

    UDE 子目录 + 12 支共享动画数量判据只在 root is None（真实工程）时启用；
    外部注入的临时 content_root 是负例自证用的假树，不套用该判据。
    """
    real_project = root is None
    root = root or CONTENT_ROOT
    probs = []
    if not os.path.isdir(root):
        return ["Content 根目录不存在: %s" % root]
    parent = os.path.dirname(os.path.abspath(root))
    try:
        if not any(f.endswith(".uproject") for f in os.listdir(parent)):
            probs.append("Content 父目录没有 .uproject，工程根可能算错: %s" % parent)
    except OSError as exc:
        probs.append("工程根不可读: %r" % (exc,))
    for sub in ("MV", "Characters"):
        if not os.path.isdir(os.path.join(root, sub)):
            probs.append("Content 根缺必要子目录 %s: %s" % (sub, root))
    if real_project:
        ude = os.path.join(root, "UDE")
        if not os.path.isdir(ude):
            probs.append("%s: 期望 UDE 子目录存在（双布局登记的落盘根），实测不存在"
                         % ude)
        anim_dir = os.path.join(root, "UDE", "Motions", "Manny_Dance")
        if not os.path.isdir(anim_dir):
            probs.append("%s: 期望是目录（%d 支共享动画），实测不存在"
                         % (anim_dir, len(SHARED_ANIM_ASSETS)))
        else:
            present = sorted(f for f in os.listdir(anim_dir)
                             if f.lower().endswith(".uasset"))
            want = len(SHARED_ANIM_ASSETS)
            if len(present) != want:
                probs.append("%s: 期望 %d 支 .uasset（SHARED_ANIM_ASSETS），"
                             "实测 %d 支: %s"
                             % (anim_dir, want, len(present), present))
            missing = []
            for g in SHARED_ANIM_ASSETS:
                fp = game_to_disk(g, root)
                if not os.path.isfile(fp):
                    missing.append(os.path.basename(fp))
            if missing:
                probs.append("%s: 期望 %d 支登记动画全部落盘，实测缺 %d 支: %s"
                             % (anim_dir, want, len(missing),
                                ", ".join(missing)))
    return probs


def disk_truth(song, sections_file, content_root=None):
    """现场清点 + 逐文件内容判据；保留原有返回键并新增 content（可重算事实）。

    - 每个 .uasset 必须 size>=UA.MIN_ASSET_BYTES 且 magic_ok（0 字节必须被拒）
    - SEC 文件名集合必须由 sections.json 的 sections[].id 派生并逐项相等
    - 主序列必须含 /Script/LevelSequence + 三个 MovieScene 轨道类信号
    - 两张 DataTable 必须合计含 MusicBarRow/MotionBlockRow 且 row_names 非空
    - content 记录每文件 size/sha256/类名信号/行数，供外部验收器重算
    """
    p = derive_paths(song)
    root = content_root or CONTENT_ROOT
    problems = []
    master = game_to_disk(p["MASTER_SEQ"], root)
    table_paths = {
        name: game_to_disk("%s/%s" % (p["DATA_DIR"], name), root)
        for name in TABLE_NAMES
    }
    tables = {name: os.path.isfile(fp) for name, fp in table_paths.items()}
    sec_dir = game_dir_to_disk(p["SECTIONS_DIR"], root)
    actual = (sorted(f for f in os.listdir(sec_dir)
                     if f.startswith("SEC_") and f.endswith(".uasset"))
              if os.path.isdir(sec_dir) else [])

    expected_names = []
    expected = -1
    try:
        with open(sections_file, "r", encoding="utf-8") as f:
            d = json.load(f)
        secs = d.get("sections") or []
        if not isinstance(secs, list):
            raise ValueError("sections 不是数组")
        for i, item in enumerate(secs):
            sid = item.get("id") if isinstance(item, dict) else None
            if not isinstance(sid, str) or not sid.strip():
                problems.append(
                    "%s: 期望 sections[%d].id 是非空字符串（用于派生 "
                    "SEC_<id>.uasset），实测 %r" % (sections_file, i, sid))
                continue
            expected_names.append("SEC_%s.uasset" % sid)
        expected = len(expected_names)
    except Exception as exc:
        problems.append("段落表不可读，无法给出期望 SEC 名/数: %s (%r)"
                        % (sections_file, exc))
        expected_names = []
        expected = -1

    exp_sorted = sorted(set(expected_names))
    if expected >= 0:
        missing = sorted(set(exp_sorted) - set(actual))
        extra = sorted(set(actual) - set(exp_sorted))
        if missing or extra:
            problems.append(
                "%s 的 SEC 文件名集合与段落表逐项不符: 期望 %s，实测 %s；缺=%s 多=%s"
                % (sec_dir, exp_sorted, actual, missing, extra))
        if len(actual) != expected:
            problems.append(
                "SEC_* 数量=%d 与段落表 %d 段不一致（期望 %s，实测 %s）"
                % (len(actual), expected, exp_sorted, actual))

    ua_label, ua_note = ua_status()
    content = {
        "song": song,
        "ua_module": ua_label,
        "ua_note": ua_note,
        "ua_min_bytes": _ua_min_bytes(),
        "master_path": master,
        "master_sha256": "",
        "master_size": 0,
        "sec_count": len(actual),
        "sec_names": list(actual),
        "expected_sec_names": exp_sorted,
        "expected_sec_count": expected,
        "sec_dir": sec_dir,
        "files": {},
        "master": {},
        "tables": {},
        "sections": {},
    }
    if ua_label == "unavailable":
        problems.append(
            "disk_truth(%s): 期望 verify_ude_assets.scan_asset 可用以逐文件验内容，"
            "实测 %s；所有 .uasset 内容判据一律 FAIL，不静默放行"
            % (song, ua_note))

    master_tokens = (MASTER_LEVEL_SCRIPT_SIGNAL,) + MASTER_TRACK_SIGNALS
    mrec = _inspect_asset(master, problems, tokens=master_tokens, label="master")
    content["master"] = mrec
    content["master_sha256"] = mrec["sha256"]
    content["master_size"] = mrec["size"]
    content["files"]["master"] = mrec
    if not os.path.isfile(master):
        problems.append("主序列未落盘: %s（期望存在合法 .uasset，实测不存在）"
                        % master)

    for name in TABLE_NAMES:
        fp = table_paths[name]
        rec = _inspect_asset(fp, problems, tokens=TABLE_STRUCT_SIGNALS,
                             need_rows=True, label="table::%s" % name)
        content["tables"][name] = rec
        content["files"]["table::%s" % name] = rec
        if not tables[name]:
            problems.append("数据表未落盘: %s（期望存在 %s，实测不存在）"
                            % (name, fp))
    hit_struct = set()
    for name in TABLE_NAMES:
        for t, ok in (content["tables"][name].get("signals") or {}).items():
            if ok:
                hit_struct.add(t)
    miss_struct = [t for t in TABLE_STRUCT_SIGNALS if t not in hit_struct]
    if miss_struct:
        problems.append(
            "%s 两张 DataTable: 期望合计含类名信号 %s，实测只命中 %s（缺 %s）"
            % (p["DATA_DIR"], list(TABLE_STRUCT_SIGNALS),
               sorted(hit_struct), miss_struct))

    for fname in actual:
        fp = os.path.join(sec_dir, fname)
        rec = _inspect_asset(fp, problems, tokens=(), label="sec::%s" % fname)
        content["sections"][fname] = rec
        content["files"]["sec::%s" % fname] = rec

    return {
        "song": song,
        "master_path": master,
        "master_exists": os.path.isfile(master),
        "tables": tables,
        "sec_dir": sec_dir,
        "sec_count": len(actual),
        "expected_sec_count": expected,
        "sec_names": list(actual),
        "problems": problems,
        "content": content,
    }


# --------------------------------------------------------------------------
# 4. 双布局登记交叉验证
# --------------------------------------------------------------------------
def check_layout_registry(base_cfg=None, batch_songs=None, *, config_dir=None,
                          sections_root=None, layout_transition=None):
    """显式登记双布局并交叉验证；返回 problems（空 = 通过）。

    base_cfg      : manny_mv.json 原值（dict）或文件路径；None -> config_dir/manny_mv.json
    batch_songs   : [{"song","sections",...}] 或 [歌名]；None -> config_dir/batch_mv.json
    config_dir    : 默认 HERE（ude 目录）
    sections_root : 解析 'workflow/s01_preprod/examples/<song>.json' 的根，默认 MV_SETUP
    layout_transition : 可选，传入 derive_config 产出的 LAYOUT_TRANSITION 校验；
                        不传则用 base_cfg + 首首 batch 歌现场重算。
    """
    problems = []
    config_dir = config_dir or HERE
    sec_root = sections_root or MV_SETUP

    def _resolve(rel):
        return sections_abs_path(rel, sec_root)

    # ① manny_mv.json 原值必须与 LEGACY_MANNY_PATHS 一致
    base = base_cfg
    if base is None:
        base, errs = _read_json(os.path.join(config_dir, "manny_mv.json"))
        problems += errs
    elif isinstance(base, str):
        base, errs = _read_json(base)
        problems += errs
    if not isinstance(base, dict):
        problems.append("manny_mv.json: 期望可读对象（LEGACY_MANNY_PATHS 真值），"
                        "实测 %r" % (type(base).__name__,))
        base = {}
    legacy_checks = (
        ("MASTER_SEQ", base.get("MASTER_SEQ"), LEGACY_MANNY_PATHS["MASTER_SEQ"]),
        ("DATA_DIR", base.get("DATA_DIR"), LEGACY_MANNY_PATHS["DATA_DIR"]),
        ("RETARGETED_PATH", base.get("RETARGETED_PATH"),
         LEGACY_MANNY_PATHS["RETARGETED_PATH"]),
        ("SECTIONS_JSON", base.get("SECTIONS_JSON"),
         LEGACY_MANNY_PATHS["SECTIONS_JSON"]),
        ("SECTIONS_DIR",
         "/Game/MV/Sequences/%s/Sections" % base.get("MV_NAME"),
         LEGACY_MANNY_PATHS["SECTIONS_DIR"]),
    )
    for key, got, want in legacy_checks:
        if got != want:
            problems.append("manny_mv.json[%s]: 期望登记 legacy 值 %r，实测 %r"
                            % (key, want, got))
    # legacy 段落表：sections.json；绝不对 彩虹节拍 期待 <song>.json
    legacy_sec = LEGACY_MANNY_PATHS["SECTIONS_JSON"]
    legacy_abs = _resolve(legacy_sec)
    if not os.path.isfile(legacy_abs):
        problems.append(
            "%s: 期望 legacy 段落表 %s 存在（%s 用 sections.json，"
            "不是 workflow/s01_preprod/examples/%s.json），实测不存在"
            % (legacy_abs, legacy_sec, LEGACY_SONG, LEGACY_SONG))

    # ② generic 布局同样登记
    gp = os.path.join(config_dir, "generic_mv.json")
    gdata, gerrs = _read_json(gp)
    if gerrs or not isinstance(gdata, dict):
        problems.append("%s: 期望可读 generic 配置以登记第二套 legacy 布局，"
                        "实测 %s" % (gp, "; ".join(gerrs) or "非对象"))
    else:
        for key, want in LEGACY_GENERIC_PATHS.items():
            if key == "DATA_DIR":
                continue  # generic_mv.json 不显式登记 DATA_DIR，由磁盘落盘佐证
            got = gdata.get(key)
            if got != want:
                problems.append("%s[%s]: 期望登记 legacy generic 值 %r，实测 %r"
                                % (gp, key, want, got))

    # ③ batch_songs
    entries = batch_songs
    if entries is None:
        bdata, berrs = _read_json(os.path.join(config_dir, "batch_mv.json"))
        problems += berrs
        if isinstance(bdata, dict) and isinstance(bdata.get("songs"), list):
            entries = bdata["songs"]
        else:
            entries = []
    if not isinstance(entries, (list, tuple)) or not entries:
        problems.append("batch_mv.json: 期望非空 songs 数组以核对批量布局，实测 %r"
                        % (entries,))
        entries = []
    names = []
    for i, e in enumerate(entries):
        if isinstance(e, str):
            name, sec_rel = e, derive_paths(e)["SECTIONS_JSON"]
        elif isinstance(e, dict):
            name = e.get("song")
            sec_rel = e.get("sections") or derive_paths(str(name))["SECTIONS_JSON"]
        else:
            problems.append("batch_mv.json.songs[%d]: 期望 dict 或歌名字符串，"
                            "实测 %r" % (i, e))
            continue
        if not isinstance(name, str) or not name:
            problems.append("batch_mv.json.songs[%d]: 期望 song 非空字符串，"
                            "实测 %r" % (i, name))
            continue
        names.append(name)
        d = derive_paths(name)
        # ③a 派生路径不得与 legacy 冲突（隔离失效即第三套布局）。
        # 例外：legacy 歌本身的 MV_NAME 就是「彩虹节拍_Manny」，其
        # SECTIONS_DIR 与 LEGACY_MANNY_PATHS 相同是正确的（子序列目录按
        # MV_NAME 派生），只有 MASTER_SEQ / DATA_DIR 才必须与 legacy 隔离。
        isolated_keys = (("MASTER_SEQ", "DATA_DIR") if name == LEGACY_SONG
                         else ("MASTER_SEQ", "DATA_DIR", "SECTIONS_DIR"))
        for key in isolated_keys:
            if d[key] == LEGACY_MANNY_PATHS.get(key):
                problems.append(
                    "batch[%s].derive_paths[%s]: 期望与 legacy 隔离（不等于 %r），"
                    "实测 %r（隔离失效）"
                    % (name, key, LEGACY_MANNY_PATHS[key], d[key]))
        if d["MASTER_SEQ"] == LEGACY_GENERIC_PATHS["MASTER_SEQ"]:
            problems.append("batch[%s].derive_paths[MASTER_SEQ]: 期望不等于 "
                            "legacy generic %r，实测 %r"
                            % (name, LEGACY_GENERIC_PATHS["MASTER_SEQ"],
                               d["MASTER_SEQ"]))
        # ③b SECTIONS_JSON 真值：batch 歌用 <song>.json；legacy 歌用 sections.json
        if name == LEGACY_SONG:
            # 明确禁止 derive_paths("彩虹节拍") 期待 workflow/s01_preprod/examples/彩虹节拍.json
            want_rel = LEGACY_MANNY_PATHS["SECTIONS_JSON"]
        else:
            want_rel = d["SECTIONS_JSON"]
        want_abs = _resolve(want_rel)
        if not os.path.isfile(want_abs):
            problems.append("%s: 期望 batch[%s] 段落表 %s 真实存在，实测不存在"
                            % (want_abs, name, want_rel))
        # ③c 配置登记的 sections 必须与契约派生一致（外部真值）
        if isinstance(e, dict) and e.get("sections"):
            got_abs = _resolve(str(e["sections"]))
            if os.path.normcase(os.path.abspath(got_abs)) != \
                    os.path.normcase(os.path.abspath(want_abs)):
                problems.append(
                    "batch_mv.json[%s].sections: 期望 %r（契约派生 %r），实测 %r"
                    % (name, want_abs, want_rel, got_abs))

    # ④ LAYOUT_TRANSITION 只允许 legacy_manny / batch_isolated 两套布局
    tr = layout_transition
    if tr is None and names and base:
        try:
            tr = derive_config(
                base, {"song": names[0], "music": base.get("MUSIC", ""),
                       "bpm": base.get("BPM")}, 120)["LAYOUT_TRANSITION"]
        except Exception as exc:
            problems.append("LAYOUT_TRANSITION: derive_config 重算失败 %r" % (exc,))
            tr = None
    if not isinstance(tr, dict):
        problems.append("LAYOUT_TRANSITION: 期望 derive_config 产出的 dict"
                        "（显式登记双布局），实测 %r" % (type(tr).__name__,))
    else:
        seen = set()
        for key in ("from", "to"):
            v = tr.get(key)
            seen.add(v)
            if v not in ALLOWED_LAYOUTS:
                problems.append("LAYOUT_TRANSITION[%s]: 期望只允许 %s 两套布局，"
                                "实测第三套 %r" % (key, list(ALLOWED_LAYOUTS), v))
        layouts = tr.get("layouts")
        if not isinstance(layouts, (list, tuple, set, frozenset)):
            problems.append("LAYOUT_TRANSITION.layouts: 期望登记允许布局列表，"
                            "实测 %r" % (layouts,))
            layouts = ()
        for v in layouts:
            seen.add(v)
            if v not in ALLOWED_LAYOUTS:
                problems.append("LAYOUT_TRANSITION.layouts: 期望只允许 %s 两套布局，"
                                "实测第三套 %r" % (list(ALLOWED_LAYOUTS), v))
        present = set(str(x) for x in seen if x is not None)
        if not {LEGACY_LAYOUT, BATCH_LAYOUT} <= present:
            problems.append("LAYOUT_TRANSITION: 期望同时登记 %s 与 %s 两套布局，"
                            "实测只有 %s"
                            % (LEGACY_LAYOUT, BATCH_LAYOUT, sorted(present)))
        keys = tr.get("keys")
        if not isinstance(keys, dict) or not keys:
            problems.append("LAYOUT_TRANSITION.keys: 期望登记 ISOLATED_KEYS 中 "
                            "base 与派生值不同的键（非空 dict），实测 %r"
                            % (keys,))
        else:
            legacy_vals = set(str(v) for v in LEGACY_MANNY_PATHS.values())
            for k, item in keys.items():
                if k not in ISOLATED_KEYS:
                    problems.append("LAYOUT_TRANSITION.keys[%s]: 期望键属于 "
                                    "ISOLATED_KEYS，实测第三类键 %r" % (k, k))
                if not isinstance(item, dict) or \
                        "base" not in item or "derived" not in item:
                    problems.append("LAYOUT_TRANSITION.keys[%s]: 期望 "
                                    "{'base':..., 'derived':...}，实测 %r"
                                    % (k, item))
                    continue
                b_val, d_val = item["base"], item["derived"]
                if b_val == d_val:
                    problems.append("LAYOUT_TRANSITION.keys[%s]: 期望 "
                                    "base != derived（真实差异），实测都等于 %r"
                                    % (k, b_val))
                if str(b_val) not in legacy_vals and \
                        str(b_val) != str(base.get(k)):
                    problems.append(
                        "LAYOUT_TRANSITION.keys[%s].base=%r: 期望属于 "
                        "LEGACY_MANNY_PATHS 登记值或 manny_mv.json 原值，"
                        "实测疑似第三套布局" % (k, b_val))
                derived_vals = set(str(derive_paths(nm).get(k)) for nm in names)
                if str(d_val) not in derived_vals:
                    problems.append(
                        "LAYOUT_TRANSITION.keys[%s].derived=%r: 期望落在 batch "
                        "模板派生值 %s 内，实测疑似第三套布局"
                        % (k, d_val, sorted(derived_vals)))
    return problems


# --------------------------------------------------------------------------
# 5. 报告链外部验收（宿主侧调用，纯 stdlib）
# --------------------------------------------------------------------------
def verify_bundle(batch_path, *, run_start=None, content_root=None,
                  strict=True):
    """逐份重算 + 磁盘真值/内容事实交叉核对。返回 problems（空 = 通过）。

    不信任 payload 里的任何自报结论：verdict/counts/checks 一律走
    mv_report.verify_report 重算；产物存在性与内容一律由 disk_truth 现场清点；
    报告登记的 disk 关键字段必须与 truth["content"] 现场重算值相等。
    """
    problems = []
    # 默认（真实工程）必须核对 Content 根确实指向本工程；外部注入的临时
    # content_root 是负例自证用的假树，不套用工程根判据。
    if content_root is None:
        problems += ["工程根: %s" % p for p in content_root_problems()]
        mod = get_ua_module()
        if mod is None or not hasattr(mod, "verify_ude_assets"):
            problems.append(
                "verify_bundle(%s): 期望 "
                "verify_ude_assets.verify_ude_assets(content_root=None) "
                "可做全量 UDE 资产体检，实测模块不可用（%s）；不静默放行"
                % (batch_path, _UA_IMPORT_ERROR or "未 import"))
        else:
            try:
                res = mod.verify_ude_assets(content_root=content_root)
            except Exception as exc:
                problems.append("verify_bundle(%s): verify_ude_assets 抛异常 %r"
                                % (batch_path, exc))
            else:
                if not (isinstance(res, (tuple, list)) and len(res) == 3):
                    problems.append(
                        "verify_bundle(%s): 期望 verify_ude_assets 返回 "
                        "(checks, facts, problems)，实测 %r"
                        % (batch_path, type(res).__name__))
                elif not isinstance(res[2], (list, tuple)):
                    problems.append(
                        "verify_bundle(%s): 期望 verify_ude_assets problems "
                        "是列表，实测 %r"
                        % (batch_path, type(res[2]).__name__))
                else:
                    problems += ["全量 UDE 资产体检: %s" % x for x in res[2]]
    problems += mv_report.verify_report(
        batch_path, run_start=run_start, strict_warn=strict,
        require_checks=True, require_sources=True)
    data, errs = _read_json(batch_path)
    problems += errs
    if data is None:
        return problems

    payload = data.get("payload") or {}
    songs = list((payload.get("songs") or {}).keys())
    cfg = payload.get("config") or ""
    batch_run_id = data.get("run_id")
    excluded = payload.get("excluded") or []
    notes = payload.get("notes") or {}
    checks = payload.get("checks") or {}

    # 候选集合必须由 batch_mv.json 现场读出，不能只信报告自报的 songs。
    cfg_data, cfg_errs = _read_json(cfg) if cfg and os.path.isfile(cfg) \
        else (None, ["批量配置不存在: %s" % cfg])
    problems += cfg_errs
    if cfg_data:
        declared = [e["song"] for e in cfg_data.get("songs") or []]
        if set(declared) != set(songs):
            problems.append("报告 songs=%s 与 batch_mv.json 候选=%s 不一致" %
                            (sorted(songs), sorted(declared)))
        if len(excluded) != len(cfg_data.get("excluded") or []):
            problems.append("excluded 条目数与 batch_mv.json 不一致")
        for item in cfg_data.get("excluded") or []:
            if item["song"] in songs:
                problems.append("被排除的歌曲 %s 却出现在生成结果里" % item["song"])

    eligible = [s for s in songs if payload.get("songs", {}).get(s, {}).get("generated")]
    _v, _c, lv = levels_verdict(checks, required_batch_checks(songs, eligible),
                                strict_warn=strict)
    problems += lv
    if data.get("verdict") != mv_report.VERDICT_PASS:
        problems.append("批量 verdict=%s 不是 PASS" % data.get("verdict"))
    if data.get("run_complete") is not True or data.get("full_coverage") is not True:
        problems.append("run_complete / full_coverage 不是 True")

    # excluded 必须有非空理由，且理由要写进 notes
    for item in excluded:
        if not str(item.get("reason") or "").strip():
            problems.append("excluded %s 缺 reason" % item.get("song"))
    for song in songs:
        r = payload["songs"][song]
        if r.get("bpm_placeholder") and not notes.get(song, {}).get("bpm_placeholder_documented"):
            problems.append("%s 使用占位 BPM 但未在 notes 逐首标注" % song)

    audit_path = payload.get("audit_report")
    if not audit_path or not os.path.isfile(audit_path):
        problems.append("ContentAudit 报告不存在: %r" % audit_path)
    else:
        problems += mv_report.verify_report(
            audit_path, run_start=run_start, strict_warn=strict,
            require_checks=True, require_sources=True)
        ad, ae = _read_json(audit_path)
        problems += ae
        if ad:
            if ad.get("run_id") != batch_run_id:
                problems.append("ContentAudit run_id 与批量报告不一致")
            audit_songs = (ad.get("payload") or {}).get("songs") or {}
            for song in (cfg_data or {}).get("songs", []):
                name = song["song"]
                ac = (audit_songs.get(name) or {}).get("checks") or {}
                _v, _c, lv = levels_verdict(ac, REQUIRED_AUDIT_CHECKS,
                                            strict_warn=strict)
                problems += ["体检 %s: %s" % (name, p) for p in lv]

    # 逐首单曲报告 + 磁盘真值 + 报告登记与 content 现场重算交叉比对
    for song in eligible:
        r = payload["songs"][song]
        rp = r.get("report_path")
        if not rp or not os.path.isfile(rp):
            problems.append("%s 单曲报告不存在: %r" % (song, rp))
            continue
        problems += mv_report.verify_report(
            rp, run_start=run_start, strict_warn=strict,
            require_checks=True, require_sources=True)
        sd, se = _read_json(rp)
        problems += se
        if sd:
            if sd.get("run_id") != batch_run_id:
                problems.append("%s 单曲 run_id 与批量报告不一致" % song)
            sc = (sd.get("payload") or {}).get("checks") or {}
            _v, _c, lv = levels_verdict(sc, REQUIRED_SINGLE_CHECKS,
                                        strict_warn=strict)
            problems += ["单曲 %s: %s" % (song, p) for p in lv]
        sec_file = sections_abs_path(r.get("sections") or
                                     derive_paths(song)["SECTIONS_JSON"])
        truth = disk_truth(song, sec_file, content_root=content_root)
        problems += ["磁盘 %s: %s" % (song, p) for p in truth["problems"]]
        claimed = r.get("disk") or {}
        if claimed and (claimed.get("sec_count") != truth["sec_count"] or
                        claimed.get("master_exists") != truth["master_exists"]):
            problems.append("%s 报告登记的磁盘事实与现场清点不一致" % song)
        content = truth.get("content") or {}
        for key in ("master_sha256", "sec_count", "sec_names"):
            want = content.get(key)
            if key not in claimed:
                problems.append(
                    "%s %s: payload.songs[%s].disk 缺键 %s，期望登记现场重算值 %r，"
                    "实测缺登记（不许静默跳过）"
                    % (song, batch_path, song, key, want))
            elif claimed[key] != want:
                problems.append(
                    "%s %s: payload.songs[%s].disk.%s=%r 与现场 "
                    "content.%s=%r 不一致（期望 %r，实测 %r）"
                    % (song, batch_path, song, key, claimed[key], key, want,
                       want, claimed[key]))
    return problems


# --------------------------------------------------------------------------
# 6. 常驻负例自证（保留原有 15 项 + 新增内容判据/布局登记负例）
# --------------------------------------------------------------------------
def selftest():
    passed, total = 0, 0
    prev = _UA_OVERRIDE
    set_ua_module(make_selftest_ua())
    try:
        def reject(cond, label):
            nonlocal passed, total
            total += 1
            if cond:
                passed += 1
            else:
                print("  [NEG NOT REJECTED] %s" % label)

        def dump(path, obj):
            folder = os.path.dirname(os.path.abspath(path))
            os.makedirs(folder, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(obj, f, ensure_ascii=False, indent=2)
                f.write("\n")

        def tree(td, song, ids, *, empty_master=False, sec_wrong=False,
                 master_tokens=None, table_tokens=None):
            sec = os.path.join(td, "sections.json")
            dump(sec, {"song": song, "fps": 30.0,
                       "sections": [{"id": i} for i in ids]})
            p = derive_paths(song)
            mp = game_to_disk(p["MASTER_SEQ"], td)
            if empty_master:
                write_selftest_uasset(mp, empty=True)
            elif master_tokens is not None:
                write_selftest_uasset(mp, master_tokens)
            else:
                write_selftest_uasset(mp)
            for name in TABLE_NAMES:
                fp = game_to_disk("%s/%s" % (p["DATA_DIR"], name), td)
                if table_tokens is not None:
                    write_selftest_uasset(fp, table_tokens)
                else:
                    write_selftest_uasset(fp)
            sdir = game_dir_to_disk(p["SECTIONS_DIR"], td)
            os.makedirs(sdir, exist_ok=True)
            for i in ids:
                fname = "SEC_%s.uasset" % i
                if sec_wrong and i == ids[-1]:
                    fname = "SEC_Wrong.uasset"
                write_selftest_uasset(os.path.join(sdir, fname))
            return sec

        # ---- 原有 15 项 --------------------------------------------------
        p = derive_paths("最初的翅膀")
        total += 1
        if p["MV_NAME"] == "最初的翅膀_Manny" and \
                p["SECTIONS_DIR"] == "/Game/MV/Sequences/最初的翅膀_Manny/Sections":
            passed += 1
        else:
            print("  [POS FAILED] derive_paths 基线")

        total += 1
        root_problems = content_root_problems()
        if not root_problems:
            passed += 1
        else:
            print("  [POS FAILED] Content 根: %s" % root_problems)
        total += 2
        if game_to_disk(p["MASTER_SEQ"]).startswith(
                os.path.join(CONTENT_ROOT, "UDE") + os.sep):
            passed += 1
        else:
            print("  [POS FAILED] game_to_disk 落在错误的 Content 根: %s" %
                  game_to_disk(p["MASTER_SEQ"]))
        if content_root_problems(os.path.dirname(MV_SETUP)):
            passed += 1
        else:
            print("  [NEG NOT REJECTED] 错误工程根未被拒")

        drift = dict(p)
        drift["MASTER_SEQ"] = "/Game/MV/Sequences/最初的翅膀/MV_Master_Fritia"
        reject(drift["MASTER_SEQ"] != derive_paths("最初的翅膀")["MASTER_SEQ"],
               "路径模板漂移")

        full = {k: "PASS" for k in REQUIRED_AUDIT_CHECKS}
        v, c, pr = levels_verdict(full, REQUIRED_AUDIT_CHECKS)
        total += 1
        if v == "PASS" and not pr and c["PASS"] == len(REQUIRED_AUDIT_CHECKS):
            passed += 1
        else:
            print("  [POS FAILED] 全 PASS 体检")

        lack = dict(full)
        lack.pop("duration_match")
        reject(levels_verdict(lack, REQUIRED_AUDIT_CHECKS)[0] == "FAIL", "缺必检项")
        reject(levels_verdict({}, REQUIRED_AUDIT_CHECKS)[0] == "FAIL", "空 checks")
        reject(levels_verdict({"x": "MAYBE"}, ("x",))[0] == "FAIL", "非法等级")
        info = {k: "INFO" for k in REQUIRED_AUDIT_CHECKS}
        reject(not eligible_of(info), "全 INFO 不得算合格")
        one_fail = dict(full)
        one_fail["char_mesh"] = "FAIL"
        reject(not eligible_of(one_fail), "任一 FAIL 不得算合格")
        warn = {k: "WARN" for k in REQUIRED_AUDIT_CHECKS}
        reject(levels_verdict(warn, REQUIRED_AUDIT_CHECKS)[0] == "FAIL",
               "WARN strict 即 FAIL")

        with tempfile.TemporaryDirectory(prefix="udecontract_") as td:
            sec = os.path.join(td, "sections.json")
            dump(sec, {"song": "测试", "fps": 30.0,
                       "sections": [{"id": "Intro"}, {"id": "Outro"}]})
            t = disk_truth("测试", sec, content_root=td)
            reject(bool(t["problems"]), "磁盘缺主序列/数据表/SEC")
            root = game_dir_to_disk(derive_paths("测试")["SECTIONS_DIR"], td)
            os.makedirs(root, exist_ok=True)
            for name in ("SEC_Intro", "SEC_Outro"):
                open(os.path.join(root, name + ".uasset"), "w").close()
            t = disk_truth("测试", sec, content_root=td)
            reject(t["sec_count"] == 2 and t["expected_sec_count"] == 2,
                   "SEC 数量真值重算")
            with open(sec, "w", encoding="utf-8") as f:
                f.write("{broken")
            reject(any("段落表不可读" in x for x in
                       disk_truth("测试", sec, content_root=td)["problems"]),
                   "损坏段落表")

        # ---- 新增：内容判据正例 + 4 个 P0 负例 ------------------------
        with tempfile.TemporaryDirectory(prefix="udecontract_pos_") as td:
            sec = tree(td, "测试", ["Intro", "Outro"])
            t = disk_truth("测试", sec, content_root=td)
            total += 1
            if (t["problems"] == [] and t["content"]["master_sha256"]
                    and t["content"]["sec_names"] ==
                    ["SEC_Intro.uasset", "SEC_Outro.uasset"]):
                passed += 1
            else:
                print("  [POS FAILED] 合法内容资产树: %s" % t["problems"])

        with tempfile.TemporaryDirectory(prefix="udecontract_zero_") as td:
            sec = tree(td, "测试", ["Intro", "Outro"], empty_master=True)
            t = disk_truth("测试", sec, content_root=td)
            reject(any("0 字节" in x or "size>=" in x for x in t["problems"]),
                   "0 字节资产被拒")

        with tempfile.TemporaryDirectory(prefix="udecontract_secname_") as td:
            sec = tree(td, "测试", ["Intro", "Outro"], sec_wrong=True)
            t = disk_truth("测试", sec, content_root=td)
            reject(any("SEC 文件名集合" in x for x in t["problems"]),
                   "SEC 名字不符被拒")

        with tempfile.TemporaryDirectory(prefix="udecontract_track_") as td:
            tokens = [x for x in SELFTEST_ASSET_TOKENS
                      if x != "MovieSceneSkeletalAnimationTrack"]
            sec = tree(td, "测试", ["Intro", "Outro"], master_tokens=tokens)
            t = disk_truth("测试", sec, content_root=td)
            reject(any("期望命中类名/引用信号" in x and
                       "MovieSceneSkeletalAnimationTrack" in x
                       for x in t["problems"]),
                   "主序列缺轨道类被拒")

        with tempfile.TemporaryDirectory(prefix="udecontract_rows_") as td:
            tokens = [x for x in SELFTEST_ASSET_TOKENS
                      if not (x.startswith("Bar_") or x.startswith("Block_"))]
            sec = tree(td, "测试", ["Intro", "Outro"], table_tokens=tokens)
            t = disk_truth("测试", sec, content_root=td)
            reject(any("row_names 非空" in x for x in t["problems"]),
                   "DataTable 缺行名被拒")

        # ---- 新增：非 /Game/ 前缀 / 布局登记 --------------------------
        try:
            game_to_disk("/Engine/Foo/Bar")
            got_value_error = False
        except ValueError as exc:
            got_value_error = "/Game/" in str(exc)
        reject(got_value_error, "非 /Game/ 前缀必须 raise ValueError")

        base, _e = _read_json(MANNY_CONFIG)
        total += 1
        layout_probs = check_layout_registry(base, [LEGACY_SONG])
        if not layout_probs and not any("彩虹节拍.json" in x for x in layout_probs):
            passed += 1
        else:
            print("  [POS FAILED] 不得对彩虹节拍期待 <song>.json: %s"
                  % layout_probs)

        tr_bad = json.loads(json.dumps(
            derive_config(base or {}, {"song": "最初的翅膀",
                                       "music": "", "bpm": 120},
                          120)["LAYOUT_TRANSITION"]))
        tr_bad["layouts"] = [LEGACY_LAYOUT, BATCH_LAYOUT, "third_layout"]
        reject(any("第三套" in x for x in check_layout_registry(
            base, ["最初的翅膀", "秦王破阵歌", "青云之恋"],
            layout_transition=tr_bad)),
            "LAYOUT_TRANSITION 第三套布局被拒")
    finally:
        set_ua_module(prev)
    print("SELFTEST=%d/%d" % (passed, total))
    return passed, total


def main(argv=None):
    ap = argparse.ArgumentParser(description="UDE 批量 MV 跨案例契约")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--paths")
    a = ap.parse_args(argv)
    if a.selftest:
        ok, n = selftest()
        print("VERDICT=%s" % ("PASS" if ok == n else "FAIL"))
        return 0 if ok == n else 1
    if a.paths:
        print(json.dumps(derive_paths(a.paths), ensure_ascii=False, indent=2))
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
