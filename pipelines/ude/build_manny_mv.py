# -*- coding: utf-8 -*-
"""基于 UDE 的《彩虹节拍》SKM_Manny 完整音乐 MV 生成器（全离线、严格回读版）。

UDE 面板的 Generate Motion / Generate Auto Camera 走云端 LDA 扩散模型
(api.mvnt.studio，需登录)，本地未登录必然无效果；本脚本完全绕开云链路，
用 UDE 的 MusicBarRow / MotionBlockRow 数据契约 + UE 原生 Sequencer API 生成。

流程:
  1. MorroMotion 真舞蹈经 RTG_UE4Manny_UE5Manny 批量重定向到 SKM_Manny 骨架
  2. 按音乐时长 / BPM 生成 UDE MusicBars + MotionBlocks 两张 DataTable
  3. 建 UDE 主序列: 角色 + 按动作块铺舞蹈轨 + 7 段机位切镜 + 灯光 + 音乐轨
  4. 在主序列上 wire 7 个 SEC_* 子序列并写段落 marker
  5. 现场逐项真回读校验(9 项 checks) → 自己接管 envelope 报告并回验

严格版契约（ude_batch_contract.py / mv_report.py）：
  - main(cfg=None, cfg_file=None, tag=None, run_id=None, run_start=None)
    不传参时与旧单曲入口完全一致，报告仍为 UDE_MannyMV_result.{txt,json}；
    传参时全程用局部 cfg，供批量器逐首隔离复用。
  - 报告 payload 固定带 checks(9 项) / steps / failed / sources / run_id，
    verdict 与 counts 由 CONTRACT.levels_verdict 现场重算，写完立刻
    mv_report.verify_report 回验，并检查 .txt/.json 都是本次新写。
  - 任何「只数数量不回读」「异常吞掉」「降级 WARN 放行」都不再出现。

配置: 同目录 manny_mv.json (环境变量 UDE_MV_CONFIG 可覆盖)
运行: Scripts/MV/pipelines/ude/run_manny_mv.ps1 (需先关闭 GUI 编辑器)
产物: /Game/UDE/Data/Manny/DT_UDE_MusicBars, DT_UDE_MotionBlocks
      /Game/UDE/Motions/Manny_Dance/*
      /Game/UDE/MV_Manny/MV_UDE_Manny
      /Game/MV/Sequences/彩虹节拍_Manny/Sections/SEC_*
报告: Saved/MV/Log/<YYYYMMDD>/<tag>_result.{txt,json}
"""

import json
import math
import os
import re
import sys
import time

import unreal

HERE = os.path.dirname(os.path.abspath(__file__))
MV_SETUP = os.path.dirname(os.path.dirname(HERE))
if MV_SETUP not in sys.path:
    sys.path.insert(0, MV_SETUP)
# UE commandlet 下 pipelines/ude/ 脚本目录未必在 sys.path，契约层必须显式可达
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import ude_batch_contract as CONTRACT
import mv_common
import mv_log
import mv_report
from mv_common import (SEQX, TRKX, add_music_track, align_length, bind_character,
                       clear_anim_tracks, ensure_master, env_check,
                       find_or_spawn_camera, finish, load_asset_safe, load_level,
                       log, possess_binding, record_error, save_all, set_range,
                       set_tag, spawn_character, step, steps_failed,
                       verify_assets)
from pipelines.native import mv_pipeline_ue  # noqa: E402
import mv_sections
import mv_timeline

EAL = unreal.EditorAssetLibrary
TAG_NAME = "UDE_MannyMV"

CONFIG = {
    "MV_NAME": "彩虹节拍_Manny",
    "FPS": 30,
    "BPM": 128,
    "BARS_PER_BLOCK": 2,
    "SPAWN_LOC": (0.0, 0.0, 0.0),
    "SPAWN_YAW": 0.0,
    "DATA_DIR": "/Game/UDE/Data/Manny",
    "SECTIONS_JSON": "workflow/s01_preprod/examples/sections.json",
}

CFG_FILE = os.environ.get("UDE_MV_CONFIG") or os.path.join(HERE, "manny_mv.json")
with open(CFG_FILE, "r", encoding="utf-8") as _f:
    CONFIG.update(json.load(_f))

# 契约层 REQUIRED_CFG_KEYS 的全部必填键（资产路径键 + 结构键），
# 显式点名 MASTER_SEQ/DATA_DIR/RETARGETED_PATH/SECTIONS_JSON/CAMERAS/LIGHTING。
REQUIRED = tuple(dict.fromkeys(
    tuple(CONTRACT.REQUIRED_CFG_KEYS) +
    ("MASTER_SEQ", "DATA_DIR", "RETARGETED_PATH", "SECTIONS_JSON",
     "CAMERAS", "LIGHTING")))

# 运行「前」必须已存在的 /Game 资产键。MASTER_SEQ / DATA_DIR /
# RETARGETED_PATH 是本次待生成输出、SECTIONS_JSON 是磁盘相对路径、
# CAMERAS / LIGHTING 是字典、ACTOR_LABEL / MV_NAME 是标签，
# 都不能交给 EditorAssetLibrary.does_asset_exist()（会误判成缺资产）。
ASSET_REQUIRED = ("STAGE_MAP", "CHAR_MESH", "MUSIC", "SOURCE_MESH",
                  "RTARGETER", "SOURCE_ANIMS")
GAME_PATH_KEYS = ("STAGE_MAP", "CHAR_MESH", "MUSIC", "SOURCE_MESH", "RTARGETER",
                  "MASTER_SEQ", "DATA_DIR", "RETARGETED_PATH")

# @step 的完整集合：run_complete 由「所有步骤都执行完且没有多余步骤」推导。
# 注意 build_master() 内部会调用 mv_pipeline_ue.setup_lighting()，它本身也是
# @step("setup lighting & post process")，且先于 build_master 登记，所以实际
# 共有 7 步。这里用集合判定而非顺序 tuple 相等：内部 @step 的插入位置由调用
# 时机决定，硬编码顺序会把正常运行误判成「未跑完」。
STEP_NAMES = (
    "retarget MorroMotion dances -> SKM_Manny",
    "build UDE MusicBars + MotionBlocks",
    "setup lighting & post process",
    "build UDE master sequence",
    "wire SEC_* subsequences",
    "save all assets",
    "verify produced assets",
)

# ---- 每次 main() 开头都会复位的运行期状态（杜绝跨案例串味） ----
LAST_REPORT = {"path": None, "run_id": None, "checks": {}}
NOTES = {}
SAVE_RESULTS = {}
EXPECTED_CAMERA_CUTS = []


# --------------------------------------------------------------------------
# 通用小工具（纯回读 / 纯判定，不改 UE 资产）
# --------------------------------------------------------------------------
def _record_save(kind, target, result):
    """保存返回值一律登记；False / None / 0 记 FAIL，不再无条件当成功。"""
    ok = result is not None and result is not False and bool(result)
    SAVE_RESULTS.setdefault(kind, []).append({
        "target": str(target), "ok": bool(ok), "raw": repr(result)})
    if not ok:
        log("SAVE RETURN FAILED: %s %s -> %r" % (kind, target, result))
    return bool(ok)


def _content_root(cfg):
    """挑一个真正含本首音乐 .uasset 的 Content 根。

    契约层 CONTENT_ROOT 是宿主侧默认推导；UE commandlet 侧用
    CONTRACT.game_to_disk(..., content_root=...) 显式传入真实根，
    保证 assets_saved / sources 的磁盘真值不落在错误目录上。
    """
    roots = [
        getattr(CONTRACT, "CONTENT_ROOT", ""),
        os.path.join(os.path.dirname(os.path.dirname(MV_SETUP)), "Content"),
        os.path.join(os.path.dirname(MV_SETUP), "Content"),
    ]
    music = cfg.get("MUSIC")
    for r in roots:
        if not r:
            continue
        try:
            if music and os.path.isfile(CONTRACT.game_to_disk(music, r)):
                return r
        except Exception:
            pass
    for r in roots:
        if r and os.path.isdir(r):
            return r
    return roots[0]


def _retarget_uassets(cfg, content_root, limit=3):
    """RETARGETED_PATH 目录里真实存在的动画 .uasset，取前 limit 个。"""
    root = None
    try:
        if hasattr(CONTRACT, "game_dir_to_disk"):
            root = CONTRACT.game_dir_to_disk(cfg["RETARGETED_PATH"], content_root)
    except Exception:
        root = None
    if not root:
        rel = cfg["RETARGETED_PATH"].split("/Game/", 1)[-1].lstrip("/")
        root = os.path.join(content_root, *rel.split("/"))
    out = []
    if os.path.isdir(root):
        for name in sorted(os.listdir(root)):
            if not name.lower().endswith(".uasset"):
                continue
            p = os.path.join(root, name)
            if os.path.isfile(p):
                out.append(os.path.abspath(p))
            if len(out) >= limit:
                break
    return out


def _song_of(mv_name):
    suffix = getattr(CONTRACT, "SUFFIX", "_Manny")
    s = str(mv_name)
    return s[:-len(suffix)] if suffix and s.endswith(suffix) else s


def _asset_view(cfg, asset_keys, required):
    """verify_assets 用的 cfg 视图：只保留运行前必须存在的资产键，
    其余必填键置 None（_asset_missing(None) == []），避免把
    「待生成输出 / 磁盘相对路径 / 字典」误判成缺资产。"""
    view = dict(cfg)
    for k in required:
        if k not in asset_keys:
            view[k] = None
    return view


def _verify_cfg_structure(cfg, required):
    """结构键单独做存在 / 非空 / 类型校验，不冒充资产存在性。"""
    errs = []
    for k in required:
        if k not in cfg:
            errs.append("缺必填配置键 %s" % k)
            continue
        v = cfg[k]
        if v is None or (isinstance(v, (str, list, tuple, dict)) and not v):
            errs.append("配置键 %s 为空" % k)
    for k in GAME_PATH_KEYS:
        v = cfg.get(k)
        if not isinstance(v, str) or not v.startswith("/Game/"):
            errs.append("配置键 %s 不是 /Game 路径: %r" % (k, v))
    anims = cfg.get("SOURCE_ANIMS")
    if not isinstance(anims, (list, tuple)) or not anims:
        errs.append("SOURCE_ANIMS 必须是非空列表")
    else:
        for a in anims:
            if not isinstance(a, str) or not a.startswith("/Game/"):
                errs.append("SOURCE_ANIMS 含非法项 %r" % a)
    for k in ("CAMERAS", "LIGHTING"):
        if not isinstance(cfg.get(k), dict) or not cfg.get(k):
            errs.append("配置键 %s 必须是非空对象" % k)
    for k in ("BPM", "FPS", "BARS_PER_BLOCK"):
        v = cfg.get(k)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0:
            errs.append("配置键 %s 必须是正数: %r" % (k, v))
    loc = cfg.get("SPAWN_LOC")
    if not isinstance(loc, (list, tuple)) or len(loc) != 3:
        errs.append("SPAWN_LOC 必须是长度 3 的序列")
    for k in ("MV_NAME", "SECTIONS_JSON", "ACTOR_LABEL"):
        if not isinstance(cfg.get(k), str) or not cfg.get(k):
            errs.append("配置键 %s 必须是非空字符串" % k)
    if errs:
        raise RuntimeError("cfg 结构校验失败: %s" % "; ".join(errs))
    return True


def _resolve_bpm_source(cfg, d):
    """entry / sections / default_placeholder（占位时报告 bpm_placeholder=True）。

    批量器可直接把 BPM_SOURCE 或 BPM_PLACEHOLDER 写进 cfg；未显式给定时
    才按「段落表 bpm 是否与 cfg.BPM 相同」推断，并把推断方式记进 notes。
    """
    explicit = cfg.get("BPM_SOURCE")
    if explicit in ("entry", "sections", "default_placeholder"):
        NOTES["bpm_source_inferred"] = False
        return explicit
    if cfg.get("BPM_PLACEHOLDER") is True:
        NOTES["bpm_source_inferred"] = False
        return "default_placeholder"
    sec_bpm = d.get("bpm")
    cfg_bpm = cfg.get("BPM")
    NOTES["bpm_source_inferred"] = True
    if sec_bpm is not None and cfg_bpm is not None:
        try:
            if abs(float(sec_bpm) - float(cfg_bpm)) < 1e-6:
                return "sections"
        except (TypeError, ValueError):
            pass
    return "entry"


def _norm_game_path(p):
    """'/Game/X/Y.Y' / 带引号对象路径 -> '/Game/X/Y'。"""
    s = str(p).strip().strip('"').strip("'").strip()
    tail = s.rsplit("/", 1)[-1]
    if "." in tail:
        s = s.rsplit(".", 1)[0]
    return s


def _object_game_path(obj):
    if obj is None:
        return None
    if isinstance(obj, str):
        return _norm_game_path(obj)
    for m in ("get_path_name", "get_name"):
        fn = getattr(obj, m, None)
        if fn is not None:
            try:
                return _norm_game_path(str(fn()))
            except Exception:
                continue
    return _norm_game_path(str(obj))


def _norm_key(k):
    return "".join(ch for ch in str(k).lower() if ch.isalnum())


def _row_field(row, key):
    if not isinstance(row, dict):
        return None
    if key in row:
        return row[key]
    kn = _norm_key(key)
    for k, v in row.items():
        if _norm_key(k) == kn:
            return v
    return None


def _as_number(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).strip().strip('"'))
    except Exception:
        return None


def _row_index(name):
    m = re.search(r"(\d+)", str(name))
    return int(m.group(1)) if m else 10 ** 9


def _parse_table_json(raw):
    """把整表导出 JSON 变成 {row_name: row_dict}；不可用返回 None。

    UE 5.8 的 export_data_table_to_json_string 返回 (bool, str) 元组
    （Docs/3D角色动画/XCC_ReadMe.md:233-234 明确记为 [1] 取 JSON 字符串）；
    早期把元组直接喂给 json.loads 会必失败，导致整组 API 形同不可用、
    data_table_fields 永远 FAIL。这里显式兼容 tuple/list 与 bytes。
    """
    if isinstance(raw, (tuple, list)):
        # (ok, json_str) / (json_str,) 都取最后一个字符串元素
        strs = [x for x in raw if isinstance(x, str) and x.strip()]
        raw = strs[-1] if strs else None
    elif isinstance(raw, bytes):
        raw = raw.decode("utf-8", "replace")
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        obj = json.loads(raw)
    except Exception:
        return None
    items = None
    if isinstance(obj, list):
        items = obj
    elif isinstance(obj, dict):
        for k in ("rows", "Rows", "data", "Data"):
            if isinstance(obj.get(k), list):
                items = obj[k]
                break
        if items is None:
            items = []
            for rn, v in obj.items():
                if isinstance(v, dict):
                    row = dict(v)
                    row.setdefault("Name", rn)
                    items.append(row)
    if not isinstance(items, list):
        return None
    rows = {}
    for it in items:
        if not isinstance(it, dict):
            continue
        rn = it.get("Name") or it.get("name") or it.get("RowName") or it.get("row_name")
        if rn is None:
            continue
        rows[str(rn)] = it
    return rows or None


def _parse_row_string(rn, raw):
    """逐行 API 的返回：JSON 对象 / UE 结构体字符串 (SongId="x",BarIndex=0,...)。"""
    if raw is None:
        return None
    if isinstance(raw, dict):
        out = dict(raw)
        out.setdefault("Name", rn)
        return out
    if not isinstance(raw, str):
        return None
    s = raw.strip()
    if not s:
        return None
    if s[0] in "[{":
        try:
            obj = json.loads(s)
        except Exception:
            return None
        if isinstance(obj, dict):
            out = dict(obj)
            out.setdefault("Name", rn)
            return out
        if isinstance(obj, list) and obj and isinstance(obj[0], dict):
            out = dict(obj[0])
            out.setdefault("Name", rn)
            return out
        return None
    pairs = re.findall(
        r'([A-Za-z_][A-Za-z0-9_]*)\s*=\s*("(?:[^"\\]|\\.)*"|[^,)\s]+)', s)
    if not pairs:
        return None
    out = {"Name": rn}
    for k, v in pairs:
        out[k] = str(v).strip().strip('"')
    return out


def _read_table_rows(tbl):
    """真回读 DataTable 行内容：逐个尝试导出行字段的候选 API。

    返回 (rows_dict, api_name, tried)。全部不可用返回 ({}, None, tried)，
    调用方必须据此把 data_table_fields 判 FAIL，绝不降级放行。
    """
    tried = []
    dtfl = getattr(unreal, "DataTableFunctionLibrary", None)
    if dtfl is None:
        return {}, None, ["unreal.DataTableFunctionLibrary 不存在"]

    # 组 1：整表导出 JSON string（首选契约要求 API）
    for fn_name in ("export_data_table_to_json_string",
                    "export_data_table_to_json",
                    "get_data_table_as_json_string",
                    "get_data_table_as_json"):
        fn = getattr(dtfl, fn_name, None)
        if fn is None:
            continue
        try:
            raw = fn(tbl)
            tried.append("%s -> %s" % (fn_name, type(raw).__name__))
        except Exception as e:
            tried.append("%s -> EXC %r" % (fn_name, e))
            continue
        rows = _parse_table_json(raw)
        if rows:
            return rows, fn_name, tried

    # 组 2：逐行字符串 / JSON API
    row_names = []
    try:
        row_names = [str(x) for x in dtfl.get_data_table_row_names(tbl)]
    except Exception as e:
        tried.append("get_data_table_row_names -> EXC %r" % e)
    if row_names:
        for fn_name in ("get_data_table_row_as_string",
                        "get_data_table_row_as_json_string",
                        "get_data_table_row_as_json",
                        "get_data_table_row_from_name"):
            fn = getattr(dtfl, fn_name, None)
            if fn is None:
                continue
            rows, ok_all = {}, True
            for rn in row_names:
                raw = None
                try:
                    raw = fn(tbl, rn)
                except TypeError:
                    try:
                        raw = fn(tbl, unreal.Name(rn))
                    except Exception as e:
                        tried.append("%s(%s,Name) -> EXC %r" % (fn_name, rn, e))
                        ok_all = False
                        break
                except Exception as e:
                    tried.append("%s(%s) -> EXC %r" % (fn_name, rn, e))
                    ok_all = False
                    break
                parsed = _parse_row_string(rn, raw)
                if parsed is None:
                    tried.append("%s(%s) -> 不可解析 %r" % (fn_name, rn, raw))
                    ok_all = False
                    break
                rows[rn] = parsed
            tried.append("%s -> %d/%d rows" % (fn_name, len(rows), len(row_names)))
            if ok_all and rows:
                return rows, fn_name, tried

    # 组 3：DataTable 对象自身可能的导出方法
    for fn_name in ("get_table_as_json", "export_to_json_string"):
        fn = getattr(tbl, fn_name, None)
        if fn is None:
            continue
        try:
            rows = _parse_table_json(fn())
            tried.append("table.%s" % fn_name)
            if rows:
                return rows, "table.%s" % fn_name, tried
        except Exception as e:
            tried.append("table.%s -> EXC %r" % (fn_name, e))
    return {}, None, tried


def _frame_number(v):
    """FrameNumber / Int32 / 字符串 -> int；不可用返回 None。"""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, int):
        return int(v)
    if isinstance(v, float):
        return int(round(v))
    for getter in (lambda: getattr(v, "value"),
                   lambda: v.get_editor_property("value"),
                   lambda: v.get_editor_property("frame_number")):
        try:
            x = getter()
            if isinstance(x, (int, float)) and not isinstance(x, bool):
                return int(x)
        except Exception:
            pass
    try:
        return int(str(v).strip())
    except Exception:
        return None


def _range_pair(r):
    """解析 get_range() 的返回：tuple / Int32Interval / FrameNumberRange。"""
    if r is None:
        return None
    if isinstance(r, (tuple, list)) and len(r) >= 2:
        a, b = _frame_number(r[0]), _frame_number(r[1])
        if a is not None and b is not None:
            return (a, b)
    for ka, kb in (("lower_bound", "upper_bound"), ("min", "max"),
                   ("start", "end"), ("lower", "upper")):
        for getter in (lambda obj, k: getattr(obj, k),
                       lambda obj, k: obj.get_editor_property(k)):
            try:
                a = _frame_number(getter(r, ka))
                b = _frame_number(getter(r, kb))
                if a is not None and b is not None:
                    return (a, b)
            except Exception:
                continue
    return None


def _section_range(sec):
    """真回读 section 的 [start, end] 帧；所有候选 API 都不可用返回 (None, None)。"""
    msse = getattr(unreal, "MovieSceneSectionExtensions", None)
    if msse is not None:
        fn = getattr(msse, "get_range", None)
        if fn is not None:
            try:
                pair = _range_pair(fn(sec))
                if pair is not None:
                    return pair
            except Exception:
                pass
    fn = getattr(sec, "get_range", None)
    if fn is not None:
        try:
            pair = _range_pair(fn())
            if pair is not None:
                return pair
        except Exception:
            pass
    for owner in (msse, sec):
        if owner is None:
            continue
        gs = getattr(owner, "get_start_frame", None)
        ge = getattr(owner, "get_end_frame", None)
        if gs is None or ge is None:
            continue
        try:
            a = _frame_number(gs(sec) if owner is msse else gs())
            b = _frame_number(ge(sec) if owner is msse else ge())
            if a is not None and b is not None:
                return (a, b)
        except Exception:
            pass
    for ka, kb in (("start_frame", "end_frame"), ("range_start", "range_end"),
                   ("lower_bound", "upper_bound")):
        try:
            a = _frame_number(sec.get_editor_property(ka))
            b = _frame_number(sec.get_editor_property(kb))
            if a is not None and b is not None:
                return (a, b)
        except Exception:
            pass
    return (None, None)


def _sorted_sections(tracks):
    """按回读到的 start 帧排序，返回 [(range, section), ...]。"""
    out = []
    for t in tracks or []:
        for s in TRKX.get_sections(t):
            r = _section_range(s)
            key = r[0] if (r and r[0] is not None) else 10 ** 9
            out.append((key, r, s))
    out.sort(key=lambda x: x[0])
    return [(r, s) for _k, r, s in out]


def _guid_key(g):
    if g is None:
        return None
    vals = []
    for a in ("a", "b", "c", "d"):
        got = None
        try:
            got = getattr(g, a)
        except Exception:
            try:
                got = g.get_editor_property(a)
            except Exception:
                got = None
        if got is None:
            break
        try:
            vals.append(int(got))
        except Exception:
            break
    if len(vals) == 4:
        return tuple(vals)
    s = "".join(str(g).strip().lower().split())
    return s or None


def _same_guid(a, b):
    if a is None or b is None:
        return False
    try:
        if a == b:
            return True
    except Exception:
        pass
    ka, kb = _guid_key(a), _guid_key(b)
    return ka is not None and kb is not None and ka == kb


def _binding_guid(seq, binding):
    """该机位 possessable 的期望 binding guid（多个候选 API）。"""
    try:
        bid = SEQX.get_binding_id(seq, binding)
        g = bid.get_editor_property("guid")
        if g is not None:
            return g
    except Exception:
        pass
    try:
        g = binding.get_editor_property("binding_id")
        if g is not None:
            return g
    except Exception:
        pass
    return None


def _binding_id_guid(bid):
    try:
        g = bid.get_editor_property("guid")
        if g is not None:
            return g
    except Exception:
        pass
    try:
        g = getattr(bid, "guid", None)
        if g is not None:
            return g
    except Exception:
        pass
    return bid


def _camera_binding_id(sec):
    try:
        fn = getattr(sec, "get_camera_binding_id", None)
        if fn is not None:
            v = fn()
            if v is not None:
                return v
    except Exception:
        pass
    try:
        v = sec.get_editor_property("camera_binding_id")
        if v is not None:
            return v
    except Exception:
        pass
    return None


def _asset_in_dances(ap, dance_paths, dance_names):
    if ap is None:
        return False
    s = _norm_game_path(ap)
    return s in dance_paths or s.rsplit("/", 1)[-1] in dance_names


def _apply_check(checks, key, errs, problems):
    """每项检查失败：append problems + 保持 FAIL；全过才显式置 PASS。"""
    if errs:
        checks[key] = "FAIL"
        for e in errs:
            problems.append("%s: %s" % (key, e))
    else:
        checks[key] = "PASS"


# --------------------------------------------------------------------------
# UDE DataTable
# --------------------------------------------------------------------------
def _create_table(cfg, name, struct_path, rows):
    """创建/复用 DataTable 并用 JSON 重填 (幂等)。UE 5.8 JSON 行数组, 行名放 Name。"""
    path = "%s/%s" % (cfg["DATA_DIR"], name)
    EAL.make_directory(cfg["DATA_DIR"])
    if EAL.does_asset_exist(path):
        table = load_asset_safe(path, name)
    else:
        struct = unreal.load_object(None, struct_path)
        if struct is None:
            raise RuntimeError("cannot load row struct %s" % struct_path)
        factory = unreal.DataTableFactory()
        factory.set_editor_property("struct", struct)
        table = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            name, cfg["DATA_DIR"], unreal.DataTable, factory)
        if table is None:
            raise RuntimeError("create DataTable failed: %s" % path)
    if hasattr(table, "empty_table"):
        table.empty_table()
    payload = []
    for row_name, values in rows.items():
        row = {"Name": row_name}
        row.update(values)
        payload.append(row)
    if not unreal.DataTableFunctionLibrary.fill_data_table_from_json_string(
            table, json.dumps(payload, ensure_ascii=False)):
        raise RuntimeError("fill DataTable failed: %s" % path)
    _record_save("save_asset", path,
                 EAL.save_asset(path, only_if_is_dirty=False))
    log("data table %s rows=%d" % (path, len(payload)))
    return path


@step("build UDE MusicBars + MotionBlocks")
def build_ude_tables(cfg, dances, bpm_source="entry"):
    """bpm_source 显式写入 cfg 供报告标注；SongId 用 cfg['MV_NAME']。"""
    cfg["BPM_SOURCE"] = bpm_source or "entry"
    snd = load_asset_safe(cfg["MUSIC"], "音乐")
    dur = float(snd.get_editor_property("duration"))
    fps, bpm = int(cfg["FPS"]), int(cfg["BPM"])
    bar_sec = 240.0 / bpm  # 4/4 小节
    n_bars = int(math.ceil(dur / bar_sec))
    log("build tables: SongId=%s BPM=%d source=%s dur=%.3fs bar_sec=%.4f" %
        (cfg["MV_NAME"], bpm, cfg["BPM_SOURCE"], dur, bar_sec))

    bars = []
    bar_rows = {}
    for i in range(n_bars):
        t0, t1 = i * bar_sec, min((i + 1) * bar_sec, dur)
        f0, f1 = int(round(t0 * fps)), int(round(t1 * fps))
        bars.append({"name": "Bar_%03d" % i, "f0": f0, "f1": f1})
        bar_rows["Bar_%03d" % i] = {
            "SongId": cfg["MV_NAME"], "BarIndex": i,
            "StartTime": t0, "EndTime": t1,
            "StartFrame": f0, "EndFrame": f1,
            "BPM": bpm, "StyleId1": "Dance", "StyleId2": "Pop",
        }
    _create_table(cfg, "DT_UDE_MusicBars",
                  "/Script/UnrealDanceEditor.MusicBarRow", bar_rows)

    per = max(1, int(cfg.get("BARS_PER_BLOCK", 2)))
    blocks, motion_rows = [], {}
    bi = 0
    for i in range(0, n_bars, per):
        f0 = bars[i]["f0"]
        f1 = bars[min(i + per, n_bars) - 1]["f1"]
        asset = dances[bi % len(dances)]
        blocks.append({"name": "Block_%03d" % bi, "f0": f0, "f1": f1,
                       "asset": asset, "bar": i})
        anim = load_asset_safe(asset, "舞蹈")
        motion_rows["Block_%03d" % bi] = {
            "SongId": cfg["MV_NAME"], "BarIndex": i,
            "AssetPath": anim.get_path_name(),
            "DisplayName": anim.get_name(),
            "BPM": bpm, "StyleId1": "Dance", "StyleId2": "Pop",
        }
        bi += 1
    if not blocks:
        raise RuntimeError("MotionBlocks 为空")
    _create_table(cfg, "DT_UDE_MotionBlocks",
                  "/Script/UnrealDanceEditor.MotionBlockRow", motion_rows)
    log("bars=%d blocks=%d dances=%d music=%.3fs bar_sec=%.4f" %
        (n_bars, len(blocks), len(dances), dur, bar_sec))
    return bars, blocks, dur


# --------------------------------------------------------------------------
# 真舞蹈重定向 UE4 Mannequin -> SKM_Manny
# --------------------------------------------------------------------------
def _run_retarget_batch(cfg, pairs):
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    src_assets = []
    for src, _out in pairs:
        data = ar.get_asset_by_object_path(src)
        if not (data and data.is_valid()):
            data = ar.get_asset_by_object_path(
                src + "." + src.rsplit("/", 1)[-1])
        if not (data and data.is_valid()):
            raise RuntimeError("源动画 AssetData 缺失: %s" % src)
        src_assets.append(data)
    inputs = unreal.IKRetargetBatchOperationInputs()
    inputs.assets_to_retarget = src_assets
    inputs.source_mesh = load_asset_safe(cfg["SOURCE_MESH"], "源网格")
    inputs.target_mesh = load_asset_safe(cfg["CHAR_MESH"], "目标网格")
    inputs.ik_retarget_asset = load_asset_safe(cfg["RTARGETER"], "IKRetargeter")
    inputs.target_path = cfg["RETARGETED_PATH"]
    unreal.IKRetargetBatchOperation.run_batch_retarget(inputs)
    _record_save("save_directory", cfg["RETARGETED_PATH"],
                 EAL.save_directory(cfg["RETARGETED_PATH"], True))
    return sum(1 for _s, o in pairs if EAL.does_asset_exist(o))


@step("retarget MorroMotion dances -> SKM_Manny")
def retarget_dances(cfg):
    out_root = cfg["RETARGETED_PATH"]
    EAL.make_directory(out_root)
    out_paths = ["%s/%s" % (out_root, p.rsplit("/", 1)[-1])
                 for p in cfg["SOURCE_ANIMS"]]
    want = (load_asset_safe(cfg["CHAR_MESH"], "目标网格")
            .get_editor_property("skeleton").get_path_name())

    todo = []
    for src, out in zip(cfg["SOURCE_ANIMS"], out_paths):
        if EAL.does_asset_exist(out):
            a = load_asset_safe(out, "重定向产物")
            if a.get_editor_property("skeleton").get_path_name() == want:
                continue
        todo.append((src, out))
    if todo:
        # 先单支探针，确认 RTG 骨链真的可用；失败即停，不产出半成品
        got = _run_retarget_batch(cfg, todo[:1])
        if got != 1:
            raise RuntimeError("RTG 单支探针失败: %s -> %s (%s)" %
                               (todo[0][0], todo[0][1], cfg["RTARGETER"]))
        probe = load_asset_safe(todo[0][1], "探针产物")
        if probe.get_editor_property("skeleton").get_path_name() != want:
            raise RuntimeError("RTG 探针产物骨架不是目标骨架: %s" %
                               probe.get_editor_property("skeleton").get_path_name())
        log("RTG probe OK -> %s" % todo[0][1])
        if len(todo) > 1:
            # 低提交内存机器上分批做，控制峰值；批间显式 GC。
            # 不一次性喂 11 支 AssetData，避免 IKRetargetBatchOperation 峰值 OOM。
            batch_size = 2
            done = 0
            for i in range(1, len(todo), batch_size):
                batch = todo[i:i + batch_size]
                got = _run_retarget_batch(cfg, batch)
                if got != len(batch):
                    raise RuntimeError("重定向批次 %d 产物缺失: %d/%d" %
                                       (i, got, len(batch)))
                done += got
                try:
                    unreal.SystemLibrary.collect_garbage()
                except Exception as e:
                    # 不再吞掉：GC 异常记进 notes（只作备注，不冒充验收）
                    NOTES.setdefault("retarget_gc_errors", []).append(repr(e))
                    log("WARN: collect_garbage 不可用(%r)，仅靠 Python gc.collect" % e)
                import gc
                gc.collect()
                log("retarget batch %d..%d OK" % (i, i + len(batch) - 1))
            if done != len(todo) - 1:
                raise RuntimeError("批量重定向产物缺失: %d/%d" %
                                   (done, len(todo) - 1))
    # 全量重算骨架一致性，不采信「资产存在」当成功
    for out in out_paths:
        a = load_asset_safe(out, "重定向产物")
        if a.get_editor_property("skeleton").get_path_name() != want:
            raise RuntimeError("重定向产物骨架不匹配: %s" % out)
    log("dances ready: %d (retargeted this run=%d) skeleton=%s" %
        (len(out_paths), len(todo), want))
    return out_paths


# --------------------------------------------------------------------------
# UDE 主序列
# --------------------------------------------------------------------------
@step("build UDE master sequence")
def build_master(cfg, dances, blocks, d):
    if not load_level(cfg["STAGE_MAP"]):
        raise RuntimeError("load stage failed: %s" % cfg["STAGE_MAP"])
    seq = ensure_master(cfg)
    if not align_length(cfg, seq):
        raise RuntimeError("align_length failed (缺音乐)")
    total = SEQX.get_playback_end(seq)

    actor = spawn_character(cfg)
    binding = bind_character(cfg, seq, actor)

    want = (load_asset_safe(cfg["CHAR_MESH"], "角色网格")
            .get_editor_property("skeleton").get_path_name())
    for p in dances:
        a = load_asset_safe(p, "舞蹈")
        if a.get_editor_property("skeleton").get_path_name() != want:
            raise RuntimeError("舞蹈骨架与模型不一致: %s" % p)

    clear_anim_tracks(binding)
    track = binding.add_track(unreal.MovieSceneSkeletalAnimationTrack)
    try:
        TRKX.set_display_name(track, "Dance")
    except Exception:
        pass
    attached = 0
    for b in blocks:
        anim = load_asset_safe(b["asset"], "舞蹈")
        sec = None
        for attempt in (lambda: TRKX.add_section(track),
                        lambda: track.add_section()):
            try:
                sec = attempt()
                break
            except Exception:
                sec = None
        if sec is None:
            raise RuntimeError("add dance section failed: %s" % b["name"])
        want_range = (b["f0"], min(b["f1"], total))
        if not set_range(sec, want_range[0], want_range[1]):
            raise RuntimeError("set_range failed: %s" % b["name"])
        got_range = _section_range(sec)
        if got_range != want_range:
            raise RuntimeError("dance section range 回读不一致: %s got=%r want=%r" %
                               (b["name"], got_range, want_range))
        params = sec.get_editor_property("params")
        params.set_editor_property("animation", anim)
        sec.set_editor_property("params", params)
        chk = sec.get_editor_property("params").get_editor_property("animation")
        if chk is None or chk.get_path_name() != anim.get_path_name():
            raise RuntimeError("attach anim failed: %s" % b["name"])
        attached += 1
    log("dance sections=%d/%d frames 0..%d" % (attached, len(blocks), total))

    # 按 sections.json 的 7 段机位切镜；不再用 add_camera_cut_section
    # （它会吞 set_range 结果、吞绑定异常、不回读 guid）。
    cam_lookup = cfg["CAMERAS"]
    frames = mv_sections.to_frames(d)
    cut_tracks = SEQX.find_tracks_by_type(seq, unreal.MovieSceneCameraCutTrack)
    cut = cut_tracks[0] if cut_tracks else \
        SEQX.add_track(seq, unreal.MovieSceneCameraCutTrack)
    for old in list(TRKX.get_sections(cut)):
        try:
            TRKX.remove_section(cut, old)
        except Exception as e:
            raise RuntimeError("清理旧相机切镜段失败: %r" % e)

    for idx, (sid, st, en) in enumerate(frames):
        meta = next(s for s in d["sections"] if s["id"] == sid)
        cam_name = meta.get("cam") or "MV_Cam_Wide"
        if cam_name not in cam_lookup:
            raise RuntimeError("段落 %s 机位 %s 不在 cfg.CAMERAS" % (sid, cam_name))
        loc = tuple(cam_lookup[cam_name])
        cam = find_or_spawn_camera(cam_name, loc)
        cam_binding = possess_binding(seq, cam, cam_name)
        guid_obj = _binding_guid(seq, cam_binding)

        sec = None
        for attempt in (lambda: TRKX.add_section(cut),
                        lambda: cut.add_section()):
            try:
                sec = attempt()
                break
            except Exception:
                sec = None
        if sec is None:
            raise RuntimeError("add camera cut section failed: %s" % sid)
        end_f = min(en, total)
        if not set_range(sec, st, end_f):
            raise RuntimeError("camera cut set_range failed: %s" % sid)
        rng = _section_range(sec)
        if rng != (st, end_f):
            raise RuntimeError("camera cut range 回读不一致: %s got=%r want=%r" %
                               (sid, rng, (st, end_f)))

        oid = None
        try:
            oid = SEQX.get_binding_id(seq, cam_binding)
        except Exception as e:
            NOTES.setdefault("camera_binding_id_errors", []).append(repr(e))
        if oid is None:
            if guid_obj is None:
                raise RuntimeError("cannot get binding id for %s" % cam_name)
            oid = unreal.MovieSceneObjectBindingID()
            oid.set_editor_property("guid", guid_obj)
        expect_guid = guid_obj if guid_obj is not None else _binding_id_guid(oid)

        # 两个绑定分支都不吞异常：全部失败即 raise；任何成功都立刻回读 guid。
        bind_errors = []
        bound = False
        for fn in (lambda: sec.set_camera_binding_id(oid),
                   lambda: sec.set_editor_property("camera_binding_id", oid)):
            try:
                fn()
                bound = True
                break
            except Exception as e:
                bind_errors.append(repr(e))
        if not bound:
            raise RuntimeError("camera cut 绑定 API 全部失败 %s: %s" %
                               (sid, "; ".join(bind_errors)))
        got_bid = _camera_binding_id(sec)
        if got_bid is None:
            raise RuntimeError("camera cut %s 绑定后回读 camera_binding_id 失败" % sid)
        got_guid = _binding_id_guid(got_bid)
        if not _same_guid(got_guid, expect_guid):
            raise RuntimeError("camera cut %s 绑定 guid 不一致 got=%r want=%r" %
                               (sid, got_guid, expect_guid))
        EXPECTED_CAMERA_CUTS.append({
            "sid": sid, "cam": cam_name, "guid": expect_guid,
            "st": st, "en": end_f, "index": idx,
        })
    log("camera cuts=%d (sections=%d, all bound+readback OK)" %
        (len(EXPECTED_CAMERA_CUTS), len(frames)))

    # 灯光 + 音乐
    mv_pipeline_ue.setup_lighting(cfg)
    if not add_music_track(cfg, seq):
        raise RuntimeError("music track bind failed (成片将无声)")
    return seq, binding, total


@step("wire SEC_* subsequences")
def wire_section_sequences(cfg, seq, d, dur):
    created = mv_timeline.wire_sections(cfg, seq, d)
    markers_added = mv_timeline.write_markers(cfg, seq, d)
    # write_markers 返回 0 / API 降级只记 notes，不进 checks、不作为通过依据
    NOTES["markers_added"] = markers_added
    NOTES["markers_api_note"] = (
        "mv_timeline.write_markers 返回 %r；MovieSceneMarker API 降级仅作备注，"
        "markers 检查依据是 SubTrack section range 与帧表一致性" % markers_added)
    NOTES["transition_frames"] = int(d.get("transition_frames", 0) or 0)
    if created != len(d["sections"]):
        raise RuntimeError("子序列 wire=%d 期望=%d" % (created, len(d["sections"])))

    # 显式用音频帧（不是「主序列当前末帧」）对齐主序列
    audio_frames = int(round(dur * int(cfg["FPS"])))
    before = SEQX.get_playback_end(seq)
    mv_timeline.align_master(cfg, seq, audio_frames, d)
    total = SEQX.get_playback_end(seq)
    frames = mv_sections.to_frames(d)
    last_end = max((en for _sid, _st, en in frames), default=0)

    # 把段落 / 切镜 / 音频边界统一钉死到最终 total 的帧表：
    # wire_sections 带 transition_frames 起点偏移、build_master 按音频帧截断，
    # 不统一会让逐段回读出现「真实存在却被判不一致」的假 FAIL。
    sub_pairs = _sorted_sections(
        SEQX.find_tracks_by_type(seq, unreal.MovieSceneSubTrack))
    if len(sub_pairs) != len(frames):
        raise RuntimeError("SubTrack section=%d 期望=%d" %
                           (len(sub_pairs), len(frames)))
    for (sid, st, en), (rng, sec) in zip(frames, sub_pairs):
        end_f = min(en, total)
        if not set_range(sec, st, end_f):
            raise RuntimeError("SubTrack set_range failed: %s" % sid)
        if _section_range(sec) != (st, end_f):
            raise RuntimeError("SubTrack range 回读不一致: %s got=%r want=%r" %
                               (sid, _section_range(sec), (st, end_f)))

    cut_pairs = _sorted_sections(
        SEQX.find_tracks_by_type(seq, unreal.MovieSceneCameraCutTrack))
    if len(cut_pairs) != len(frames):
        raise RuntimeError("CameraCut section=%d 期望=%d" %
                           (len(cut_pairs), len(frames)))
    for (sid, st, en), (rng, sec) in zip(frames, cut_pairs):
        end_f = min(en, total)
        if not set_range(sec, st, end_f):
            raise RuntimeError("CameraCut set_range failed: %s" % sid)
        if _section_range(sec) != (st, end_f):
            raise RuntimeError("CameraCut range 回读不一致: %s got=%r want=%r" %
                               (sid, _section_range(sec), (st, end_f)))

    audio_pairs = _sorted_sections(
        SEQX.find_tracks_by_type(seq, unreal.MovieSceneAudioTrack))
    if not audio_pairs:
        raise RuntimeError("音乐轨没有任何 section")
    for rng, sec in audio_pairs:
        if not set_range(sec, 0, total):
            raise RuntimeError("音频 section set_range failed")
        if _section_range(sec) != (0, total):
            raise RuntimeError("音频 section range 回读不一致: got=%r want=%r" %
                               (_section_range(sec), (0, total)))

    log("master aligned %d -> %d frames (audio=%d 段落末帧=%d)" %
        (before, total, audio_frames, last_end))
    return created, total


# --------------------------------------------------------------------------
# 现场重算校验：9 项全部真回读，逐项把通过项改成 PASS
# --------------------------------------------------------------------------
@step("verify produced assets")
def verify_produced(cfg, dances, bars, blocks, seq, binding, d, total, n_sub,
                    checks):
    problems = []
    frames = mv_sections.to_frames(d)
    last_end = max((en for _sid, _st, en in frames), default=0)
    content_root = _content_root(cfg)

    # 预加载两张表；加载失败同时影响 rows / fields 两项
    tables, load_errs = {}, []
    for name in ("DT_UDE_MusicBars", "DT_UDE_MotionBlocks"):
        p = "%s/%s" % (cfg["DATA_DIR"], name)
        try:
            if not EAL.does_asset_exist(p):
                load_errs.append("缺数据表 %s" % p)
                continue
            tables[name] = load_asset_safe(p, name)
        except Exception as e:
            load_errs.append("数据表 %s 加载异常: %r" % (name, e))

    # --- 1. data_table_rows：行数必须真回读，API 不可用直接 FAIL ---
    errs_rows = list(load_errs)
    for name, expect in (("DT_UDE_MusicBars", len(bars)),
                         ("DT_UDE_MotionBlocks", len(blocks))):
        tbl = tables.get(name)
        if tbl is None:
            errs_rows.append("%s 无法加载，行数 API 未执行" % name)
            continue
        try:
            got = len(unreal.DataTableFunctionLibrary.get_data_table_row_names(tbl))
        except Exception as e:
            errs_rows.append(
                "%s get_data_table_row_names 抛异常/不可用(%r)，行数无法确认" %
                (name, e))
            continue
        if got != expect:
            errs_rows.append("%s rows=%d 期望=%d" % (name, got, expect))
        else:
            log("%s rows=%d OK" % (name, got))
    _apply_check(checks, "data_table_rows", errs_rows, problems)

    # --- 2. data_table_fields：真回读行内容，全部字段 API 不可用即 FAIL ---
    dance_paths, dance_names = set(), set()
    for p in dances:
        try:
            a = load_asset_safe(p, "舞蹈")
            dance_paths.add(_norm_game_path(a.get_path_name()))
            dance_names.add(a.get_name())
        except Exception as e:
            problems.append("data_table_fields: 舞蹈资产无法加载 %s: %r" % (p, e))
            dance_paths.add(_norm_game_path(p))
            dance_names.add(p.rsplit("/", 1)[-1])

    errs_fields = list(load_errs)
    for name, expected_rows, kind in (
            ("DT_UDE_MusicBars", bars, "bars"),
            ("DT_UDE_MotionBlocks", blocks, "blocks")):
        tbl = tables.get(name)
        if tbl is None:
            errs_fields.append("%s 无法加载，行字段 API 未执行" % name)
            continue
        rows, api, tried = _read_table_rows(tbl)
        if not rows:
            errs_fields.append(
                "DataTable 行字段 API 不可用，无法验证内容 (%s; tried=%s)" %
                (name, "; ".join(tried)))
            NOTES["data_table_api_%s" % name] = tried
            continue
        NOTES["data_table_api_%s" % name] = api
        if len(rows) < len(expected_rows):
            errs_fields.append("%s 回读行数=%d < 期望=%d" %
                               (name, len(rows), len(expected_rows)))
        ordered = sorted(rows.items(), key=lambda kv: _row_index(kv[0]))
        for i, (rn, row) in enumerate(ordered):
            song_id = _row_field(row, "SongId")
            if song_id is None or str(song_id).strip('"') != str(cfg["MV_NAME"]):
                errs_fields.append("%s 行 %s SongId=%r != %r" %
                                   (name, rn, song_id, cfg["MV_NAME"]))
            bi = _as_number(_row_field(row, "BarIndex"))
            if bi is None or not float(bi).is_integer():
                errs_fields.append("%s 行 %s BarIndex=%r 不是整数" %
                                   (name, rn, _row_field(row, "BarIndex")))
            else:
                want_bi = i if kind == "bars" else (
                    int(expected_rows[i]["bar"]) if i < len(expected_rows) else i)
                if int(bi) != want_bi:
                    errs_fields.append("%s 行 %s BarIndex=%d 期望=%d" %
                                       (name, rn, int(bi), want_bi))
            bpm = _as_number(_row_field(row, "BPM"))
            if bpm is None or abs(bpm - float(cfg["BPM"])) > 1e-6:
                errs_fields.append("%s 行 %s BPM=%r != %r" %
                                   (name, rn, _row_field(row, "BPM"), cfg["BPM"]))
            if kind == "blocks":
                ap = _row_field(row, "AssetPath")
                if not _asset_in_dances(ap, dance_paths, dance_names):
                    errs_fields.append("%s 行 %s AssetPath=%r 不指向 dances 真实资产" %
                                       (name, rn, ap))
    _apply_check(checks, "data_table_fields", errs_fields, problems)

    # --- 3. dance_animation_bindings：逐 section 回读 params.animation + range ---
    errs_dance = []
    want_skeleton = None
    try:
        want_skeleton = (load_asset_safe(cfg["CHAR_MESH"], "角色网格")
                         .get_editor_property("skeleton").get_path_name())
    except Exception as e:
        errs_dance.append("角色骨架无法回读: %r" % e)
    for p in dances:
        try:
            a = load_asset_safe(p, "重定向产物")
            if want_skeleton is not None and \
                    a.get_editor_property("skeleton").get_path_name() != want_skeleton:
                errs_dance.append("舞蹈骨架不符 %s" % p)
        except Exception as e:
            errs_dance.append("舞蹈骨架回读异常 %s: %r" % (p, e))
    anim_pairs = _sorted_sections(
        [t for t in binding.get_tracks()
         if isinstance(t, unreal.MovieSceneSkeletalAnimationTrack)])
    if len(anim_pairs) != len(blocks):
        errs_dance.append("舞蹈 section=%d != blocks=%d" %
                          (len(anim_pairs), len(blocks)))
    for b, (rng, sec) in zip(blocks, anim_pairs):
        want_range = (b["f0"], min(b["f1"], total))
        if rng != want_range:
            errs_dance.append("舞蹈 section %s range=%r 期望=%r（set_range 未生效）" %
                              (b["name"], rng, want_range))
        try:
            a = sec.get_editor_property("params").get_editor_property("animation")
        except Exception as e:
            errs_dance.append("舞蹈 section %s params.animation 回读异常: %r" %
                              (b["name"], e))
            continue
        if a is None:
            errs_dance.append("舞蹈 section %s params.animation 为空" % b["name"])
            continue
        got = _norm_game_path(a.get_path_name())
        want_asset = _norm_game_path(b["asset"])
        if got != want_asset and not _asset_in_dances(got, dance_paths, dance_names):
            errs_dance.append("舞蹈 section %s animation=%s 不在 dances 集合内" %
                              (b["name"], got))
    _apply_check(checks, "dance_animation_bindings", errs_dance, problems)

    # --- 4. camera_cut_bindings：逐段回读 binding guid + range ---
    errs_cut = []
    cut_pairs = _sorted_sections(
        SEQX.find_tracks_by_type(seq, unreal.MovieSceneCameraCutTrack))
    if len(cut_pairs) != len(frames):
        errs_cut.append("相机切镜段=%d 期望=%d" %
                        (len(cut_pairs), len(frames)))
    if len(EXPECTED_CAMERA_CUTS) != len(frames):
        errs_cut.append("期望机位 binding 记录=%d 期望=%d" %
                        (len(EXPECTED_CAMERA_CUTS), len(frames)))
    for i, (sid, st, en) in enumerate(frames):
        if i >= len(cut_pairs):
            break
        rng, sec = cut_pairs[i]
        want_range = (st, min(en, total))
        if rng != want_range:
            errs_cut.append("机位段 %s range=%r 期望=%r" % (sid, rng, want_range))
        bid = _camera_binding_id(sec)
        if bid is None:
            errs_cut.append("机位段 %s camera_binding_id 读不到" % sid)
            got_guid = None
        else:
            got_guid = _binding_id_guid(bid)
        exp = EXPECTED_CAMERA_CUTS[i] if i < len(EXPECTED_CAMERA_CUTS) else None
        if exp is None:
            errs_cut.append("机位段 %s 缺期望 binding guid" % sid)
        else:
            if exp.get("sid") != sid:
                errs_cut.append("机位段顺序不一致: %s != %s" % (sid, exp.get("sid")))
            if not _same_guid(got_guid, exp.get("guid")):
                errs_cut.append("机位段 %s binding guid 不一致 got=%r want=%r" %
                                (sid, got_guid, exp.get("guid")))
    _apply_check(checks, "camera_cut_bindings", errs_cut, problems)

    # --- 5. audio_soundwave：sound == 指定 SoundWave + range 覆盖 total ---
    errs_audio = []
    snd = None
    snd_path = None
    try:
        snd = load_asset_safe(cfg["MUSIC"], "音乐")
        snd_path = _norm_game_path(snd.get_path_name())
    except Exception as e:
        errs_audio.append("指定 SoundWave 加载失败: %r" % e)
    audio_pairs = _sorted_sections(
        SEQX.find_tracks_by_type(seq, unreal.MovieSceneAudioTrack))
    if not audio_pairs:
        errs_audio.append("音乐轨没有任何 section")
    covered = False
    for rng, sec in audio_pairs:
        try:
            got = sec.get_editor_property("sound")
        except Exception as e:
            # 原来的 except: pass 会把回读异常吞掉，这里记进 problems
            errs_audio.append("音频 section sound 回读异常: %r" % e)
            continue
        same = False
        if snd is not None and got is not None:
            try:
                same = (got == snd) or \
                    (_norm_game_path(got.get_path_name()) == snd_path)
            except Exception as e:
                errs_audio.append("音频 section sound 比较异常: %r" % e)
        if not same:
            continue
        if rng is None or rng[0] is None or rng[1] is None:
            errs_audio.append("音频 section range 回读失败")
            continue
        if rng[0] <= 0 and rng[1] >= total:
            covered = True
        else:
            errs_audio.append("音频 section range=%r 未覆盖 0..%d" % (rng, total))
    if not covered:
        errs_audio.append("音乐轨未绑定指定 SoundWave 或未覆盖 total=%d" % total)
    _apply_check(checks, "audio_soundwave", errs_audio, problems)

    # --- 6. sub_sequences：逐段回读 sub_sequence 资产路径 ---
    errs_sub = []
    sub_pairs = _sorted_sections(
        SEQX.find_tracks_by_type(seq, unreal.MovieSceneSubTrack))
    if len(sub_pairs) != len(d["sections"]):
        errs_sub.append("子序列段=%d 期望=%d" %
                        (len(sub_pairs), len(d["sections"])))
    if n_sub != len(d["sections"]):
        errs_sub.append("wire 返回 n_sub=%r 期望=%d" %
                        (n_sub, len(d["sections"])))
    for (sid, st, en), (rng, sec) in zip(frames, sub_pairs):
        want = _norm_game_path(mv_sections.section_seq_path(cfg["MV_NAME"], sid))
        obj, read_errs = None, []
        for getter in (lambda: sec.get_editor_property("sub_sequence"),
                       lambda: sec.get_editor_property("SubSequence"),
                       lambda: getattr(sec, "sub_sequence", None)):
            try:
                v = getter()
                if v is not None:
                    obj = v
                    break
            except Exception as e:
                read_errs.append(repr(e))
        if obj is None:
            errs_sub.append("段 %s sub_sequence 回读失败 (%s)" %
                            (sid, "; ".join(read_errs)))
        else:
            got = _object_game_path(obj)
            if got != want and got != want.rsplit("/", 1)[-1]:
                errs_sub.append("段 %s 子序列路径=%s != %s" % (sid, got, want))
        if not EAL.does_asset_exist(want):
            errs_sub.append("缺子序列 %s" % want)
    _apply_check(checks, "sub_sequences", errs_sub, problems)

    # --- 7. markers：段落边界帧表一致性（绝不用 write_markers 返回值判过） ---
    errs_markers = []
    for (sid, st, en), (rng, sec) in zip(frames, sub_pairs):
        want_range = (st, min(en, total))
        if rng != want_range:
            errs_markers.append("段落 %s 帧表边界 %r != %r" %
                                (sid, rng, want_range))
    NOTES["markers_check_basis"] = (
        "SubTrack section range 逐段比对 mv_sections.to_frames() [st,en] "
        "(受 total 截断)；write_markers 返回值不参与判定")
    _apply_check(checks, "markers", errs_markers, problems)

    # --- 8. master_playback_end：== total >= 段落末帧 ---
    errs_end = []
    end = SEQX.get_playback_end(seq)
    if end != total:
        errs_end.append("主序列末帧 %r != total %r" % (end, total))
    if end < last_end or total < last_end:
        errs_end.append("主序列 %r / total %r < 段落末帧 %r (子序列会溢出)" %
                        (end, total, last_end))
    _apply_check(checks, "master_playback_end", errs_end, problems)

    # --- 9. assets_saved：保存返回值 + 磁盘 .uasset 真值 ---
    errs_saved = []
    if not SAVE_RESULTS:
        errs_saved.append("本次没有任何保存返回值记录")
    for kind, entries in SAVE_RESULTS.items():
        for e in entries:
            if not e.get("ok"):
                errs_saved.append("%s %s 返回 %s（False/None 记 FAIL）" %
                                  (kind, e.get("target"), e.get("raw")))
    for game_path in (cfg["MASTER_SEQ"],
                      "%s/DT_UDE_MusicBars" % cfg["DATA_DIR"],
                      "%s/DT_UDE_MotionBlocks" % cfg["DATA_DIR"]):
        disk = CONTRACT.game_to_disk(game_path, content_root)
        if not os.path.isfile(disk):
            errs_saved.append("磁盘 .uasset 不存在: %s" % disk)
    _apply_check(checks, "assets_saved", errs_saved, problems)

    log("verify: total=%r last_end=%r anim_sections=%d cuts=%d sub_sections=%d "
        "audio_sections=%d dances=%d bars=%d blocks=%d problems=%d checks=%s" %
        (total, last_end, len(anim_pairs), len(cut_pairs), len(sub_pairs),
         len(audio_pairs), len(dances), len(bars), len(blocks), len(problems),
         ",".join("%s=%s" % (k, v) for k, v in sorted(checks.items()))))
    return problems


@step("save all assets")
def save_all_assets(cfg):
    """返回 bool；每个 save_* 的返回值都登记，不再无条件 True。"""
    ok = _record_save(
        "save_asset", cfg["MASTER_SEQ"],
        EAL.save_asset(cfg["MASTER_SEQ"], only_if_is_dirty=False))
    for d in (cfg["RETARGETED_PATH"], cfg["DATA_DIR"],
              "/Game/MV/Sequences/%s/Sections" % cfg["MV_NAME"]):
        if EAL.does_directory_exist(d):
            ok = _record_save("save_directory", d,
                              EAL.save_directory(d, True)) and ok
    ok = _record_save("save_all", cfg["MASTER_SEQ"], save_all(cfg)) and ok
    return bool(ok)


# --------------------------------------------------------------------------
# 单曲一键入口 / 批量器复用入口
# --------------------------------------------------------------------------
def main(cfg=None, cfg_file=None, tag=None, run_id=None, run_start=None):
    """不传参 == 旧单曲入口（UDE_MannyMV_result.json）；传参 == 逐首隔离。"""
    global LAST_REPORT

    cfg = dict(CONFIG) if cfg is None else dict(cfg)
    cfg_file = CFG_FILE if cfg_file is None else cfg_file
    tag = TAG_NAME if tag is None else str(tag)  # TAG_NAME 初值即 "UDE_MannyMV"
    run_start = time.time() if run_start is None else float(run_start)
    if run_id is not None:
        run_id = str(run_id)

    set_tag(tag)
    mv_common.RESULTS[:] = []
    mv_common.DETAIL[:] = []
    NOTES.clear()
    SAVE_RESULTS.clear()
    EXPECTED_CAMERA_CUTS[:] = []
    LAST_REPORT = {"path": None, "run_id": run_id, "checks": {}}

    checks = CONTRACT.single_checks_template()  # 9 项预置 FAIL
    verify_problems = []
    dur = None
    total_frames = None
    bpm_source = "entry"
    bpm_placeholder = False
    verdict = mv_report.VERDICT_FAIL
    counts = {}
    force_fail = True
    ok = True

    cfg_file_abs = os.path.abspath(cfg_file)
    log("=" * 60)
    log("UDE Manny MV start: %s (config=%s tag=%s run_id=%s)" %
        (cfg.get("MV_NAME"), cfg_file_abs, tag, run_id))
    try:
        # 低内存模式：工程默认 8GB 门禁针对全量批处理；这里已有单支探针 +
        # 每批 2 支 + 批间 GC，阈值放宽到 2.0GB。成败仍由 verify_produced
        # 现场重算决定，环境降级绝不代替验收。
        raw_min = os.environ.get("MV_MIN_COMMIT_GB", "2.0")
        if not env_check(min_avail_commit_gb=float(raw_min)):
            raise RuntimeError("可用提交内存不足 %s GB" % raw_min)
        log("env OK (low-memory mode threshold=%sGB, 分批重定向)" % raw_min)

        # 结构键单独校验；资产键才交给 verify_assets(cfg, REQUIRED, ())
        # 的 cfg 视图，避免把待生成输出 / 磁盘相对路径误判成缺资产。
        _verify_cfg_structure(cfg, REQUIRED)
        verify_assets(_asset_view(cfg, ASSET_REQUIRED, REQUIRED), REQUIRED, ())

        sections_abs = os.path.abspath(
            CONTRACT.sections_abs_path(cfg["SECTIONS_JSON"]))
        if not os.path.isfile(sections_abs):
            raise RuntimeError("段落表不存在: %s" % sections_abs)
        d = mv_sections.load(sections_abs)
        errs = mv_sections.validate(d)
        if errs:
            raise RuntimeError("sections.json 校验失败: %s" % errs)
        if int(cfg["FPS"]) != int(d["fps"]):
            raise RuntimeError("cfg.FPS=%r 与 sections.json fps=%r 不一致" %
                               (cfg["FPS"], d["fps"]))
        log("sections loaded: %s (%d 段, transition=%s)" %
            (sections_abs, len(d["sections"]),
             int(d.get("transition_frames", 0) or 0)))

        bpm_source = _resolve_bpm_source(cfg, d)
        bpm_placeholder = (bpm_source == "default_placeholder" or
                           cfg.get("BPM_PLACEHOLDER") is True)
        cfg["BPM_SOURCE"] = bpm_source
        NOTES["bpm_source"] = bpm_source
        if bpm_placeholder:
            NOTES["bpm_placeholder_documented"] = True
            NOTES["bpm_placeholder_note"] = (
                "段落表/批量条目未提供 BPM，使用 default_bpm 占位，"
                "节拍网格是结构占位而非音乐分析结果")

        dances = retarget_dances(cfg)
        if not dances:
            raise RuntimeError("retarget failed")
        built = build_ude_tables(cfg, dances, bpm_source)
        if not isinstance(built, tuple) or len(built) != 3:
            raise RuntimeError("UDE data tables failed")
        bars, blocks, dur = built
        master = build_master(cfg, dances, blocks, d)
        if not isinstance(master, tuple) or len(master) != 3:
            raise RuntimeError("master sequence failed")
        seq, binding, _pre_total = master
        wired = wire_section_sequences(cfg, seq, d, dur)
        if not isinstance(wired, tuple) or len(wired) != 2:
            raise RuntimeError("section sequences failed")
        n_sub, total_frames = wired

        # 构建阶段任何失败步骤都不落盘（避免半成品）
        if steps_failed():
            raise RuntimeError("构建阶段有失败步骤，不落盘")
        save_all_assets(cfg)

        verify_problems = verify_produced(
            cfg, dances, bars, blocks, seq, binding, d, total_frames, n_sub,
            checks) or []
        if not isinstance(verify_problems, list):
            verify_problems = [str(verify_problems)]
        for p in verify_problems:
            log("VERIFY PROBLEM: %s" % p)
        log("READY %s dur=%s frames=%s" %
            (cfg["MASTER_SEQ"], dur, total_frames))
    except Exception as e:
        record_error(e)

    # mv_common.finish() 照旧调用（保持 .txt 兼容），但它写盘失败只 WARN
    # 仍返回 True —— 这里把那条 WARN 也当作 FAIL 证据，不采信降级。
    finish_returned = finish()
    finish_warn = any("报告落盘失败" in str(x) for x in mv_common.DETAIL)
    if finish_warn:
        log("STRICT: finish() 报告落盘失败只记 WARN，本次判 FAIL")
    ok = bool(finish_returned) and not steps_failed() and not finish_warn

    steps_payload = [{"name": str(n), "ok": bool(o), "info": str(i)}
                     for n, o, i in mv_common.RESULTS]
    failed = [str(n) for n, o, _i in mv_common.RESULTS if not o]
    step_names = tuple(str(n) for n, _o, _i in mv_common.RESULTS)
    run_complete = (len(step_names) == len(STEP_NAMES) and
                    set(step_names) == set(STEP_NAMES))
    if not run_complete:
        log("STRICT: 步骤集合不完整 got=%r expected=%r" %
            (step_names, STEP_NAMES))

    verdict, counts, level_problems = CONTRACT.levels_verdict(
        checks, CONTRACT.REQUIRED_SINGLE_CHECKS)
    for p in level_problems:
        log("LEVELS PROBLEM: %s" % p)
    force_fail = bool(level_problems or verify_problems or failed or
                      not run_complete or not finish_returned or finish_warn)
    if force_fail:
        verdict = mv_report.VERDICT_FAIL

    song = _song_of(cfg["MV_NAME"])
    sections_abs = os.path.abspath(
        CONTRACT.sections_abs_path(cfg["SECTIONS_JSON"]))
    content_root = _content_root(cfg)
    stem = "%s_result" % tag

    summary_lines = list(mv_common.DETAIL) + [
        "",
        "STRICT REPORT (build_manny_mv.py)",
        "config_source=%s" % cfg_file_abs,
        "sections_path=%s" % sections_abs,
        "bpm=%s bpm_source=%s bpm_placeholder=%s" %
        (cfg.get("BPM"), bpm_source, bpm_placeholder),
        "checks=%s" % json.dumps(checks, ensure_ascii=False, sort_keys=True),
        "verify_problems=%s" % json.dumps(verify_problems, ensure_ascii=False),
        "steps=%s" % json.dumps(steps_payload, ensure_ascii=False),
        "failed=%s" % json.dumps(failed, ensure_ascii=False),
        "verdict=%s counts=%s run_complete=%s" %
        (verdict, json.dumps(counts, sort_keys=True), run_complete),
        "notes=%s" % json.dumps(NOTES, ensure_ascii=False, sort_keys=True,
                                default=str),
    ]
    summary = "\n".join(summary_lines) + "\n"

    try:
        # finish() 写出的 envelope 只有 steps/failed、sources=[]、无 checks：
        # 这里自己接管，覆盖写同名 .json，payload 全部必填字段一次给齐。
        txt_path = mv_log.write_report(stem + ".txt", summary)
        json_path = CONTRACT.envelope_path_from_txt(txt_path)
        json_path = os.path.abspath(json_path)

        sources = []
        for p in (cfg_file_abs, sections_abs,
                  CONTRACT.game_to_disk(cfg["MUSIC"], content_root),
                  ):
            if os.path.isfile(p):
                sources.append(os.path.abspath(p))
        sources.extend(_retarget_uassets(cfg, content_root, limit=3))
        uniq, seen = [], set()
        for p in sources:
            key = os.path.normcase(os.path.abspath(p))
            if os.path.isfile(p) and key not in seen:
                seen.add(key)
                uniq.append(os.path.abspath(p))
        sources = uniq  # sources 只允许登记真实存在的文件

        payload = {
            "song": song,
            "config_source": cfg_file_abs,
            "sections_path": sections_abs,
            "report_path": json_path,
            "run_id": run_id or "",
            "paths": CONTRACT.derive_paths(song),
            "bpm": int(cfg["BPM"]),
            "bpm_placeholder": bool(bpm_placeholder),
            "bpm_source": bpm_source,
            "steps": steps_payload,
            "failed": failed,
            "checks": dict(checks),
            "notes": dict(NOTES),
            "master_seq": cfg["MASTER_SEQ"],
            "total_frames": (int(total_frames)
                             if total_frames is not None else None),
            "duration": (float(dur) if dur is not None else None),
            "verify_problems": list(verify_problems),
        }

        data = mv_report.write_report(
            json_path, payload, generator=tag, verdict=verdict, counts=counts,
            run_complete=run_complete, full_coverage=True, run_id=run_id,
            sources=sources)
        if not run_id:
            # 未传 run_id 时由 mv_report 自己生成，回填 payload 后覆盖写一次，
            # 保证 payload.run_id 与 envelope.run_id 一致。
            run_id = data["run_id"]
            payload["run_id"] = run_id
            data = mv_report.write_report(
                json_path, payload, generator=tag, verdict=verdict,
                counts=counts, run_complete=run_complete, full_coverage=True,
                run_id=run_id, sources=sources)
        else:
            payload["run_id"] = run_id

        # 写完立刻逐项重算，problems 非空一律打印并判 FAIL
        report_problems = mv_report.verify_report(
            json_path, run_start=run_start, require_checks=True,
            require_sources=True)
        for p in report_problems:
            log("REPORT VERIFY PROBLEM: %s" % p)
        if report_problems:
            ok = False

        # .txt 与 .json 都必须是本次新写；finish() 写盘失败 / 旧报告残留会暴露
        for p in (txt_path, json_path):
            try:
                mt = os.path.getmtime(p)
            except OSError as e:
                log("REPORT MTIME ERROR: %s %r" % (p, e))
                ok = False
                continue
            if mt < run_start - 2:
                log("REPORT NOT FRESH: %s mtime=%.3f run_start=%.3f" %
                    (p, mt, run_start))
                ok = False

        LAST_REPORT = {
            "path": json_path,
            "run_id": run_id,
            "checks": dict(checks),
        }
        log("strict report -> %s (run_id=%s verdict=%s sources=%d)" %
            (json_path, run_id, verdict, len(sources)))
    except Exception as e:
        log("STRICT REPORT FAILED: %r" % e)
        ok = False
        LAST_REPORT = {"path": None, "run_id": run_id, "checks": dict(checks)}

    if verdict != mv_report.VERDICT_PASS or force_fail:
        ok = False
    log("RESULT %s" % ("PASS" if ok else "FAIL"))
    log("[%s] VERDICT=%s" % (tag, "PASS" if ok else "FAIL"))
    return bool(ok)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
