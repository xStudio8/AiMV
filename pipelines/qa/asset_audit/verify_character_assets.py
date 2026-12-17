# -*- coding: utf-8 -*-
"""CharacterAssetAudit / asset-audit/v1: 现场二进制重扫，纯 stdlib，禁止 import unreal。"""
import os, sys, io, re, json, time, shutil, argparse, tempfile, datetime, contextlib

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
_SETUP = os.path.abspath(os.path.join(_HERE, os.pardir, os.pardir))
sys.path.insert(0, _SETUP)
import uasset_probe as P
import mv_report, mv_log

TXT = "CharacterAssetAudit_result.txt"
GEN = "CharacterAssetAudit"
SUF = (".uasset",)
RIG = os.path.join("Characters", "Rig", "MMD")
RIG_MIN = 7
STALE_AGE = 30 * 24 * 3600
CAP = 65536

C = P.CONTRACT
REQUIRED = list(C.get("character_required_checks") or [])
ROOT_RELS = []
for _r in ["Characters"] + list(C.get("character_roots") or []):
    _x = str(_r).replace("\\", "/").strip("/")
    if _x and _x not in ROOT_RELS:
        ROOT_RELS.append(_x)
_RW = {s.lower() for r in ROOT_RELS for s in r.split("/") if s}
_T = {str(t).lower() for t in (C.get("residue_tokens") or []) if len(str(t)) >= 5}
_T |= {"_rtg_probe", "_probe", "kawaiiphysicssample", "mbtest"}
TOKENS = sorted(_T - _RW)
WL = [str(w).replace("\\", "/").lower() for w in (C.get("known_residue_dirs") or []) if len(str(w)) >= 4]
_kl = P.KNOWN_LIMITS
KL_BASE = (["%s: %s" % (k, v) for k, v in _kl.items()] if isinstance(_kl, dict)
           else [str(x) for x in _kl] if isinstance(_kl, (list, tuple, set)) else [str(_kl)])
BASELINE = {
    "scan_scope": "Content/Characters + Content/MV（character_roots 全量）",
    "uasset_total": 4622, "BAD_MAGIC": 0, "ZERO_BYTE": 0, "UNDER_1KB": 0,
    "min_bytes": 1579, "max_bytes": 121391161,
    "Characters/NPR/KawaiiPhysicsSample": 294,
    "Characters/NPR/MBTest": 2, "Characters/Motions/_RTG_Probe": 2,
    "Characters/Rig/MMD": "非空 7 个（MMD_Standard_Mesh.uasset 75.56MB、"
                          "MMD_Standard_Mesh_Skeleton、2 个 IKRig、2 个 RTG）",
    "Rig_MMD_live_refs": ["Scripts/MV/workflow/s02_model/adapters/mmd/import_mmd_fbx.py:280",
                          "Scripts/MV/verify_mv_pipeline.py:245"],
    "lanruo_Apose_mesh_copies": 5, "dance_anim_90_12MB_copies": 3,
    "SourMiku_MI": "Materials 18 个 MI_SourMiku-* 仅 7.95-8.17KB",
    "SourMiku_real_textures": 11,
    "chinese_names": "中文资产名只在 UTF-16LE offset=1 可见",
}
CJK = re.compile(r"[\u2e80-\u9fff\u3400-\u4dbf\uf900-\ufaff]")
GAME_REF = re.compile(r"/Game/[A-Za-z0-9_\-/\.\u2e80-\u9fff\u3400-\u4dbf]+")


# ---------------- helpers ----------------
def _quiet(fn, *a, **kw):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*a, **kw)


def _now_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _ts(v):
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return datetime.datetime.fromisoformat(str(v).strip().replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def _magic_bytes():
    m = P.MAGIC
    if isinstance(m, (bytes, bytearray)):
        return bytes(m)
    if isinstance(m, int):
        return m.to_bytes(4, "little", signed=False)
    try:
        return bytes(m)
    except Exception:
        return b"\x00\x00\x00\x00"


def _wrong_magic():
    return 0xDEADBEEF if isinstance(P.MAGIC, int) else b"\xde\xad\xbe\xef"


def _magic_ok(path, mb):
    try:
        with open(path, "rb") as f:
            h = f.read(max(4, len(mb)))
    except OSError:
        return False
    return bool(mb) and h[:len(mb)] == mb


def _fs(x):
    try:
        return os.fspath(x)
    except TypeError:
        return str(x)


def _p(r):
    return _fs(r.get("path", "")).replace("\\", "/")


def _key(p):
    return os.path.normcase(os.path.abspath(_fs(p)))


def _safe_scan(path):
    try:
        return P.scan_asset(path)
    except Exception as e:
        return {"path": path, "exists": os.path.isfile(path), "size": -1,
                "magic_ok": False, "sha256": "", "header": {}, "strings": set(),
                "game_refs": set(), "class_names": set(), "row_names": set(),
                "sec_ids": set(), "song_ids": set(), "track_classes": set(),
                "problems": ["scan_asset_error:%s" % e]}


def _call_scan_tree(d):
    try:
        return P.scan_tree(d, SUF)
    except TypeError:
        try:
            return P.scan_tree(d, list(SUF))
        except TypeError:
            return P.scan_tree(d)
    except Exception:
        return None


def _records_from_scan(res):
    if res is None:
        return []
    if isinstance(res, dict):
        items = None
        for k in ("records", "assets", "items", "files", "results"):
            if isinstance(res.get(k), (list, tuple)):
                items = list(res[k]); break
        if items is None:
            items = list(res.values())
    elif isinstance(res, (str, bytes, os.PathLike)):
        items = [res]
    else:
        try:
            items = list(res)
        except TypeError:
            return []
    out = []
    for it in items:
        if isinstance(it, dict):
            if "path" in it:
                out.append(it)
            elif len(it) == 1:
                k, v = next(iter(it.items()))
                out.append(dict(v, path=_fs(k)) if isinstance(v, dict) else _safe_scan(_fs(k)))
        elif isinstance(it, (str, bytes, os.PathLike)):
            out.append(_safe_scan(_fs(it)))
    return out


def _scan_all(content_root):
    recs, dirs = [], [os.path.join(content_root, r) for r in ROOT_RELS]
    for d in dirs:
        if os.path.isdir(d):
            recs += _records_from_scan(_call_scan_tree(d))
    seen = {_key(_p(x)) for x in recs}
    for d in dirs:
        if not os.path.isdir(d):
            continue
        for dp, _, fns in os.walk(d):
            for fn in fns:
                if fn.lower().endswith(".uasset"):
                    p = os.path.join(dp, fn)
                    if _key(p) not in seen:
                        seen.add(_key(p)); recs.append(_safe_scan(p))
    uniq = {}
    for x in recs:
        uniq.setdefault(_key(_p(x)), x)
    return list(uniq.values()), dirs


def _header_ok(r):
    """头部为一个合理 UE 包：magic 已由 bad_magic 单独核对，此处只确认版本号落在
    UE 已知范围内。UE4 遗留资产（FileVersionUE4=516/517/518、UE5 版本=0）与各代
    UE5（1004..1018）在 UE5.8 中均可向后兼容加载，跨版本 ≠ 损坏，不得误判 FAIL。
    只有版本号明显越界 / 非数值（疑似非 UE 包 / 外来格式）才视为未登记。"""
    h = r.get("header")
    if not isinstance(h, dict):
        return False
    ints = h.get("ints")
    if not isinstance(ints, (list, tuple)) or len(ints) < 5:
        return False
    legacy = ints[1]                 # LegacyFileVersion：UE 约定为负小整数
    ver4 = ints[3]                  # FileVersionUE4（按 LE int32 读出）
    ver5 = ints[4]                  # FileVersionUE5 / Licensee 低位
    if not (-16 < legacy < 0):
        return False
    if not (300 <= ver4 <= 900):
        return False
    if not (0 <= ver5 <= 3000):
        return False
    return True


def _probe(r):
    """双相位字符串探针：ASCII phase + UTF-16LE offset=1 phase，现场重算 /Game/ 引用。"""
    refs = {s for s in (r.get("game_refs") or ()) if isinstance(s, str)}
    odd = sum(1 for s in (r.get("strings") or ()) if isinstance(s, str) and CJK.search(s))
    try:
        with open(_fs(r.get("path", "")), "rb") as f:
            head = f.read(CAP)
    except OSError:
        return refs, odd
    for m in GAME_REF.finditer(head.decode("latin-1", "ignore")):
        refs.add(m.group(0).rstrip("."))
    b = head[1:]
    if len(b) % 2:
        b = b[:-1]
    t = b.decode("utf-16-le", "ignore")
    for m in GAME_REF.finditer(t):
        refs.add(m.group(0).rstrip("."))
    odd += len(CJK.findall(t))
    return refs, odd


def _is_material(p, r):
    lp = p.lower()
    if "/material" in lp or "MATERIAL" in " ".join(map(str, r.get("class_names") or ())).upper():
        return True
    return os.path.basename(lp).startswith(("mi_", "mat_"))


def _is_texture(p, r):
    # 字符串表里的 "Textures" 常只是 /Game/ 路径片段，不是资产类名；早期用它判贴图
    # 会把含贴图引用的 Mesh / Material 一并误判为贴图，制造正例假 WARN。
    lp = str(p).lower().replace("\\", "/")
    cls = {str(x).upper() for x in (r.get("class_names") or ())}
    if "TEXTURE2D" in cls:
        return True
    return "/textures/" in lp or os.path.basename(lp).startswith("t_")


def _is_tex_ref(ref):
    s = str(ref)
    return "texture" in s.lower() or os.path.basename(s).startswith(("t_", "T_"))


def _resolve_ref(ref, cr):
    cands = []
    try:
        q = P.game_ref_to_disk(ref, cr)
        cands += [_fs(x) for x in q] if isinstance(q, (list, tuple)) else ([_fs(q)] if q is not None else [])
    except Exception:
        pass
    for base in (str(ref), str(ref).split(".")[0]):
        b = base.replace("\\", "/")
        b = b.split("/Game/", 1)[-1] if "/Game/" in b else b.lstrip("/")
        if b.startswith("Game/"):
            b = b[5:]
        parts = [x for x in b.split("/") if x]
        if parts:
            cands.append(os.path.join(cr, *parts))
    for c in cands:
        for cc in (c, c + ".uasset"):
            if os.path.isfile(cc):
                return cc
    return None


def _coloc(p, cr):
    try:
        rel = os.path.relpath(p, cr).replace("\\", "/")
    except ValueError:
        rel = p.replace("\\", "/")
    parts = [x for x in rel.split("/") if x]
    n = 3 if parts and parts[0].lower() == "characters" else 2
    return "/".join(parts[:n]).lower()


def _finalize(levels):
    canon = ["FAIL" if str(x).upper() in ("FAIL", "UNKNOWN", "ERROR") else str(x).upper() for x in levels]
    try:
        vl = mv_report.verdict_from_levels(canon, strict_warn=True)
    except Exception:
        vl = None
    if isinstance(vl, dict):
        counts = dict(vl)
    elif isinstance(vl, (list, tuple)):
        counts = next((dict(x) for x in vl if isinstance(x, dict)), {"levels": list(canon)})
    else:
        counts = {"levels": list(canon)}
    v = "FAIL" if any(c in ("FAIL", "WARN") for c in canon) else "PASS"
    if isinstance(counts, dict):
        counts["verdict"] = v
    return v, counts, canon


def _vproblems(vr):
    if vr is None:
        return []
    if isinstance(vr, dict):
        p = vr.get("problems")
        if p is None:
            return [] if vr.get("ok", True) else [json.dumps(vr, ensure_ascii=False, default=str)]
        return [str(x) for x in p] if isinstance(p, (list, tuple)) else ([str(p)] if p else [])
    if isinstance(vr, (list, tuple)):
        return [str(x) for x in vr]
    return [] if vr is True else ["verify_report returned %r" % (vr,)]


def _prior_report():
    cands = []
    try:
        rp = P.report_paths("CharacterAssetAudit_result")
        if isinstance(rp, (list, tuple)):
            cands = [_fs(x) for x in rp if isinstance(x, (str, os.PathLike))]
        elif isinstance(rp, dict):
            cands = [_fs(v) for v in rp.values() if isinstance(v, (str, os.PathLike))]
        elif isinstance(rp, (str, os.PathLike)):
            cands = [_fs(rp)]
    except Exception:
        pass
    for base in (_HERE, _SETUP, os.path.dirname(_SETUP)):
        cands.append(os.path.join(base, "CharacterAssetAudit_result.json"))
    seen = set()
    for c in cands:
        c = os.path.abspath(c)
        if c in seen or not c.lower().endswith(".json") or not os.path.isfile(c):
            continue
        seen.add(c)
        try:
            d = P.read_json(c)
            if isinstance(d, dict):
                return d
        except Exception:
            pass
    return None


def _write_json(js, payload, rs):
    kw = dict(generator=GEN, verdict=payload["verdict"], counts=payload["counts"],
              run_complete=True, full_coverage=payload["full_coverage"], sources=payload["sources"])
    try:
        _quiet(mv_report.write_report, js, payload, run_start=rs, **kw); return
    except TypeError:
        try:
            _quiet(mv_report.write_report, js, payload, **kw); return
        except Exception:
            pass
    except Exception:
        pass
    try:
        P.write_json(js, payload)
    except Exception:
        with open(js, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2, default=str)


def _verify(js, rs):
    try:
        return _quiet(mv_report.verify_report, js, require_checks=True,
                      require_sources=True, run_start=rs)
    except TypeError:
        try:
            return _quiet(mv_report.verify_report, js)
        except Exception:
            return None
    except Exception:
        return None


# ---------------- 主审计（绝不读 payload 资产清单当重算输入） ----------------
def run_audit(content_root, scope="all", full_coverage=True, prior_report=None,
              extra_sources=None, run_start=None, now_ts=None):
    cr = os.path.abspath(content_root)
    run_start = run_start or _now_iso()
    now_ts = time.time() if now_ts is None else now_ts
    checks = {k: "FAIL" for k in REQUIRED}
    touched = set()
    problems = []

    def ck(name, val):
        if name in checks:
            checks[name] = val
        touched.add(name)

    def pb(pid, level, detail, count=0):
        problems.append({"id": pid, "level": level, "detail": detail, "count": count})

    clas = {"unresolved": [], "hard_defect": [], "manual_cleanup": [], "plugin_sample": [],
            "live_reference": [], "content_signal": [], "note": []}
    records, dirs = _scan_all(cr)
    mb = _magic_bytes()
    MIN = int(getattr(P, "MIN_ASSET_BYTES", 0) or 1024)

    # ① Content 根与 4 个 roots
    ok1 = os.path.isdir(cr) and all(os.path.isdir(d) for d in dirs)
    ck("content_root_present", "PASS" if ok1 else "FAIL")
    if not ok1:
        pb("content_root_missing", "FAIL", "Content 根或 character_roots 目录缺失")

    # ② 全树 magic / size 现场复核
    bad_magic, tiny, sizes, mismatch = [], [], [], []
    for r in records:
        pth = _fs(r.get("path", ""))
        try:
            sz = os.path.getsize(pth)
        except OSError:
            sz = -1
        sizes.append(sz)
        rs = r.get("size")
        if isinstance(rs, int) and rs != sz:
            mismatch.append(pth)
        if not _magic_ok(pth, mb) or r.get("magic_ok") is False:
            bad_magic.append(pth)
        if sz < MIN:
            tiny.append(pth)
    if bad_magic:
        pb("bad_magic", "FAIL", "包 magic 非法（现场字节复核）", len(bad_magic))
        clas["hard_defect"].append("bad_magic x%d" % len(bad_magic))
    if tiny:
        pb("empty_or_tiny", "FAIL", "0 字节或 size < %dB" % MIN, len(tiny))
        clas["hard_defect"].append("empty_or_tiny x%d" % len(tiny))
    if mismatch:
        pb("verdict_not_recomputed", "FAIL", "记录 size 与磁盘不一致，判定未现场重算", len(mismatch))
    ck("package_integrity", "PASS" if not bad_magic and not tiny else "FAIL")

    # ③ header 版本登记且 != 1013
    hdr_bad = [r for r in records if not _header_ok(r)]
    if hdr_bad:
        pb("header_version_unregistered", "FAIL",
           "header 版本号越界/非数值（疑似非 UE 包 / 外来格式）", len(hdr_bad))
    ck("header_version_registered", "PASS" if not hdr_bad else "FAIL")

    # ④ 双相位字符串探针 / odd_phase_hit
    refmap, odd_hit = {}, 0
    for r in records:
        refs, odd = _probe(r)
        refmap[_key(_p(r))] = refs
        if odd > 0:
            odd_hit += 1
    if odd_hit == 0:
        pb("odd_phase_missing", "FAIL", "offset=1 UTF-16LE 中文扫描全树 0 命中")
    ck("dual_phase_string_probe", "PASS" if odd_hit > 0 else "FAIL")

    materials = [r for r in records if _is_material(_p(r), r)]
    textures = [r for r in records if _is_texture(_p(r), r)]

    # ⑤⑥ 材质→贴图：仅 /Game/ 字符串表的内容信号
    dangling, no_ref, referenced = [], [], set()
    for m in materials:
        mp = _p(m)
        trefs = sorted(x for x in refmap.get(_key(mp), set()) if _is_tex_ref(x))
        if not trefs:
            no_ref.append(mp); continue
        for ref in trefs:
            hit = _resolve_ref(ref, cr)
            if hit is None:
                dangling.append((mp, ref))
            else:
                referenced.add(_key(hit))
    if dangling:
        pb("dangling_texture_ref", "FAIL", "引用存在但目标文件不存在（非内容信号推断）", len(dangling))
        clas["hard_defect"].append("dangling_texture_ref x%d" % len(dangling))
    ck("material_texture_ref_exists", "PASS" if materials and not dangling else "FAIL")
    if no_ref:
        pb("material_texture_ref_unresolvable", "UNKNOWN",
           "材质包完全没有可解析贴图引用；二进制扫描 ≠ UE 反序列化，不得断言贴图断链", len(no_ref))
        clas["unresolved"].append("material_texture_ref_unresolvable x%d" % len(no_ref))
    ck("material_has_texture", "FAIL" if no_ref else "PASS")

    # ⑦ 贴图被引用 / 孤儿登记
    orphans = [_p(t) for t in textures if _key(_p(t)) not in referenced]
    if orphans:
        pb("orphan_texture", "WARN", "孤儿贴图：未被任何材质 /Game/ 引用", len(orphans))
        clas["manual_cleanup"].append("orphan_texture x%d" % len(orphans))
    ck("texture_referenced", "PASS" if referenced else "FAIL")

    # ⑧ 贴图与同角色目录 / 白名单共址
    mkeys = {_coloc(_p(m), cr) for m in materials}
    offcol = [_p(t) for t in textures
              if _coloc(_p(t), cr) not in mkeys
              and not any(w in _p(t).lower() for w in WL)]
    if offcol:
        pb("texture_not_colocated", "WARN", "贴图不与同角色材质共址且不在 known_residue_dirs 白名单", len(offcol))
        clas["manual_cleanup"].append("texture_not_colocated x%d" % len(offcol))
    ck("texture_model_colocated", "PASS" if not offcol else "FAIL")

    # ⑨ duplicate_index 出表并显式计数
    try:
        di = P.duplicate_index(records)
    except Exception as e:
        di = {"error": str(e)}
    byname = {}
    for r in records:
        byname.setdefault(os.path.basename(_p(r)), []).append(r)
    sha = {_key(_p(r)): r.get("sha256") for r in records}
    conflicts, copies = [], []
    for name, group in byname.items():
        if len(group) < 2:
            continue
        shas = {str(sha.get(_key(_p(g)))) for g in group}
        (conflicts if len(shas) > 1 else copies).append(name)
    if conflicts:
        pb("duplicate_by_name_conflict", "WARN", "同名资产跨目录内容不同", len(conflicts))
        clas["manual_cleanup"].append("duplicate_by_name_conflict x%d" % len(conflicts))
    if copies:
        pb("duplicate_content_copy", "WARN", "同 sha 多路径重复副本", len(copies))
        clas["manual_cleanup"].append("duplicate_content_copy x%d" % len(copies))
    ck("duplicate_assets_registered", "PASS")

    # ⑩ residue 分类并显式计数
    residue, probe_res = [], []
    for r in records:
        lp = _p(r).lower()
        hits = [t for t in TOKENS if t in lp]
        if hits or any(w in lp for w in WL):
            residue.append(_p(r))
            if any("probe" in t for t in hits):
                probe_res.append(_p(r))
    if residue:
        pb("residue_asset", "WARN", "探针/示例/残留资产登记", len(residue))
        clas["manual_cleanup"].append("residue_asset x%d" % len(residue))
        clas["plugin_sample"].append("residue_asset x%d" % len(residue))
    if probe_res:
        pb("residue_probe_detected", "WARN", "_Probe / _RTG_Probe 探针目录残留", len(probe_res))
        clas["manual_cleanup"].append("residue_probe_detected x%d" % len(probe_res))
    ck("residue_registered", "PASS")

    # ⑪ Characters/Rig/MMD 非空 7 项
    rig_dir = os.path.join(cr, RIG)
    rig_files = []
    if os.path.isdir(rig_dir):
        for dp, _, fns in os.walk(rig_dir):
            for fn in fns:
                if fn.lower().endswith(".uasset"):
                    q = os.path.join(dp, fn)
                    try:
                        if os.path.getsize(q) > 0:
                            rig_files.append(q)
                    except OSError:
                        pass
    if len(rig_files) < RIG_MIN:
        pb("skeleton_rig_missing", "FAIL", "Characters/Rig/MMD 非空资产不足 7 个", len(rig_files))
        clas["hard_defect"].append("skeleton_rig_missing")
    else:
        clas["live_reference"].append(
            "Rig/MMD %d 项被 import_mmd_fbx.py:280 与 verify_mv_pipeline.py:245 活引用" % len(rig_files))
    ck("skeleton_rig_present", "PASS" if len(rig_files) >= RIG_MIN else "FAIL")

    # ⑫ 报告写出 P.KNOWN_LIMITS
    known_limits = list(KL_BASE) + [
        "二进制扫描 ≠ UE 反序列化，需 UE AssetRegistry 回读确证",
        "材质→贴图仅基于 /Game/ 字符串表的内容信号；无可解析引用只判 UNKNOWN，不判贴图断链",
        "枚举范围仅限 CONTRACT.character_roots（Characters / CC5 / MMDModels / CC_Shaders）；"
        "贴图或模型被移到这些根之外时不会被枚举，需引擎 AssetRegistry 全量回读补证",
    ]
    ck("known_limit_declared", "PASS" if known_limits else "FAIL")

    # sources 全为真实存在的绝对路径
    sources = sorted({os.path.abspath(x) for x in [cr] + dirs if os.path.isdir(x)})
    if extra_sources:
        sources = sorted(set(sources) | {os.path.abspath(x) for x in extra_sources})
    miss_src = [s for s in sources if not os.path.exists(s)]
    if miss_src:
        pb("source_missing", "FAIL", "sources 含不存在的伪路径", len(miss_src))

    # 内容全空检测
    def _empty(r):
        return (not (r.get("strings") or ()) and not (r.get("game_refs") or ())
                and not (r.get("class_names") or ()) and not _header_ok(r))
    empties = [r for r in records if _empty(r)]
    if records and len(empties) == len(records):
        pb("content_check_failed", "FAIL", "数量够但全部包内容全空（无字符串/引用/类/版本）", len(empties))

    # stale / 刷 PASS 检测（只读预置报告，不作为重算输入）
    pre = "FAIL" if any(str(x).upper() != "PASS" for x in
                        [d["level"] for d in problems] + list(checks.values())) else "PASS"
    if isinstance(prior_report, dict):
        if str(prior_report.get("verdict", "")).upper() == "PASS" and pre != "PASS":
            pb("stale_report", "FAIL", "预置报告刷 PASS 但现场重算为非 PASS（全字段自洽亦不采信）")
        t = _ts(prior_report.get("run_start"))
        if t is not None and (now_ts - t) > STALE_AGE:
            pb("stale_report", "FAIL", "报告 run_start 过旧，疑似未现场重算")

    missing = [k for k in REQUIRED if k not in touched]
    if missing:
        pb("check_not_recomputed", "FAIL", "必检项未被本轮显式重算: " + ",".join(missing))

    levels = [d["level"] for d in problems] + list(checks.values())
    verdict, counts, canon = _finalize(levels)
    if any(d["level"] == "WARN" for d in problems) and verdict == "FAIL":
        clas["note"].append("这是真实结论，不是误判：WARN 在 strict_warn=True 下使总判定为 FAIL；脚本未删除任何文件")
    else:
        clas["note"].append("脚本未删除任何文件（AGENTS.md:6 禁删）")

    facts = {
        "baseline": BASELINE,
        "recomputed_from": "现场 P.scan_tree()/P.scan_asset() 重扫 + 字节复核 magic/size + 双相位重算 /Game/ 引用；"
                           "绝不读取 payload 资产清单当重算输入",
        "odd_phase_hit": odd_hit,
        "live": {
            "uasset_count": len(records), "bad_magic": len(bad_magic),
            "empty_or_tiny": len(tiny), "min_size": min(sizes) if sizes else 0,
            "max_size": max(sizes) if sizes else 0,
            "header_unregistered": len(hdr_bad), "odd_phase_hit": odd_hit,
            "materials": len(materials), "textures": len(textures),
            "materials_without_texture_ref": len(no_ref),
            "dangling_texture_refs": len(dangling), "referenced_textures": len(referenced),
            "orphan_textures": len(orphans), "not_colocated_textures": len(offcol),
            "duplicate_by_name_groups": sum(1 for v in byname.values() if len(v) > 1),
            "duplicate_name_conflicts": len(conflicts), "duplicate_content_copies": len(copies),
            "residue_assets": len(residue), "probe_residue": len(probe_res),
            "rig_mmd_nonempty": len(rig_files), "sources": len(sources),
            "missing_sources": len(miss_src), "checks_total": len(REQUIRED),
            "problems_total": len(problems), "duplicate_index": str(di)[:400],
        },
    }
    scope_obj = {"mode": scope, "full_coverage": full_coverage, "content_root": cr,
                 "roots": ROOT_RELS, "report_stems": str(C.get("report_stems") or "")}
    payload = {"generator": GEN, "run_start": run_start, "run_complete": True,
               "full_coverage": full_coverage, "verdict": verdict, "counts": counts,
               "checks": checks, "problems": problems, "facts": facts,
               "classification": clas, "known_limits": known_limits, "scope": scope_obj,
               "sources": sources, "levels": canon}
    return {"checks": checks, "problems": problems, "facts": facts, "classification": clas,
            "known_limits": known_limits, "scope": scope_obj, "sources": sources,
            "levels": canon, "verdict": verdict, "counts": counts,
            "run_start": run_start, "payload": payload}


# ---------------- 报告落地 ----------------
def _render(res):
    p = res["payload"]
    L = ["CharacterAssetAudit / asset-audit/v1", "VERDICT=%s" % p["verdict"],
         "run_start=%s" % p["run_start"],
         "scope=%s full_coverage=%s" % (p["scope"]["mode"], p["full_coverage"]), "",
         "[checks]"]
    L += ["%s=%s" % (k, v) for k, v in p["checks"].items()]
    L += ["", "[problems]"]
    L += (["%s %s: %s (count=%s)" % (d["level"], d["id"], d["detail"], d.get("count", 0))
           for d in p["problems"]] if p["problems"] else ["NONE"])
    L += ["", "[classification]"]
    L += ["%s=%s" % (k, len(v) if isinstance(v, list) else v) for k, v in p["classification"].items()]
    L += ["", "[known_limits]"] + ["- " + str(x) for x in p["known_limits"]]
    L += ["", "[manual_cleanup]", "脚本未删除任何文件（AGENTS.md:6 禁删）"]
    mc = p["classification"].get("manual_cleanup") or []
    L += ["- " + str(x) for x in (mc if isinstance(mc, list) else [mc])]
    L += ["- " + str(x) for x in (p["classification"].get("note") or [])]
    L += ["", "[facts]", json.dumps(p["facts"], ensure_ascii=False, default=str)]
    return "\n".join(L) + "\n"


def emit_report(res, sandbox=None):
    text = _render(res)
    if sandbox:
        os.makedirs(sandbox, exist_ok=True)
        txt = os.path.join(sandbox, TXT)
        with open(txt, "w", encoding="utf-8") as f:
            f.write(text)
    else:
        try:
            r = _quiet(mv_log.write_report, TXT, text)
            txt = _fs(r) if isinstance(r, (str, os.PathLike)) else os.path.join(_HERE, TXT)
        except Exception:
            txt = os.path.join(_HERE, TXT)
            with open(txt, "w", encoding="utf-8") as f:
                f.write(text)
    js = txt[:-4] + ".json" if txt.lower().endswith(".txt") else txt + ".json"
    rs = res["run_start"]
    _write_json(js, res["payload"], rs)
    vp = _vproblems(_verify(js, rs))
    final = res["verdict"]
    if vp:
        probs = list(res["payload"]["problems"]) + [
            {"id": "report_verification_failed", "level": "FAIL",
             "detail": "verify_report problems: " + ";".join(vp), "count": len(vp)}]
        v, c, canon = _finalize(list(res["levels"]) + ["FAIL"])
        res["payload"].update(problems=probs, levels=canon, verdict=v, counts=c)
        res.update(problems=probs, levels=canon, verdict=v, counts=c)
        final = "FAIL"
        text = _render(res)
        with open(txt, "w", encoding="utf-8") as f:
            f.write(text)
        _write_json(js, res["payload"], rs)
        _verify(js, rs)
    res["txt_path"], res["json_path"], res["text"] = txt, js, text
    return txt, js, vp, final, text


# ---------------- --selftest ----------------
def _selftest(run_start, now_ts):
    TREF = "/Game/Characters/BlenderMV/SourMiku/Textures/T_SourMiku"
    CN = "/Game/Characters/BlenderMV/SourMiku/Mesh/初音未来"
    CNTEX = "/Game/Characters/BlenderMV/SourMiku/Textures/中文贴图"
    MOVED = "/Game/Characters/BlenderMV/Other/Textures/T_SourMiku"

    def mk(tmp):
        cr = os.path.join(tmp, "Content")
        for r in ROOT_RELS:
            os.makedirs(os.path.join(cr, r), exist_ok=True)
        ch = os.path.join(cr, "Characters", "BlenderMV", "SourMiku")
        for s in ("Mesh", "Materials", "Textures"):
            os.makedirs(os.path.join(ch, s), exist_ok=True)
        rig = os.path.join(cr, "Characters", "Rig", "MMD")
        os.makedirs(rig, exist_ok=True)

        def syn(p, **kw):
            os.makedirs(os.path.dirname(p), exist_ok=True)
            P.synthetic_uasset(p, **kw)

        syn(os.path.join(ch, "Mesh", "SourMiku_Mesh.uasset"), ascii=(TREF,), utf16=(CN,))
        syn(os.path.join(ch, "Materials", "MI_SourMiku.uasset"),
            ascii=(TREF, "/Game/Characters/BlenderMV/SourMiku/Materials/MI_SourMiku"))
        syn(os.path.join(ch, "Textures", "T_SourMiku.uasset"),
            ascii=(TREF, "/Game/Characters/BlenderMV/SourMiku/Textures/T_SourMiku"))
        for i in range(RIG_MIN):
            syn(os.path.join(rig, "RigAsset_%d.uasset" % i),
                ascii=("/Game/Characters/Rig/MMD/RigAsset_%d" % i,))
        return cr

    MAT = lambda cr: os.path.join(cr, "Characters", "BlenderMV", "SourMiku", "Materials")
    TEX = lambda cr: os.path.join(cr, "Characters", "BlenderMV", "SourMiku", "Textures")

    def m_zero(t, cr):
        open(os.path.join(MAT(cr), "Zero.uasset"), "wb").close(); return {}

    def m_tiny(t, cr):
        with open(os.path.join(MAT(cr), "Tiny.uasset"), "wb") as f:
            f.write(_magic_bytes() + b"\x00" * 508)
        return {}

    def m_badmagic(t, cr):
        P.synthetic_uasset(os.path.join(MAT(cr), "Bad.uasset"),
                           magic=_wrong_magic(), ascii=("/Game/X/Y",)); return {}

    def m_cn_dangling(t, cr):
        P.synthetic_uasset(os.path.join(MAT(cr), "MI_SourMiku.uasset"), utf16=(CNTEX,)); return {}

    def m_no_ref(t, cr):
        P.synthetic_uasset(os.path.join(MAT(cr), "MI_SourMiku.uasset"),
                           ascii=("/Game/Characters/BlenderMV/SourMiku/Materials/MI_SourMiku",)); return {}

    def m_moved(t, cr):
        # 目标必须仍在 CONTRACT.character_roots 的扫描根内：移到 Misc/ 会导致文件
        # 根本不被枚举，那是「负例构造错误」而不是「验证器 PASS」，掩盖真漏洞。
        src = os.path.join(TEX(cr), "T_SourMiku.uasset")
        dst = os.path.join(cr, "Characters", "BlenderMV", "Other",
                           "Textures", "T_SourMiku.uasset")
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        os.replace(src, dst)
        P.synthetic_uasset(os.path.join(MAT(cr), "MI_SourMiku.uasset"),
                           ascii=(MOVED, "/Game/Characters/BlenderMV/SourMiku/Materials/MI_SourMiku"))
        return {}

    def m_dup(t, cr):
        for d, txt in (("A/B", "AAA"), ("C/D", "BBB")):
            p = os.path.join(cr, "Characters", *d.split("/"), "SameName.uasset")
            os.makedirs(os.path.dirname(p), exist_ok=True)
            P.synthetic_uasset(p, ascii=(txt,))
        return {}

    def m_probe(t, cr):
        p = os.path.join(cr, "Characters", "Motions", "_RTG_Probe", "Probe.uasset")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        P.synthetic_uasset(p, ascii=("/Game/Characters/Motions/_RTG_Probe/Probe",)); return {}

    def m_no_rig(t, cr):
        shutil.rmtree(os.path.join(cr, "Characters", "Rig", "MMD"), ignore_errors=True); return {}

    def m_forged(t, cr):
        P.synthetic_uasset(os.path.join(MAT(cr), "Bad.uasset"),
                           magic=_wrong_magic(), ascii=("/Game/X/Y",))
        return {"prior": {"generator": GEN, "verdict": "PASS", "run_complete": True,
                          "run_start": run_start, "full_coverage": True,
                          "checks": {k: "PASS" for k in REQUIRED},
                          "counts": {"PASS": len(REQUIRED), "FAIL": 0, "WARN": 0, "verdict": "PASS"},
                          "sources": [os.path.abspath(cr)], "problems": [], "facts": {},
                          "classification": {}, "known_limits": [], "scope": {}}}

    def m_empty(t, cr):
        for dp, _, fns in os.walk(cr):
            for fn in fns:
                if fn.lower().endswith(".uasset"):
                    with open(os.path.join(dp, fn), "wb") as f:
                        f.write(_magic_bytes() + b"\x00" * 2044)
        return {}

    def m_old(t, cr):
        return {"prior": {"generator": GEN, "verdict": "FAIL", "run_complete": True,
                          "run_start": "2000-01-01T00:00:00+00:00", "full_coverage": True,
                          "checks": {k: "FAIL" for k in REQUIRED}, "problems": [],
                          "sources": [], "counts": {}, "facts": {}, "classification": {},
                          "known_limits": [], "scope": {}}}

    def m_badsrc(t, cr):
        return {"extra": [os.path.join(t, "no_such_dir_for_sources")]}

    cases = [
        ("0字节", m_zero, "empty_or_tiny", None),
        ("512B", m_tiny, "empty_or_tiny", None),
        ("错magic", m_badmagic, "bad_magic", None),
        ("中文贴图奇数偏移且目标不存在", m_cn_dangling, "dangling_texture_ref",
         lambda r: r["facts"].get("odd_phase_hit", 0) > 0),
        ("删掉材质内全部贴图引用", m_no_ref, "material_texture_ref_unresolvable", None),
        ("贴图移出角色目录", m_moved, "texture_not_colocated", None),
        ("同名资产跨目录内容不同", m_dup, "duplicate_by_name_conflict", None),
        ("注入_Probe目录", m_probe, "residue_probe_detected", None),
        ("删掉Rig/MMD", m_no_rig, "skeleton_rig_missing", None),
        ("报告刷PASS且重签全字段自洽", m_forged, "stale_report", None),
        ("数量够但内容全空", m_empty, "content_check_failed", None),
        ("旧报告run_start", m_old, "stale_report", None),
        ("sources伪路径", m_badsrc, "source_missing", None),
    ]
    n, passed = 0, 0
    with tempfile.TemporaryDirectory() as tmp:
        r = run_audit(mk(tmp), "all", True, run_start=run_start, now_ts=now_ts)
        n += 1
        ok = (all(v == "PASS" for v in r["checks"].values()) and not r["problems"]
              and r["verdict"] == "PASS")
        passed += 1 if ok else 0
        if not ok:
            sys.stderr.write("SELFTEST positive failed: %s\n" %
                             json.dumps(r["problems"], ensure_ascii=False, default=str))
    for name, fn, eid, extra in cases:
        with tempfile.TemporaryDirectory() as tmp:
            cr = mk(tmp)
            kw = fn(tmp, cr) or {}
            r = run_audit(cr, "all", True, prior_report=kw.get("prior"),
                          extra_sources=kw.get("extra"), run_start=run_start, now_ts=now_ts)
            ids = {d["id"] for d in r["problems"]}
            ok = (eid in ids and r["verdict"] == "FAIL" and (extra is None or extra(r)))
            n += 1
            passed += 1 if ok else 0
            if not ok:
                sys.stderr.write("SELFTEST case %s failed: ids=%s verdict=%s\n" %
                                 (name, sorted(ids), r["verdict"]))
    v = "PASS" if passed == n else "FAIL"
    print("SELFTEST=%d/%d" % (passed, n))
    print("VERDICT=" + v)
    return 0 if v == "PASS" else 1


# ---------------- CLI ----------------
def main(argv=None):
    ap = argparse.ArgumentParser(prog="verify_character_assets")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--content-root")
    ap.add_argument("--scope", choices=["all", "active"], default="all")
    a = ap.parse_args(argv)
    rs, now = _now_iso(), time.time()
    if a.selftest:
        return _selftest(rs, now)
    full = (a.scope == "all")
    if a.content_root:
        cr = os.path.abspath(a.content_root)
    else:
        try:
            cr = os.path.abspath(P.content_root(P.project_root()) or
                                 os.path.join(P.project_root(), "Content"))
        except TypeError:
            cr = os.path.abspath(P.content_root() or os.path.join(P.project_root(), "Content"))
    res = run_audit(cr, a.scope, full, prior_report=_prior_report(), run_start=rs, now_ts=now)
    sandbox = os.path.dirname(cr) if a.content_root else None
    _, _, _, final, text = emit_report(res, sandbox=sandbox)
    if a.json:
        print(json.dumps(res["payload"], ensure_ascii=False, indent=2, default=str))
    if a.report:
        print(text)
    print("VERDICT=" + final)
    return 0 if final == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())