# -*- coding: utf-8 -*-
"""UDE 资产「内容级」验收器（宿主 Python 直接跑，纯 stdlib，不 import unreal）。

为什么需要这个工具
------------------
既有验收口径只查「文件存在 + SEC_* 个数」：一个 0 字节的空 .uasset 正例就能
全绿（已实证）。本工具不信任文件名、体积、历史报告里的自报数字，改为直接读
二进制、现场重算 UDE 资产真值：

  * ASCII + UTF-16LE 双解码字符串扫描（UE package magic C1 83 2A 9E）；
  * 类名 / 行名 / /Game/ 引用 / SongId / 轨道类 / SEC_ 段落全部从字节里重算；
  * 所有引用用 CONTRACT.game_to_disk 现场核对真实落盘 .uasset / .umap；
  * 判据全部是「集合相等、连续、最小值、真实性」，不写死 rows=115 / 58 / 12
    这类历史报告数字；实测数字只进 facts。

版本边界（必须诚实标注）
------------------------
工程内 Tools/tools_parse_uasset.py 把 UE4 版本号硬编码成 1013，实测本工程
header ints 为 (-1641380927, -9, 864, 522, 1018, 0, ...) 即 ver_ue4=522 /
ver_ue5=1018，按 1013 解析会抛 struct.error。因此本工具**不解析包结构**，
只读原始字节 + 前 24 字节头整数做证据登记。

CLI:
    python verify_ude_assets.py --verify
    python verify_ude_assets.py --json
    python verify_ude_assets.py --report
    python verify_ude_assets.py --selftest
输出统一 VERDICT=PASS / VERDICT=FAIL，退出码 0 / 1。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import struct
import sys
import tempfile

# ---------------------------------------------------------------------------
# 唯一契约层 + 统一报告 / 日志（禁止修改，直接 import）
# ---------------------------------------------------------------------------
HERE = os.path.dirname(os.path.abspath(__file__))
MV_SETUP = os.path.dirname(os.path.dirname(HERE))
for _p in (HERE, MV_SETUP):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import ude_batch_contract as CONTRACT  # noqa: E402
import mv_log  # noqa: E402
import mv_report  # noqa: E402


# ---------------------------------------------------------------------------
# 常量（现场实测事实，只作判据下限 / 集合基准，不作历史行数硬断言）
# ---------------------------------------------------------------------------
MAGIC = bytes.fromhex("C1832A9E")
MIN_ASSET_BYTES = 1024
EXPECTED_UASSET_COUNT = 18
EXPECTED_ANIM_COUNT = 12
# 真实 MotionBlocks 的字符串表里只有 10 个「完整」Anim 引用；另 2 个是 UE
# FName 的 base name（Anim_High_Rhythm_Dance / Anim_Mid_Rhythm_Dance），完整
# 名字由 base+number 在反序列化时拼出，二进制串里不存在。这是扫描能力边界，
# 不是资产缺失，因此下限取现场实测的 10，前缀 token 另作交叉验证。
MIN_ANIM_REF_COUNT = 10
MIN_BLOCK_COUNT = 50

REPORT_STEM = "UDEAssetAudit_result"
GENERATOR = "UDEAssetAudit"

SEC_ORDER = (
    "SEC_Intro", "SEC_Verse1", "SEC_PreChorus", "SEC_Chorus1",
    "SEC_Verse2", "SEC_Chorus2", "SEC_Outro",
)
EXPECTED_SEC_IDS = frozenset(SEC_ORDER)

REQUIRED_ASSET_CHECKS = (
    "ude_present",                  # Content/UDE 存在且子目录齐全
    "asset_count",                  # 18 个 .uasset
    "all_magic",                   # 全部 UE package magic
    "all_nontrivial",              # 全部 >= 1024 B（挡住 0 字节假正例）
    "legacy_generic_tables",       # 2 表类名 + Dance_000=1 且 Block_=0，不按体积判空
    "legacy_generic_seq",          # MV_Generic 类名 + SEC_=0
    "legacy_songid",               # SongId=MV_Generic
    "manny_bars_count",            # 两份 MusicBars Bar_ 集合相等且 >0
    "manny_blocks",                # Block 集合 >=50 且从 Block_000 连续
    "manny_asset_refs",            # Anim_* 引用去重 >=12 且每个真实落盘
    "manny_seq_tracks",            # 4 类轨道 + MovieSceneSubTrack
    "manny_sec_refs",              # 7 个 SEC_* 集合 == EXPECTED_SEC_IDS
    "generic_vs_manny_isolated",   # 两代 SongId / 包路径可区分，无跨代引用
    "anims_are_animsequence",      # 12 支是 AnimSequence 而非 LevelSequence
    "anims_skeleton",              # 12 支引用 SKM_Manny 且骨架资产真实存在
    "anims_count",                 # 12 支动画
    "music_ref_exists",            # 主序列引用的 /Game/MV/Music/... 真实存在
    "stage_map_exists",            # /Game/MV/Maps/MV_Stage 真实存在（.umap 兼容）
    "sec_shell_registered",        # 7 个 UDE 外空壳 SEC 单列登记，不计 FAIL
)

# 固定相对路径（Content/UDE 下，统一用 / 分隔）
LEGACY_MOTION_REL = "Data/DT_UDE_MotionBlocks.uasset"
LEGACY_BARS_REL = "Data/DT_UDE_MusicBars.uasset"
LEGACY_SEQ_REL = "MV_Generic/MV_UDE_Generic.uasset"
MANNY_MOTION_REL = "Data/Manny/DT_UDE_MotionBlocks.uasset"
MANNY_BARS_REL = "Data/Manny/DT_UDE_MusicBars.uasset"
MANNY_SEQ_REL = "MV_Manny/MV_UDE_Manny.uasset"

LEGACY_RELS = (LEGACY_MOTION_REL, LEGACY_BARS_REL, LEGACY_SEQ_REL)
MANNY_FIXED_RELS = (MANNY_MOTION_REL, MANNY_BARS_REL, MANNY_SEQ_REL)
FIXED_EXPECTED_RELS = LEGACY_RELS + MANNY_FIXED_RELS

UDE_SUBDIRS = ("", "Data", "Data/Manny", "MV_Generic", "MV_Manny",
               "Motions", "Motions/Manny_Dance")

MOTION_GAME_DIR = "/Game/UDE/Motions/Manny_Dance"
MUSIC_PREFIX = "/Game/MV/Music/"
STAGE_GAME_PATH = "/Game/MV/Maps/MV_Stage"
SKELETON_GAME_PATH = "/Game/Characters/Mannequins/Meshes/SKM_Manny"
SEC_SHELL_GAME_DIR = "/Game/MV/Sequences/彩虹节拍_Manny/Sections"

BASE_TRACK_CLASSES = (
    "MovieSceneAudioTrack",
    "MovieSceneCameraCutTrack",
    "MovieSceneSkeletalAnimationTrack",
)
KNOWN_TRACK_CLASSES = BASE_TRACK_CLASSES + ("MovieSceneSubTrack",)
KNOWN_CLASS_TOKENS = frozenset(KNOWN_TRACK_CLASSES) | {
    "FbxAnimSequenceImportData",
}

# 两代 UDE 包路径标记：只用于「跨代引用」判据，不涉共享的 /Game/MV/* 资源
LEGACY_MARKERS = ("/Game/UDE/MV_Generic", "/Game/UDE/Data/DT_UDE_")
MANNY_MARKERS = ("/Game/UDE/MV_Manny", "/Game/UDE/Data/Manny",
                 "/Game/UDE/Motions/Manny_Dance")

BASE_SONG_ID_LITERALS = frozenset({"MV_Generic", "彩虹节拍_Manny", "MV_Manny"})
BASE_CHINESE_SONGS = frozenset({
    "彩虹节拍", "最初的翅膀", "秦王破阵歌", "青云之恋", "最初的声音",
})
FALLBACK_BATCH_SONGS = ("最初的翅膀", "秦王破阵歌", "青云之恋")

KNOWN_LIMITS = (
    "payload_sha256 是无密钥 SHA256：主动改完再重签并对齐文件 mtime 仍可伪造，"
    "sources / run_start 只是带外时序证据，不是密码学来源证明。",
    "二进制字符串扫描（ASCII + UTF-16LE 双解码）不等于 UE 反序列化；"
    "不解析包结构：工程 tools_parse_uasset.py 按 1013 硬编码解析 ver_ue5=1018 "
    "会抛 struct.error，绝不能使用。头整数只作证据登记。",
    "7 个 SEC_* 空壳 LevelSequence 位于 Content/MV/Sequences/彩虹节拍_Manny/Sections/，"
    "在 Content/UDE 之外；mv_timeline.py 只建资产 + range 不写轨道，"
    "属已知豁免：单列登记、不因内容为空计 FAIL。",
    "BPM / 小节网格为结构占位（段落表未提供 BPM 时按 default_bpm 生成），属已知豁免。",
    "两代产物（11-10 Generic 3 个 / 11-14 Manny 15 个）只做分类登记，"
    "工程禁止删除文件，清理必须人工执行，禁止脚本删除。",
)

# 假资产树用的 12 支动画名（只为自证造树，不参与任何硬断言）
ANIM_NAMES = (
    "Anim_High_Rhythm_Dance_01", "Anim_High_Rhythm_Dance_05",
    "Anim_High_Rhythm_Dance_08", "Anim_High_Rhythm_Dance_11",
    "Anim_Mid_Rhythm_Dance_01", "Anim_Mid_Rhythm_Dance_05",
    "Anim_Mid_Rhythm_Dance_10", "Anim_Moonwalk_Dance_01",
    "Anim_Short_Dance_01", "Anim_Short_Dance_08",
    "Anim_Slow_Rhythm_Dance_01", "Anim_Slow_Rhythm_Dance_03",
)
MUSIC_GAME_PATH = "/Game/MV/Music/彩虹节拍音频"
MANNY_SONG_ID = "彩虹节拍_Manny"


# ---------------------------------------------------------------------------
# 字符串提取（不解析包结构）
# ---------------------------------------------------------------------------
_ASCII_RUN_RE = re.compile(rb"[ -~]{4,}")
# UTF-16LE 解码后同样做「可打印串」扫描；字符类扩到 CJK，才能完整恢复
# /Game/MV/Music/彩虹节拍音频 这类含中文的引用（ASCII 正则会在中文处断开）。
_WIDE_RUN_RE = re.compile(r"[ -~\u4e00-\u9fff]{4,}")
_GAME_REF_RE = re.compile(r"/Game/[A-Za-z0-9_/\u4e00-\u9fff.-]+")
_SCRIPT_CLASS_RE = re.compile(r"/Script/[A-Za-z0-9_.]+")
_ROW_NAME_RE = re.compile(r"(?:Bar|Block|Dance)_[0-9]+")
_SEC_ID_RE = re.compile(r"SEC_[A-Za-z0-9_]+")
_ANIM_TOKEN_RE = re.compile(r"Anim_[A-Za-z0-9_]+")
MAX_STRING_CHARS = 8192  # 超长串只可能是二进制噪音（真实 FString 不会这么长）


def _batch_songs():
    """批量候选歌名：现场读 batch_mv.json，读不到才退回常量。"""
    cfg = os.path.join(HERE, "batch_mv.json")
    try:
        with open(cfg, "r", encoding="utf-8") as f:
            data = json.load(f)
        songs = [str(e["song"]) for e in (data.get("songs") or [])
                 if isinstance(e, dict) and e.get("song")]
        if songs:
            return tuple(songs)
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return FALLBACK_BATCH_SONGS


def _song_vocabulary():
    """返回 (已知 SongId 字面量, 已知中文歌名)；配置可读时现场补充。"""
    literals = set(BASE_SONG_ID_LITERALS)
    names = set(BASE_CHINESE_SONGS)
    for cfg_name in ("generic_mv.json", "manny_mv.json", "batch_mv.json"):
        path = os.path.join(HERE, cfg_name)
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("MV_NAME"):
            literals.add(str(data["MV_NAME"]))
        for key in ("songs", "excluded"):
            for item in (data.get(key) or []):
                if isinstance(item, dict) and item.get("song"):
                    names.add(str(item["song"]))
    names.update(_batch_songs())
    return frozenset(literals), frozenset(names)


def _song_patterns():
    """(字面量, 带非 ASCII 单词边界的编译正则)；中文歌名同样按边界取。"""
    literals, names = _song_vocabulary()
    out = []
    for token in sorted(literals | names):
        out.append((token, re.compile(
            r"(?<![A-Za-z0-9_])" + re.escape(token) + r"(?![A-Za-z0-9_])")))
    return tuple(out), frozenset(literals)


def _extract_strings(data):
    """ASCII 串 ∪ UTF-16LE 解码串。两集合并集，供所有内容判据复用。"""
    strings = set()
    for raw in _ASCII_RUN_RE.findall(data):
        if 4 <= len(raw) <= MAX_STRING_CHARS:
            strings.add(raw.decode("ascii", "ignore"))
    # UE 的 FString 不保证 2 字节对齐到文件起点：实测中文音乐路径
    # '/Game/MV/Music/彩虹节拍音频' 只在 offset=1 解码时可见，offset=0 全丢。
    # 两种对齐都扫，才能拿到完整 /Game/ 引用；错位解码的乱码不会命中
    # _WIDE_RUN_RE 的可打印字符类，也不会被 _GAME_REF_RE 收成合法路径。
    for off in (0, 1):
        try:
            text = data[off:].decode("utf-16-le", "ignore")
        except (UnicodeError, ValueError):
            continue
        for s in _WIDE_RUN_RE.findall(text):
            if 4 <= len(s) <= MAX_STRING_CHARS:
                strings.add(s)
    return strings


def _asset_strings(path):
    """小资产（表 / 序列 / 空壳）按需再取一次原始串，供 SEC_ / 噪音统计。"""
    try:
        with open(path, "rb") as f:
            return _extract_strings(f.read())
    except OSError:
        return set()


def _header(data):
    """只读前 24 字节头整数做证据登记，绝不解析包结构。"""
    ints = []
    if len(data) >= 24:
        try:
            ints = list(struct.unpack_from("<6i", data, 0))
        except struct.error:
            ints = []
    return {
        "ints": ints,
        "ver_ue4": ints[3] if len(ints) > 3 else None,
        "ver_ue5": ints[4] if len(ints) > 4 else None,
    }


def _header_of_file(path):
    try:
        with open(path, "rb") as f:
            return _header(f.read(24))
    except OSError:
        return {"ints": [], "ver_ue4": None, "ver_ue5": None}


def _sec_ids(strings):
    out = set()
    for s in strings:
        for m in _SEC_ID_RE.findall(s):
            name = m.rstrip("_")
            if name and len(name) <= 64:
                out.add(name)
    return out


# ---------------------------------------------------------------------------
# 1. scan_asset —— 固定签名、固定字段，供其它模块 import
# ---------------------------------------------------------------------------
def scan_asset(path):
    """读原始字节，返回内容级真值。四个集合字段都是 set[str]。

    返回字段固定为：path / exists / size / magic_ok / sha256 / game_refs /
    row_names / class_names / song_ids / problems。不解析包结构（版本不兼容）。
    """
    p = os.path.abspath(path)
    result = {
        "path": p,
        "exists": False,
        "size": 0,
        "magic_ok": False,
        "sha256": "",
        "game_refs": set(),
        "row_names": set(),
        "class_names": set(),
        "song_ids": set(),
        "problems": [],
    }
    if not os.path.isfile(p):
        result["problems"].append(
            "%s：期望存在可读取的 .uasset（magic=%s 且 >=%d B）；实测文件不存在"
            % (p, MAGIC.hex().upper(), MIN_ASSET_BYTES))
        return result

    result["exists"] = True
    try:
        with open(p, "rb") as f:
            data = f.read()
    except OSError as exc:
        result["problems"].append(
            "%s：期望可读取二进制内容；实测读取失败 %r" % (p, exc))
        return result

    result["size"] = len(data)
    result["sha256"] = hashlib.sha256(data).hexdigest()
    result["magic_ok"] = data[:4] == MAGIC
    if not result["magic_ok"]:
        result["problems"].append(
            "%s：期望文件头 %s；实测 %s"
            % (p, MAGIC.hex().upper(), data[:4].hex().upper()))
    if result["size"] < MIN_ASSET_BYTES:
        result["problems"].append(
            "%s：期望 size >= %d B；实测 %d B"
            % (p, MIN_ASSET_BYTES, result["size"]))

    strings = _extract_strings(data)
    patterns, _literals = _song_patterns()

    game_refs = set()
    row_names = set()
    class_names = set()
    song_ids = set()
    for s in strings:
        game_refs.update(_GAME_REF_RE.findall(s))
        row_names.update(_ROW_NAME_RE.findall(s))
        class_names.update(_SCRIPT_CLASS_RE.findall(s))
        for token in KNOWN_CLASS_TOKENS:
            if token in s:
                class_names.add(token)
        for token, pat in patterns:
            if token in s and pat.search(s):
                song_ids.add(token)

    result["game_refs"] = game_refs
    result["row_names"] = row_names
    result["class_names"] = class_names
    result["song_ids"] = song_ids
    if not class_names:
        result["problems"].append(
            "%s：期望至少含一个类名信号（/Script/... 或已知轨道类名）；实测 0 个"
            % p)
    return result


# ---------------------------------------------------------------------------
# 通用路径 / 判据小工具
# ---------------------------------------------------------------------------
def _fmt(path, want, got):
    """每条 problem 统一写成「哪个文件、期望什么、实测什么」。"""
    return "%s：期望 %s；实测 %s" % (os.path.abspath(path), want, got)


def _blank(path):
    return {
        "path": os.path.abspath(path), "exists": False, "size": 0,
        "magic_ok": False, "sha256": "", "game_refs": set(),
        "row_names": set(), "class_names": set(), "song_ids": set(),
        "problems": [],
    }


def _norm_game_path(ref):
    """UE object path '/Game/A/B.B' -> 纯资产路径 '/Game/A/B'。"""
    if not isinstance(ref, str) or not ref.startswith("/Game/"):
        return None
    head, _sep, tail = ref.rpartition("/")
    base = tail.split(".", 1)[0]
    if not base:
        return None
    return "%s/%s" % (head, base)


def _disk_exists(game_path, root):
    """game_to_disk 现场清点；地图允许 .umap（本工程 MV_Stage 就是 .umap）。"""
    p = CONTRACT.game_to_disk(game_path, root)
    if os.path.isfile(p):
        return True
    if p.endswith(".uasset") and os.path.isfile(p[:-len(".uasset")] + ".umap"):
        return True
    return False


def _norm_refs(scan):
    return {p for p in (_norm_game_path(r) for r in scan["game_refs"]) if p}


def _collect_sec_shells(root):
    """UDE 之外的 7 个空壳 SEC：单列登记，不计 FAIL，但 facts 必须记录。"""
    shell_dir = CONTRACT.game_dir_to_disk(SEC_SHELL_GAME_DIR, root)
    records = []
    if os.path.isdir(shell_dir):
        for fn in sorted(os.listdir(shell_dir)):
            if not (fn.startswith("SEC_") and fn.endswith(".uasset")):
                continue
            ap = os.path.join(shell_dir, fn)
            s = scan_asset(ap)
            track_like = sorted(c for c in s["class_names"]
                                if c in KNOWN_TRACK_CLASSES)
            records.append({
                "path": s["path"],
                "name": fn[:-len(".uasset")],
                "size": s["size"],
                "sha256": s["sha256"],
                "magic_ok": s["magic_ok"],
                "class_names": sorted(s["class_names"]),
                "ref_count": len(s["game_refs"]),
                "track_class_count": len(track_like),
                "empty_shell": len(track_like) == 0,
                "problems": list(s["problems"]),
            })
    return shell_dir, records


# ---------------------------------------------------------------------------
# 2. verify_ude_assets —— 现场重算 19 项必检
# ---------------------------------------------------------------------------
def verify_ude_assets(content_root=None):
    """返回 (checks, facts, problems)。checks 值只允许 PASS / FAIL。"""
    root = os.path.abspath(content_root or CONTRACT.CONTENT_ROOT)
    ude_root = os.path.join(root, "UDE")
    checks = {k: "FAIL" for k in REQUIRED_ASSET_CHECKS}
    problems = []

    def judge(key, ok, path, want, got):
        if ok:
            checks[key] = "PASS"
        else:
            problems.append(_fmt(path, want, got))

    # ---- 0. 逐个读原始字节，得到 18 份内容级真值 --------------------------
    rels = []
    for dirpath, dirnames, filenames in os.walk(ude_root):
        dirnames.sort()
        filenames.sort()
        for fn in filenames:
            if fn.lower().endswith(".uasset"):
                ap = os.path.join(dirpath, fn)
                rel = os.path.relpath(ap, ude_root).replace(os.sep, "/")
                rels.append((rel, ap))
    rels.sort()
    scans = {}
    for rel, ap in rels:
        scans[rel] = scan_asset(ap)

    def S(rel):
        s = scans.get(rel)
        if s is None or not s["exists"]:
            return _blank(os.path.join(ude_root, *rel.split("/")))
        return s

    # 预期存在的 6 个固定表 / 序列缺一即写明「哪个文件、期望、实测」
    for rel in FIXED_EXPECTED_RELS:
        if rel not in scans or not scans[rel]["exists"]:
            problems.append(_fmt(
                os.path.join(ude_root, *rel.split("/")),
                "存在并可读取的固定 UDE 表/序列 .uasset",
                "文件不存在"))

    # ---- facts：每个资产 size / sha256 / 行数 / 引用数 / 头整数 ------------
    assets_facts = {}
    for rel, ap in rels:
        s = scans[rel]
        h = _header_of_file(ap)
        assets_facts[rel] = {
            "path": s["path"],
            "size": s["size"],
            "sha256": s["sha256"],
            "magic_ok": s["magic_ok"],
            "row_count": len(s["row_names"]),
            "ref_count": len(s["game_refs"]),
            "row_names": sorted(s["row_names"]),
            "game_refs": sorted(s["game_refs"]),
            "class_names": sorted(s["class_names"]),
            "song_ids": sorted(s["song_ids"]),
            "header_ints": h["ints"],
            "ver_ue4": h["ver_ue4"],
            "ver_ue5": h["ver_ue5"],
            "problems": list(s["problems"]),
        }

    anim_rels = sorted(
        rel for rel in scans
        if rel.startswith("Motions/Manny_Dance/")
        and re.match(r"Anim_[A-Za-z0-9_]+\.uasset$", rel.rsplit("/", 1)[-1])
    )
    legacy_rels = sorted(rel for rel in scans
                         if rel.startswith("Data/DT_UDE_")
                         or rel.startswith("MV_Generic/"))
    active_rels = sorted(rel for rel in scans
                         if rel.startswith("Data/Manny/")
                         or rel.startswith("MV_Manny/")
                         or rel.startswith("Motions/Manny_Dance/"))

    facts = {
        "content_root": root,
        "ude_root": ude_root,
        "expected_uasset_count": EXPECTED_UASSET_COUNT,
        "scanned_uasset_count": len(rels),
        "assets": assets_facts,
        "generations": {
            "legacy_11_10": {
                "label": "11-10 Generic（3 个）",
                "rels": legacy_rels, "count": len(legacy_rels),
            },
            "active_11_14": {
                "label": "11-14 Manny（15 个）",
                "rels": active_rels, "count": len(active_rels),
            },
        },
        "anim_rels": anim_rels,
        "package_header": {
            "note": "只读前 24 字节头整数，不解析包结构；工程 tools_parse_uasset.py "
                    "按 1013 硬编码解析 ver_ue5=1018 会抛 struct.error",
            "sample_ints": assets_facts[rels[0][0]]["header_ints"] if rels else [],
            "ver_ue4": assets_facts[rels[0][0]]["ver_ue4"] if rels else None,
            "ver_ue5": assets_facts[rels[0][0]]["ver_ue5"] if rels else None,
        },
    }

    # ---- 1. 目录 / 数量 / magic / 体积 ------------------------------------
    missing_dirs = [
        d for d in UDE_SUBDIRS
        if not os.path.isdir(os.path.join(ude_root, *[x for x in d.split("/") if x]))
    ]
    judge("ude_present", not missing_dirs, ude_root,
          "Content/UDE 及子目录 %s 全部存在" % ", ".join(UDE_SUBDIRS),
          "缺子目录 %s" % (", ".join(missing_dirs) if missing_dirs else "无"))

    judge("asset_count", len(rels) == EXPECTED_UASSET_COUNT, ude_root,
          "%d 个 .uasset（常量 EXPECTED_UASSET_COUNT）" % EXPECTED_UASSET_COUNT,
          "实测 %d 个" % len(rels))

    bad_magic = [rel for rel, _a in rels if not scans[rel]["magic_ok"]]
    judge("all_magic", not bad_magic, ude_root,
          "全部 .uasset 文件头为 %s" % MAGIC.hex().upper(),
          "magic 错/缺: %s" % (", ".join(bad_magic) if bad_magic else "无"))

    tiny = ["%s=%dB" % (rel, scans[rel]["size"]) for rel, _a in rels
            if scans[rel]["size"] < MIN_ASSET_BYTES]
    judge("all_nontrivial", not tiny, ude_root,
          "全部 .uasset size >= %d B（0 字节空文件必须被拒）" % MIN_ASSET_BYTES,
          "过小: %s" % (", ".join(tiny) if tiny else "无"))

    # ---- 2. legacy Generic 两张表：按内容判据，禁止按体积判空 ---------------
    ldt = S(LEGACY_MOTION_REL)
    lbar = S(LEGACY_BARS_REL)
    ldt_path = os.path.join(ude_root, *LEGACY_MOTION_REL.split("/"))
    lbar_path = os.path.join(ude_root, *LEGACY_BARS_REL.split("/"))

    ldt_want = {"/Script/Engine.DataTable",
                "/Script/UnrealDanceEditor.MotionBlockRow"}
    lbar_want = {"/Script/Engine.DataTable",
                 "/Script/UnrealDanceEditor.MusicBarRow"}
    dance_rows = {r for r in ldt["row_names"] if r.startswith("Dance_")}
    block_rows = {r for r in ldt["row_names"] if r.startswith("Block_")}
    lbar_rows = {r for r in lbar["row_names"] if r.startswith("Bar_")}
    legacy_tables_ok = (
        ldt_want <= ldt["class_names"]
        and lbar_want <= lbar["class_names"]
        and dance_rows == {"Dance_000"}
        and not block_rows
        and len(lbar_rows) > 0
    )
    judge("legacy_generic_tables", legacy_tables_ok, ldt_path,
          "2 表含 %s；MotionBlocks 行集合 == {'Dance_000'} 且 Block_ 为空；"
          "MusicBars 有 Bar_ 行（不按文件大小判空表）"
          % sorted(ldt_want | lbar_want),
          "MotionBlocks 类=%s 行=%s；MusicBars 类=%s Bar_行数=%d；size=%d/%d B"
          % (sorted(ldt["class_names"]), sorted(dance_rows | block_rows),
             sorted(lbar["class_names"]), len(lbar_rows),
             ldt["size"], lbar["size"]))
    facts["legacy_tables"] = {
        "motionblocks": {
            "path": ldt_path, "size": ldt["size"], "sha256": ldt["sha256"],
            "dance_rows": sorted(dance_rows), "block_rows": sorted(block_rows),
            "class_names": sorted(ldt["class_names"]),
            "note": "5780 B 的合法 1 行 legacy 表，禁止按体积判空",
        },
        "musicbars": {
            "path": lbar_path, "size": lbar["size"], "sha256": lbar["sha256"],
            "bar_count": len(lbar_rows), "class_names": sorted(lbar["class_names"]),
        },
    }

    # ---- 3. legacy 主序列：类名 + SEC_=0 -----------------------------------
    lseq = S(LEGACY_SEQ_REL)
    lseq_path = os.path.join(ude_root, *LEGACY_SEQ_REL.split("/"))
    lseq_strings = _asset_strings(lseq_path) if lseq["exists"] else set()
    lseq_secs = _sec_ids(lseq_strings)
    lseq_want = {"/Script/LevelSequence.LevelSequence"} | set(BASE_TRACK_CLASSES)
    lseq_ok = lseq_want <= lseq["class_names"] and not lseq_secs
    judge("legacy_generic_seq", lseq_ok, lseq_path,
          "含 %s 且 SEC_* 集合为空" % sorted(lseq_want),
          "类名=%s；SEC_*=%s" % (sorted(lseq["class_names"]), sorted(lseq_secs)))

    # ---- 4. legacy SongId --------------------------------------------------
    _patterns, literals = _song_patterns()
    legacy_song_literals = set()
    for rel in LEGACY_RELS:
        legacy_song_literals |= (S(rel)["song_ids"] & literals)
    legacy_song_ok = ("MV_Generic" in legacy_song_literals
                      and "彩虹节拍_Manny" not in legacy_song_literals)
    judge("legacy_songid", legacy_song_ok, ldt_path,
          "SongId 字面量含 MV_Generic 且不含彩虹节拍_Manny",
          "两代字面量=%s" % sorted(legacy_song_literals))
    facts["song_ids"] = {
        "legacy_literals": sorted(legacy_song_literals),
        "literals_vocabulary": sorted(literals),
    }

    # ---- 5. 两份 MusicBars Bar_ 集合相等且 >0（不写死 100 / 115） -----------
    mbar = S(MANNY_BARS_REL)
    bars_a = {r for r in lbar["row_names"] if r.startswith("Bar_")}
    bars_b = {r for r in mbar["row_names"] if r.startswith("Bar_")}
    bars_ok = bool(bars_a) and bars_a == bars_b
    judge("manny_bars_count", bars_ok,
          os.path.join(ude_root, *MANNY_BARS_REL.split("/")),
          "两份 MusicBars 的 Bar_ 行集合完全相等且非空（集合判据，不写死行数）",
          "legacy=%d 项 manny=%d 项；仅 legacy 有=%s；仅 manny 有=%s"
          % (len(bars_a), len(bars_b),
             sorted(bars_a - bars_b)[:8], sorted(bars_b - bars_a)[:8]))
    facts["bar_sets"] = {
        LEGACY_BARS_REL: sorted(bars_a),
        MANNY_BARS_REL: sorted(bars_b),
        "equal": bars_a == bars_b,
        "count": len(bars_a),
    }

    # ---- 6. Manny MotionBlocks：>=50 且从 Block_000 连续 --------------------
    mmotion = S(MANNY_MOTION_REL)
    mmotion_path = os.path.join(ude_root, *MANNY_MOTION_REL.split("/"))
    block_idx = set()
    for r in mmotion["row_names"]:
        if re.fullmatch(r"Block_[0-9]+", r):
            block_idx.add(int(r.split("_", 1)[1]))
    continuous = (bool(block_idx)
                  and 0 in block_idx
                  and block_idx == set(range(max(block_idx) + 1)))
    blocks_ok = len(block_idx) >= MIN_BLOCK_COUNT and continuous
    judge("manny_blocks", blocks_ok, mmotion_path,
          "Block_ 集合 >=%d 且从 Block_000 起无断档（连续性判据）" % MIN_BLOCK_COUNT,
          "实测 %d 项，min=%s max=%s，缺号=%s"
          % (len(block_idx), min(block_idx) if block_idx else None,
             max(block_idx) if block_idx else None,
             sorted(set(range(max(block_idx) + 1)) - block_idx)[:8]
             if block_idx else []))
    facts["blocks"] = {
        "count": len(block_idx), "min": min(block_idx) if block_idx else None,
        "max": max(block_idx) if block_idx else None,
        "continuous": continuous,
        "missing_indices": sorted(set(range(max(block_idx) + 1)) - block_idx)
        if block_idx else [],
    }

    # ---- 7. Manny MotionBlocks 的 Anim_* 引用 --------------------------------
    # UE FName 把 "Anim_X_01" 拆成 base "Anim_X" + number，字符串表里会同时
    # 出现「完整路径」和「不带编号的 base 前缀」。base 前缀不是资产引用，必须从
    # 落盘校验里剔除，否则 ./Anim_High_Rhythm_Dance 这类 token 会被误报缺失。
    # 但前缀也不能直接放行：每个前缀必须能匹配到磁盘上某支真实动画的名字。
    all_norm_refs = _norm_refs(mmotion)
    anim_ref_paths = sorted(p for p in all_norm_refs
                            if p.rsplit("/", 1)[-1].startswith("Anim_"))
    anim_ref_names = sorted({p.rsplit("/", 1)[-1] for p in anim_ref_paths})
    disk_anim_names = sorted(r.rsplit("/", 1)[-1].replace(".uasset", "")
                             for r in anim_rels)
    full_refs = [p for p in anim_ref_paths
                 if re.search(r"_\d{2}$", p.rsplit("/", 1)[-1])]
    prefix_refs = [p for p in anim_ref_paths if p not in full_refs]
    full_names = {p.rsplit("/", 1)[-1] for p in full_refs}
    prefix_names = {p.rsplit("/", 1)[-1] for p in prefix_refs}
    unresolved = [p for p in full_refs if not _disk_exists(p, root)]
    # 前缀必须能解释一支「尚未被完整引用覆盖」的磁盘动画，否则只是噪音。
    unmatched_prefixes = sorted(
        x for x in prefix_names
        if not any(n.startswith(x + "_") and n not in full_names
                   for n in disk_anim_names))
    # 每支磁盘动画要么有完整引用，要么由 FName 前缀+number 解释；
    # 删掉任意一个引用都会留下 uncovered，负例因此能真正咬住。
    uncovered = sorted(
        n for n in disk_anim_names
        if n not in full_names
        and not any(n.startswith(x + "_") for x in prefix_names))
    anim_tokens = set()
    for ref in mmotion["game_refs"]:
        anim_tokens.update(_ANIM_TOKEN_RE.findall(ref))
    anim_refs_ok = (len(full_refs) >= MIN_ANIM_REF_COUNT
                    and not unresolved and not unmatched_prefixes
                    and not uncovered)
    judge("manny_asset_refs", anim_refs_ok, mmotion_path,
          "完整 Anim_* 引用 >=%d、全部真实落盘，且 %d 支磁盘动画 100%% 被引用覆盖"
          % (MIN_ANIM_REF_COUNT, len(disk_anim_names)),
          "完整=%d 前缀=%d；未落盘=%s；无效前缀=%s；未覆盖动画=%s；原始 token=%d"
          % (len(full_refs), len(prefix_refs), unresolved,
             unmatched_prefixes, uncovered, len(anim_tokens)))
    facts["anim_refs"] = {
        "paths": anim_ref_paths,
        "names": anim_ref_names,
        "count": len(anim_ref_paths),
        "full_refs": full_refs,
        "prefix_refs": prefix_refs,
        "unresolved": unresolved,
        "unmatched_prefixes": unmatched_prefixes,
        "uncovered_anims": uncovered,
        "disk_anim_names": disk_anim_names,
        "raw_token_noise": sorted(anim_tokens),
    }

    # ---- 8. Manny 主序列：4 类轨道 + MovieSceneSubTrack --------------------
    mseq = S(MANNY_SEQ_REL)
    mseq_path = os.path.join(ude_root, *MANNY_SEQ_REL.split("/"))
    mseq_strings = _asset_strings(mseq_path) if mseq["exists"] else set()
    mseq_track_want = set(KNOWN_TRACK_CLASSES)
    mseq_tracks_ok = ((mseq_track_want | {"/Script/LevelSequence.LevelSequence"})
                      <= mseq["class_names"])
    judge("manny_seq_tracks", mseq_tracks_ok, mseq_path,
          "含 /Script/LevelSequence.LevelSequence 与 4 类轨道 %s"
          % sorted(mseq_track_want),
          "实测类名=%s" % sorted(mseq["class_names"]))

    # ---- 9. 主序列 SEC_* 集合 == EXPECTED_SEC_IDS ---------------------------
    sec_ids = _sec_ids(mseq_strings)
    for ref in mseq["game_refs"]:
        p = _norm_game_path(ref)
        if p:
            sec_ids |= _sec_ids([p.rsplit("/", 1)[-1]])
    sec_ok = sec_ids == set(EXPECTED_SEC_IDS)
    judge("manny_sec_refs", sec_ok, mseq_path,
          "SEC_* 集合 == %s" % sorted(EXPECTED_SEC_IDS),
          "实测 %s；多=%s 少=%s"
          % (sorted(sec_ids), sorted(sec_ids - set(EXPECTED_SEC_IDS)),
             sorted(set(EXPECTED_SEC_IDS) - sec_ids)))
    facts["sec_ids"] = {
        "master": sorted(sec_ids),
        "expected": sorted(EXPECTED_SEC_IDS),
        "equal": sec_ok,
    }

    # ---- 10. 两代隔离：SongId / 包路径可区分，无跨代引用 --------------------
    manny_song_literals = set()
    for rel in MANNY_FIXED_RELS + tuple(anim_rels):
        manny_song_literals |= (S(rel)["song_ids"] & literals)
    cross = []
    for rel in LEGACY_RELS:
        for ref in S(rel)["game_refs"]:
            if any(ref.startswith(m) for m in MANNY_MARKERS):
                cross.append("%s -> %s" % (rel, ref))
    for rel in MANNY_FIXED_RELS + tuple(anim_rels):
        for ref in S(rel)["game_refs"]:
            if any(ref.startswith(m) for m in LEGACY_MARKERS):
                cross.append("%s -> %s" % (rel, ref))
    isolated_ok = (bool(legacy_song_literals)
                   and not (legacy_song_literals & manny_song_literals)
                   and not cross)
    judge("generic_vs_manny_isolated", isolated_ok, ude_root,
          "legacy 含 MV_Generic、Manny 不含 MV_Generic，且两代 UDE 包路径无跨代引用",
          "legacy字面量=%s manny字面量=%s；跨代引用=%s"
          % (sorted(legacy_song_literals), sorted(manny_song_literals), cross[:8]))
    facts["isolation"] = {
        "legacy_literals": sorted(legacy_song_literals),
        "manny_literals": sorted(manny_song_literals),
        "cross_generation_refs": cross,
        "legacy_markers": list(LEGACY_MARKERS),
        "manny_markers": list(MANNY_MARKERS),
    }
    facts["song_ids"]["manny_literals"] = sorted(manny_song_literals)

    # ---- 11. 12 支动画必须是 AnimSequence，不是 LevelSequence ---------------
    bad_anim_class = []
    for rel in anim_rels:
        cls = S(rel)["class_names"]
        if ("/Script/Engine.AnimSequence" not in cls
                or "/Script/LevelSequence.LevelSequence" in cls):
            bad_anim_class.append("%s: %s" % (rel, sorted(cls)))
    anim_class_ok = bool(anim_rels) and not bad_anim_class
    judge("anims_are_animsequence", anim_class_ok,
          os.path.join(ude_root, "Motions", "Manny_Dance"),
          "%d 支全部含 /Script/Engine.AnimSequence 且不含 "
          "/Script/LevelSequence.LevelSequence" % EXPECTED_ANIM_COUNT,
          "实测 %d 支；不合格 %s" % (len(anim_rels), bad_anim_class[:4]))

    # ---- 12. 骨架引用 + 骨架资产真实存在 -----------------------------------
    skeleton_exists = _disk_exists(SKELETON_GAME_PATH, root)
    bad_skeleton = []
    skeleton_refs = []
    for rel in anim_rels:
        s = S(rel)
        norm = _norm_refs(s)
        hit = [p for p in norm
               if "SKM_Manny" in p.rsplit("/", 1)[-1] and _disk_exists(p, root)]
        skeleton_refs.append({"asset": rel, "paths": sorted(hit)})
        if not hit:
            bad_skeleton.append("%s: 引用=%s" % (rel, sorted(norm)[:6]))
    skeleton_ok = (bool(anim_rels) and skeleton_exists and not bad_skeleton)
    judge("anims_skeleton", skeleton_ok,
          os.path.join(ude_root, "Motions", "Manny_Dance"),
          "%d 支都引用 %s 且该骨架资产真实存在"
          % (EXPECTED_ANIM_COUNT, SKELETON_GAME_PATH),
          "骨架落盘=%s；缺骨架引用=%s"
          % (skeleton_exists, bad_skeleton[:4]))
    facts["skeleton"] = {
        "game_path": SKELETON_GAME_PATH,
        "disk_exists": skeleton_exists,
        "per_anim_refs": skeleton_refs,
        "missing_refs": bad_skeleton,
    }

    # ---- 13. 动画数量（从磁盘重算，不写死历史报告行数） --------------------
    judge("anims_count", len(anim_rels) == EXPECTED_ANIM_COUNT,
          os.path.join(ude_root, "Motions", "Manny_Dance"),
          "%d 支 Anim_*.uasset" % EXPECTED_ANIM_COUNT,
          "实测 %d 支: %s" % (len(anim_rels), [r.rsplit("/", 1)[-1]
                                              for r in anim_rels]))

    # ---- 14. 主序列引用的音乐资产真实存在 ---------------------------------
    music_refs = set()
    for rel in (LEGACY_SEQ_REL, MANNY_SEQ_REL):
        for p in _norm_refs(S(rel)):
            if p.startswith(MUSIC_PREFIX) and len(p) > len(MUSIC_PREFIX):
                music_refs.add(p)
    music_missing = [p for p in sorted(music_refs)
                     if not _disk_exists(p, root)]
    music_ok = bool(music_refs) and not music_missing
    judge("music_ref_exists", music_ok, mseq_path,
          "主序列引用的 %s... .uasset 全部真实存在" % MUSIC_PREFIX,
          "引用=%s；缺失=%s" % (sorted(music_refs), music_missing))
    facts["music_refs"] = {
        "paths": sorted(music_refs), "missing": music_missing,
        "disk_root": root,
    }

    # ---- 15. 舞台地图（.umap 兼容） ----------------------------------------
    stage_refs = []
    for rel in (LEGACY_SEQ_REL, MANNY_SEQ_REL):
        if STAGE_GAME_PATH in _norm_refs(S(rel)):
            stage_refs.append(rel)
    stage_ok = _disk_exists(STAGE_GAME_PATH, root) and bool(stage_refs)
    judge("stage_map_exists", stage_ok,
          CONTRACT.game_to_disk(STAGE_GAME_PATH, root),
          "%s 真实落盘（.uasset 或 .umap）且被主序列引用" % STAGE_GAME_PATH,
          "落盘=%s；引用它的主序列=%s"
          % (_disk_exists(STAGE_GAME_PATH, root), stage_refs))
    facts["stage_map"] = {
        "game_path": STAGE_GAME_PATH,
        "disk_exists": _disk_exists(STAGE_GAME_PATH, root),
        "referenced_by": stage_refs,
        "note": "本工程 MV_Stage 为 .umap，game_to_disk 的 .uasset 需兼容 .umap",
    }

    # ---- 16. 7 个 UDE 外空壳 SEC：单列登记，不计 FAIL，facts 必录 ----------
    shell_dir, shells = _collect_sec_shells(root)
    shell_ids = {r["name"] for r in shells}
    facts["shell_sec_dir"] = shell_dir
    facts["shell_sec_assets"] = shells
    facts["shell_sec_ids"] = sorted(shell_ids)
    facts["shell_registry_complete"] = shell_ids == set(EXPECTED_SEC_IDS)
    facts["shell_sec_note"] = (
        "7 个空壳 LevelSequence 在 Content/UDE 之外，mv_timeline.py 只建资产 + "
        "range 不写轨道；按已知豁免单列登记，不因内容为空计 FAIL。")
    # 登记动作本身就完成，恒定 PASS：emptiness 不参与 FAIL 判定。
    checks["sec_shell_registered"] = "PASS"

    facts["known_limits"] = list(KNOWN_LIMITS)
    return checks, facts, problems


# ---------------------------------------------------------------------------
# 3. 分类清单与人工作业（工程禁删约定）
# ---------------------------------------------------------------------------
def classify_assets(facts=None, content_root=None):
    """返回 4 类：active / legacy / shell / not_landed。

    每类给绝对路径 + 证据摘要 + 建议；所有建议写明「人工执行，禁止脚本删除」。
    """
    if facts is None:
        facts = verify_ude_assets(content_root=content_root)[1]
    root = os.path.abspath(content_root or facts.get("content_root")
                           or CONTRACT.CONTENT_ROOT)
    assets = facts.get("assets") or {}

    def _entries(rels):
        out = []
        for rel in rels:
            a = assets.get(rel) or {}
            out.append({
                "rel": rel,
                "path": a.get("path") or os.path.join(root, "UDE", *rel.split("/")),
                "size": a.get("size"),
                "sha256": a.get("sha256"),
                "row_count": a.get("row_count"),
                "ref_count": a.get("ref_count"),
                "evidence": "class=%s rows=%d refs=%d sha256=%s"
                            % (a.get("class_names") or [],
                               a.get("row_count") or 0,
                               a.get("ref_count") or 0,
                               (a.get("sha256") or "")[:16]),
            })
        return out

    active = _entries([r for r in sorted(assets)
                       if r.startswith("Data/Manny/")
                       or r.startswith("MV_Manny/")
                       or r.startswith("Motions/Manny_Dance/")])
    legacy = _entries([r for r in sorted(assets)
                       if r.startswith("Data/DT_UDE_")
                       or r.startswith("MV_Generic/")])

    shell_records = facts.get("shell_sec_assets") or []
    shell = [{
        "path": r.get("path"),
        "name": r.get("name"),
        "size": r.get("size"),
        "sha256": r.get("sha256"),
        "evidence": "UDE 之外的空壳 LevelSequence；track_class_count=%s "
                    "empty_shell=%s refs=%d"
                    % (r.get("track_class_count"), r.get("empty_shell"),
                       r.get("ref_count") or 0),
    } for r in shell_records]

    not_landed = []
    for song in _batch_songs():
        p = CONTRACT.derive_paths(song)
        master = CONTRACT.game_to_disk(p["MASTER_SEQ"], root)
        data_dir = CONTRACT.game_dir_to_disk(p["DATA_DIR"], root)
        bars = CONTRACT.game_to_disk(
            "%s/DT_UDE_MusicBars" % p["DATA_DIR"], root)
        blocks = CONTRACT.game_to_disk(
            "%s/DT_UDE_MotionBlocks" % p["DATA_DIR"], root)
        existing = [x for x in (master, bars, blocks) if os.path.isfile(x)]
        not_landed.append({
            "song": song,
            "paths": [master, data_dir, bars, blocks],
            "master_path": master,
            "data_dir": data_dir,
            "exists_count": len(existing),
            "evidence": "批量 3 首歌派生 MV_<song>_Manny / Data/<song>_Manny："
                        "实测落盘 %d 个（0 落盘）；master_exists=%s"
                        % (len(existing), os.path.isfile(master)),
        })

    return {
        "active": {
            "count": len(active),
            "paths": [e["path"] for e in active],
            "items": active,
            "evidence": "11-14 Manny 一代：Data/Manny 2 表 + MV_Manny 主序列 + "
                        "%d 支 AnimSequence（实测逐资产类名/行名/引用/sha256 见 items）"
                        % len([e for e in active
                               if "Motions/Manny_Dance/" in e["rel"]]),
            "suggestion": "保留为当前有效产物；如需调整由人工执行，禁止脚本删除。",
        },
        "legacy": {
            "count": len(legacy),
            "paths": [e["path"] for e in legacy],
            "items": legacy,
            "evidence": "11-10 Generic 一代：Data/ 2 表（5780 B 的 1 行 legacy "
                        "MotionBlocks 合法存在，不按体积判空）+ MV_Generic 主序列，"
                        "SongId=MV_Generic 且 SEC_*=0。",
            "suggestion": "旧版产物，人工确认后由人工执行清理，禁止脚本删除。",
        },
        "shell": {
            "count": len(shell),
            "paths": [e["path"] for e in shell],
            "items": shell,
            "evidence": "Content/MV/Sequences/彩虹节拍_Manny/Sections/ 下 7 个约 "
                        "3.13 KB 空壳 LevelSequence（引用存在但内容为空），属已知豁免。",
            "suggestion": "人工补齐轨道或由人工执行清理，人工执行，禁止脚本删除。",
        },
        "not_landed": {
            "count": len(not_landed),
            "paths": [x for e in not_landed for x in e["paths"]],
            "items": not_landed,
            "evidence": "batch_mv.json 的 3 首候选歌经 CONTRACT.derive_paths 派生的 "
                        "MV_<song>_Manny / Data/<song>_Manny 路径，实测 0 落盘。",
            "suggestion": "人工决定是否生成或清理，人工执行，禁止脚本删除。",
        },
    }


# ---------------------------------------------------------------------------
# 4. 报告 / CLI
# ---------------------------------------------------------------------------
def _verdict_and_counts(checks, problems):
    verdict, counts, lv = CONTRACT.levels_verdict(
        checks, REQUIRED_ASSET_CHECKS, strict_warn=True)
    all_problems = list(problems) + list(lv)
    final = mv_report.VERDICT_PASS \
        if verdict == mv_report.VERDICT_PASS and not all_problems \
        else mv_report.VERDICT_FAIL
    return final, counts, all_problems, verdict


def _run_verify(content_root=None):
    checks, facts, problems = verify_ude_assets(content_root=content_root)
    final, counts, all_problems, _raw = _verdict_and_counts(checks, problems)
    for p in all_problems:
        print("  - %s" % p)
    print("SCANNED=%d/%d" % (facts["scanned_uasset_count"],
                             EXPECTED_UASSET_COUNT))
    print("COUNTS=%s" % json.dumps(counts, ensure_ascii=False, sort_keys=True))
    print("VERDICT=%s" % final)
    return 0 if final == mv_report.VERDICT_PASS else 1


def _run_json(content_root=None):
    checks, facts, problems = verify_ude_assets(content_root=content_root)
    print(json.dumps({"checks": checks, "facts": facts, "problems": problems},
                     ensure_ascii=False, indent=2, default=str))
    return 0


def _run_report(content_root=None):
    checks, facts, problems = verify_ude_assets(content_root=content_root)
    final, counts, all_problems, _raw = _verdict_and_counts(checks, problems)
    classification = classify_assets(facts=facts, content_root=content_root)
    payload = {
        "checks": checks,
        "facts": facts,
        "classification": classification,
        "known_limits": list(KNOWN_LIMITS),
        "problems": all_problems,
        "generator": GENERATOR,
        "content_root": facts["content_root"],
        "scanned_count": facts["scanned_uasset_count"],
    }

    lines = [
        "UDE 资产内容级验收 %s" % GENERATOR,
        "content_root=%s" % facts["content_root"],
        "scanned=%d/%d" % (facts["scanned_uasset_count"],
                           EXPECTED_UASSET_COUNT),
        "verdict=%s" % final,
        "counts=%s" % json.dumps(counts, ensure_ascii=False, sort_keys=True),
        "",
        "[checks]",
    ]
    lines += ["%s=%s" % (k, checks[k]) for k in REQUIRED_ASSET_CHECKS]
    lines += ["", "[problems]"]
    lines += ["  - %s" % p for p in all_problems] or ["  (none)"]
    lines += ["", "[classification]"]
    for key in ("active", "legacy", "shell", "not_landed"):
        c = classification[key]
        lines.append("%s count=%d -> %s" % (key, c["count"], c["suggestion"]))
    lines += ["", "[known_limits]"]
    lines += ["  - %s" % x for x in KNOWN_LIMITS]

    txt_path = mv_log.write_report(REPORT_STEM + ".txt", "\n".join(lines) + "\n")
    json_path = CONTRACT.envelope_path_from_txt(txt_path)

    sources = set()
    for a in facts["assets"].values():
        if a.get("path") and os.path.isfile(a["path"]):
            sources.add(os.path.abspath(a["path"]))
    for s in facts.get("shell_sec_assets") or []:
        if s.get("path") and os.path.isfile(s["path"]):
            sources.add(os.path.abspath(s["path"]))
    sources = sorted(sources)

    mv_report.write_report(
        json_path, payload, generator=GENERATOR, verdict=final,
        counts=counts, run_complete=True,
        full_coverage=(facts["scanned_uasset_count"]
                       == EXPECTED_UASSET_COUNT),
        sources=sources)
    self_problems = mv_report.verify_report(
        json_path, require_checks=True, require_sources=True)

    for p in all_problems:
        print("  - %s" % p)
    for p in self_problems:
        print("  - [自验] %s" % p)
    print("REPORT_TXT=%s" % txt_path)
    print("REPORT_JSON=%s" % json_path)
    print("SOURCES=%d" % len(sources))
    ok = (final == mv_report.VERDICT_PASS and not self_problems)
    print("VERDICT=%s" % (mv_report.VERDICT_PASS if ok
                          else mv_report.VERDICT_FAIL))
    return 0 if ok else 1


# ---------------------------------------------------------------------------
# 5. 自证：完整假资产树 + 15 个负例 + 1 个正例
# ---------------------------------------------------------------------------
def _part(ascii=(), utf16=(), size=2048, magic=MAGIC):
    """假资产描述：ASCII 串 + UTF-16LE 串 + 合法 magic + 头整数 + 填充。

    参数名与返回的 dict 键一致（_fake_spec / _negative_cases 都用
    ascii= / utf16= 关键字，早一版写成 ascii_parts= 会直接 TypeError）。
    """
    return {
        "ascii": list(ascii),
        "utf16": list(utf16),
        "size": size,
        "magic": magic,
    }


def _render(part):
    """把假资产描述渲染成二进制；所有片段保持偶数长度，UTF-16LE 解码不串位。"""
    if "raw" in part:
        return part["raw"]
    data = bytearray(part.get("magic", MAGIC))
    # 现场实测：(-1641380927, -9, 864, 522, 1018, 0) -> ver_ue4=522 / ver_ue5=1018
    data += struct.pack("<6i", -1641380927, -9, 864, 522, 1018, 0)
    for s in part["ascii"]:
        b = s.encode("ascii")
        data += b
        if len(b) % 2:
            data += b"\x00"
        data += b"\x00\x00"
    for s in part["utf16"]:
        data += s.encode("utf-16-le") + b"\x00\x00"
    size = max(int(part.get("size", 2048)), len(data))
    if size % 2:
        size += 1
    if len(data) < size:
        data += b"\x00" * (size - len(data))
    return bytes(data)


def _fake_spec():
    """造一棵完整合法的假资产树（Content/UDE 18 个 + 外部依赖 + 7 空壳）。"""
    spec = {}

    def put(rel, part):
        spec[rel] = part

    bars = ["Bar_%03d" % i for i in range(100)]
    blocks = ["Block_%03d" % i for i in range(58)]
    anim_refs = ["%s/%s" % (MOTION_GAME_DIR, n) for n in ANIM_NAMES]
    sec_refs = ["%s/%s" % (SEC_SHELL_GAME_DIR, s) for s in SEC_ORDER]

    # 11-10 Generic：2 表 + 主序列
    put("UDE/Data/DT_UDE_MotionBlocks.uasset", _part(
        ascii=["/Script/Engine.DataTable",
               "/Script/UnrealDanceEditor.MotionBlockRow",
               "Dance_000", "MV_Generic", "SongId", "BarIndex",
               "AssetPath", "DisplayName"],
        size=2048))
    put("UDE/Data/DT_UDE_MusicBars.uasset", _part(
        ascii=["/Script/Engine.DataTable",
               "/Script/UnrealDanceEditor.MusicBarRow", "MV_Generic"] + bars,
        size=2048))
    put("UDE/MV_Generic/MV_UDE_Generic.uasset", _part(
        ascii=["/Script/LevelSequence",
               "/Script/LevelSequence.LevelSequence"] +
              list(BASE_TRACK_CLASSES) +
              [STAGE_GAME_PATH, "MV_Generic",
               "/Game/UDE/MV_Generic/MV_UDE_Generic"],
        utf16=[MUSIC_GAME_PATH],
        size=2048))

    # 11-14 Manny：2 表 + 主序列 + 12 支 AnimSequence
    put("UDE/Data/Manny/DT_UDE_MotionBlocks.uasset", _part(
        ascii=["/Script/Engine.DataTable",
               "/Script/UnrealDanceEditor.MotionBlockRow"] + blocks + anim_refs,
        utf16=[MANNY_SONG_ID], size=4096))
    put("UDE/Data/Manny/DT_UDE_MusicBars.uasset", _part(
        ascii=["/Script/Engine.DataTable",
               "/Script/UnrealDanceEditor.MusicBarRow"] + bars,
        utf16=[MANNY_SONG_ID], size=4096))
    put("UDE/MV_Manny/MV_UDE_Manny.uasset", _part(
        ascii=["/Script/LevelSequence",
               "/Script/LevelSequence.LevelSequence"] +
              list(KNOWN_TRACK_CLASSES) +
              [STAGE_GAME_PATH, "/Game/UDE/MV_Manny/MV_UDE_Manny"] + anim_refs,
        utf16=[MUSIC_GAME_PATH, MANNY_SONG_ID] + sec_refs,
        size=4096))
    for n in ANIM_NAMES:
        put("UDE/Motions/Manny_Dance/%s.uasset" % n, _part(
            ascii=["/Script/Engine.AnimSequence", "FbxAnimSequenceImportData",
                   SKELETON_GAME_PATH],
            size=2048))

    # 外部真实依赖
    put("MV/Music/彩虹节拍音频.uasset", _part(ascii=["SoundWave"], size=2048))
    put("MV/Maps/MV_Stage.umap", _part(ascii=["World"], size=2048))
    put("Characters/Mannequins/Meshes/SKM_Manny.uasset",
        _part(ascii=["SkeletalMesh"], size=2048))
    for sid in SEC_ORDER:
        put("MV/Sequences/彩虹节拍_Manny/Sections/%s.uasset" % sid, _part(
            ascii=["/Script/LevelSequence",
                   "/Script/LevelSequence.LevelSequence"],
            size=3200))
    return spec


def _materialize(content_root, spec):
    for rel, part in spec.items():
        ap = os.path.join(content_root, *rel.split("/"))
        folder = os.path.dirname(ap)
        if folder:
            os.makedirs(folder, exist_ok=True)
        with open(ap, "wb") as f:
            f.write(_render(part))


def _negative_cases():
    """15 个负例：每个注入一处破坏，断言 verify_ude_assets 必须返回 problems。"""
    cases = []

    def add(label, mutate):
        cases.append((label, mutate))

    add("0 字节空 .uasset", lambda s: s[
        "UDE/MV_Generic/MV_UDE_Generic.uasset"].update(raw=b""))
    add("错 magic", lambda s: s[
        "UDE/Data/Manny/DT_UDE_MusicBars.uasset"].update(
            magic=b"\x00\x00\x00\x00"))
    add("缺 Content/UDE", lambda s: [s.pop(k) for k in list(s)
                                     if k.startswith("UDE/")])
    add("少一个资产", lambda s: s.pop(
        "UDE/Motions/Manny_Dance/Anim_Slow_Rhythm_Dance_03.uasset"))

    def drop_dt_class(s):
        a = s["UDE/Data/DT_UDE_MotionBlocks.uasset"]["ascii"]
        for token in ("/Script/Engine.DataTable",
                      "/Script/UnrealDanceEditor.MotionBlockRow"):
            if token in a:
                a.remove(token)
    add("DataTable 类名被删", drop_dt_class)

    def drop_dance(s):
        a = s["UDE/Data/DT_UDE_MotionBlocks.uasset"]["ascii"]
        if "Dance_000" in a:
            a.remove("Dance_000")
    add("Dance_000 被删", drop_dance)

    def bars_mismatch(s):
        a = s["UDE/Data/Manny/DT_UDE_MusicBars.uasset"]["ascii"]
        if "Bar_099" in a:
            a.remove("Bar_099")
    add("两份 MusicBars 行集合不一致", bars_mismatch)

    def block_gap(s):
        a = s["UDE/Data/Manny/DT_UDE_MotionBlocks.uasset"]["ascii"]
        if "Block_010" in a:
            a.remove("Block_010")
    add("Block 集合断档", block_gap)

    def fewer_anim_refs(s):
        a = s["UDE/Data/Manny/DT_UDE_MotionBlocks.uasset"]["ascii"]
        target = "%s/%s" % (MOTION_GAME_DIR, ANIM_NAMES[0])
        if target in a:
            a.remove(target)
    add("Manny MotionBlocks 少一个 Anim 引用", fewer_anim_refs)

    def dangling_anim_ref(s):
        a = s["UDE/Data/Manny/DT_UDE_MotionBlocks.uasset"]["ascii"]
        target = "%s/%s" % (MOTION_GAME_DIR, ANIM_NAMES[0])
        if target in a:
            a[a.index(target)] = "%s/Anim_Not_Landed_99" % MOTION_GAME_DIR
    add("Anim 引用指向不存在的 .uasset", dangling_anim_ref)

    def anim_becomes_levelsequence(s):
        a = s["UDE/Motions/Manny_Dance/%s.uasset" % ANIM_NAMES[0]]["ascii"]
        if "/Script/Engine.AnimSequence" in a:
            a[a.index("/Script/Engine.AnimSequence")] = \
                "/Script/LevelSequence.LevelSequence"
    add("动画类名改成 LevelSequence", anim_becomes_levelsequence)

    def anim_no_skeleton(s):
        a = s["UDE/Motions/Manny_Dance/%s.uasset" % ANIM_NAMES[0]]["ascii"]
        if SKELETON_GAME_PATH in a:
            a.remove(SKELETON_GAME_PATH)
    add("动画缺骨架引用", anim_no_skeleton)

    def fewer_sec(s):
        a = s["UDE/MV_Manny/MV_UDE_Manny.uasset"]["utf16"]
        target = "%s/%s" % (SEC_SHELL_GAME_DIR, SEC_ORDER[0])
        if target in a:
            a.remove(target)
    add("主序列少 SEC_*", fewer_sec)

    def fewer_tracks(s):
        a = s["UDE/MV_Manny/MV_UDE_Manny.uasset"]["ascii"]
        if "MovieSceneSubTrack" in a:
            a.remove("MovieSceneSubTrack")
    add("主序列少轨道类", fewer_tracks)

    add("音乐资产缺失", lambda s: s.pop("MV/Music/彩虹节拍音频.uasset"))
    return cases


def selftest():
    """tempfile.TemporaryDirectory 造完整假资产树：1 正例 + 15 负例。"""
    passed, total = 0, 0
    print("[SELFTEST] UDE 资产内容级验收：完整正例 + 常驻负例（纯临时目录）")

    with tempfile.TemporaryDirectory(prefix="ude_asset_selftest_") as td:
        total += 1
        root = os.path.join(td, "positive", "Content")
        _materialize(root, _fake_spec())
        checks, facts, probs = verify_ude_assets(content_root=root)
        all_pass = all(v == "PASS" for v in checks.values())
        if all_pass and not probs and facts["scanned_uasset_count"] == 18:
            passed += 1
            print("  POS 01 完整基线 -> PASS")
        else:
            print("  POS 01 完整基线 -> FAILED")
            for p in probs[:6]:
                print("       - %s" % p)
            print("       checks=%s" % checks)

        for idx, (label, mutate) in enumerate(_negative_cases(), 1):
            total += 1
            root = os.path.join(td, "case_%02d" % idx, "Content")
            spec = _fake_spec()
            mutate(spec)
            _materialize(root, spec)
            _c, _f, probs = verify_ude_assets(content_root=root)
            if probs:
                passed += 1
                print("  NEG %02d %-36s -> REJECTED (%d problems)"
                      % (idx, label, len(probs)))
            else:
                print("  NEG %02d %-36s -> NOT REJECTED" % (idx, label))

    print("KNOWN_LIMIT=%s" % KNOWN_LIMITS[0])
    print("SELFTEST=%d/%d" % (passed, total))
    ok = passed == total
    print("VERDICT=%s" % (mv_report.VERDICT_PASS if ok
                          else mv_report.VERDICT_FAIL))
    return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="UDE 资产内容级验收器（纯 stdlib，宿主 Python 直接跑）")
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--verify", action="store_true",
                       help="现场重算 19 项必检并给出 VERDICT（默认动作）")
    group.add_argument("--report", action="store_true",
                       help="写 UDEAssetAudit_result.{txt,json} envelope 并自验")
    group.add_argument("--selftest", action="store_true",
                       help="完整假资产树 + 15 负例 + 1 正例")
    group.add_argument("--json", action="store_true",
                       help="把 checks/facts/problems 打成 JSON 到 stdout")
    ap.add_argument("--content-root",
                    help="覆盖 Content 根（默认 CONTRACT.CONTENT_ROOT）")
    a = ap.parse_args(argv)

    if a.selftest:
        return selftest()
    if a.report:
        return _run_report(content_root=a.content_root)
    if a.json:
        return _run_json(content_root=a.content_root)
    return _run_verify(content_root=a.content_root)


if __name__ == "__main__":
    sys.exit(main())
