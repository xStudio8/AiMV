# -*- coding: utf-8 -*-
"""CharacterRepair：幂等的「材质实例 -> DiffuseColorMap 贴图」引用回接。

与 fix_chuying_materials.texture_for() 的「fail 后仍返回 default_tex」相反：
  1. 只做引用回接，绝不删除 / 覆盖 / 重命名任何既有 .uasset（AGENTS.md 禁删约定）；
  2. 任何贴图缺失 / 加载失败立即 FAIL 并中止，绝无默认图顶替；
  3. 默认 dry-run，只有 MV_REPAIR_APPLY=1 才真正写 UE 资产。

宿主 Python 3.12 纯 stdlib；import unreal 延迟到函数内并 try/except，
保证 `python -m py_compile` 在无引擎环境下通过。
"""
from __future__ import annotations
import argparse
import glob
import json
import os
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
_MV_SETUP = os.path.dirname(os.path.dirname(_HERE))
_ROOT = os.path.dirname(os.path.dirname(_MV_SETUP))
sys.path.insert(0, os.path.join(_ROOT, "Scripts", "MV"))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import mv_log
import mv_report
try:                                    # 同目录探针；缺失只记问题，不阻塞回接
    import uasset_probe as P
except Exception:                       # pragma: no cover
    P = None

TXT = "CharacterRepair_result.txt"
GEN = "CharacterRepair"
DEFAULT_PARAM = "DiffuseColorMap"
CHECK_KEYS = (
    "map_found", "map_parsed", "mesh_loaded", "slots_match",
    "textures_exist", "texture_params_readback", "no_fallback_used",
    "envelope_selfcheck",
)
KNOWN_LIMITS = [
    "UE 引擎侧本轮未实跑：set/get_material_instance_texture_parameter_value 未在引擎内验证。",
    "原始字节扫描 / .uasset 磁盘存在性 != UE 反序列化，不能证明贴图可在引擎内加载。",
    "payload_sha256 为无密钥 SHA256，主动改完再重签并对齐 mtime 仍可伪造。",
    "脚本不删除、不覆盖、不重命名任何资产；历史残留（同名材质实例 / 默认图）须人工清理。",
]

def _env(name, default=""):
    return os.environ.get(name, default)

def _ue_import():
    """延迟导入 unreal；宿主无引擎时返回 (None, 原因)。"""
    try:
        import unreal
        return unreal, ""
    except Exception as exc:
        return None, "import unreal 失败：%r" % (exc,)

def _tex_id(obj):
    """UE 对象 -> 可比对字符串；None 保持 None。"""
    if obj is None:
        return None
    for name in ("get_path_name", "get_name"):
        fn = getattr(obj, name, None)
        if callable(fn):
            try:
                return str(fn())
            except Exception:
                pass
    return str(obj)

def _ue_to_disk(path, content_root):
    """UE 包路径 -> 磁盘 .uasset 绝对路径；已是磁盘路径则原样返回。"""
    s = str(path or "").replace("\\", "/").strip()
    if not s:
        return ""
    if os.path.isabs(s) or (len(s) > 1 and s[1] == ":"):
        return os.path.abspath(s if s.lower().endswith(".uasset") else s + ".uasset")
    for pre in ("/Game/", "Game/", "/"):
        if s.startswith(pre):
            s = s[len(pre):]
            break
    if s.lower().endswith(".uasset"):
        s = s[:-7]
    parts = [p for p in s.split("/") if p]
    if parts:
        parts[-1] = parts[-1].split(".")[0]
    return os.path.abspath(os.path.join(content_root, *parts) + ".uasset")

def _ue_path(s, tex_disk, content_root):
    """磁盘型贴图路径反推 /Game 包路径，供 load_asset 使用。"""
    p = str(s).replace("\\", "/")
    if p.startswith(("/Game", "/Engine", "Game/")):
        return p if p.startswith("/") else "/" + p
    try:
        rel = os.path.splitext(os.path.relpath(tex_disk, content_root))[0]
        return "/Game/" + rel.replace(os.sep, "/").lstrip("./")
    except Exception:
        return p

def _map_candidates(explicit):
    """显式指定优先（不存在即 FAIL，不退回猜测）；否则按若干候选路径查找。"""
    if explicit:
        return [os.path.abspath(explicit)]
    c = [os.path.join(_HERE, "material_texture_map.json"),
         os.path.join(_MV_SETUP, "material_texture_map.json"),
         os.path.join(_MV_SETUP, "chuying", "material_texture_map.json"),
         os.path.join(_MV_SETUP, "config", "material_texture_map.json"),
         os.path.join(_MV_SETUP, "qa", "asset_audit", "config", "material_texture_map.json"),
         os.path.join(_ROOT, "Config", "material_texture_map.json"),
         os.path.join(_ROOT, "material_texture_map.json")]
    c += sorted(glob.glob(os.path.join(_MV_SETUP, "*", "material_texture_map.json")))
    c += sorted(glob.glob(os.path.join(_MV_SETUP, "*", "*", "material_texture_map.json")))
    out = []
    for p in c:
        ap = os.path.abspath(p)
        if ap not in out:
            out.append(ap)
    return out

def _first(d, keys, default=""):
    for k in keys:
        if isinstance(d, dict) and d.get(k) not in (None, ""):
            return d[k]
    return default

def parse_map(raw, content_root):
    """归一化 mesh_slots / slots / materials / textures / DiffuseColorMap 多种布局。"""
    probs = []
    if not isinstance(raw, dict):
        return "", [], ["映射表顶层不是 JSON 对象"]
    mesh = _first(raw, ("mesh", "mesh_path", "target_mesh", "skeletal_mesh", "mesh_asset"), "")
    if isinstance(mesh, dict):
        mesh = _first(mesh, ("path", "asset", "object_path", "mesh"), "")
    textures = raw.get("textures") if isinstance(raw.get("textures"), dict) else {}
    seq = raw.get("mesh_slots")
    if isinstance(seq, dict):
        mesh = mesh or _first(seq, ("mesh", "mesh_path", "target_mesh"), "")
        seq = seq.get("slots") or seq.get("materials") or seq
    if seq is None:
        seq = raw.get("slots")
    if seq is None:
        seq = raw.get("materials")
    if seq is None:
        seq = raw.get("textures")
    items = list(seq.items()) if isinstance(seq, dict) else [("", v) for v in seq] \
        if isinstance(seq, list) else []
    slots = []
    for key, val in items:
        if isinstance(val, str):
            val = {DEFAULT_PARAM: val}
        if not isinstance(val, dict):
            probs.append("槽位 %r 不是对象/字符串，无法解析" % (key,))
            continue
        slot_name = str(_first(val, ("slot", "slot_name", "material_slot",
                                     "material_slot_name", "name"), "") or key)
        mi = str(_first(val, ("material_instance", "material_instance_path", "mi",
                              "material", "material_path"), ""))
        tex = _first(val, (DEFAULT_PARAM, "diffuse_color_map", "diffuse",
                           "texture", "texture_path", "tex", "map"), "")
        if isinstance(tex, dict):
            tex = _first(tex, (DEFAULT_PARAM, "texture", "path", "asset"), "")
        if not tex:
            tex = textures.get(slot_name) or textures.get(key) or ""
            if isinstance(tex, dict):
                tex = _first(tex, (DEFAULT_PARAM, "texture", "path"), "")
        if not mi and str(key).startswith(("/Game", "Game/")):
            mi = str(key)
        param = str(_first(val, ("param", "parameter", "texture_param"),
                           DEFAULT_PARAM) or DEFAULT_PARAM)
        if not tex:
            probs.append("槽位 %r 缺 DiffuseColorMap 贴图路径（拒绝默认图顶替）" % slot_name)
            continue
        slots.append({"slot": slot_name, "material": mi or slot_name,
                      "texture": str(tex), "param": param,
                      "texture_disk": _ue_to_disk(tex, content_root)})
    if not slots:
        probs.append("未解析出任何可用槽位（mesh_slots/materials/textures 均不可用）")
    if not mesh:
        probs.append("映射表未给出目标网格路径（mesh/mesh_path/target_mesh）")
    return str(mesh or ""), slots, probs

def _slot_names(mesh_obj):
    """读 material_slots 名称序列；失败返回 None（不猜、不编造）。"""
    try:
        names = []
        for s in mesh_obj.get_editor_property("material_slots"):
            n = ""
            for attr in ("slot_name", "material_slot_name", "name"):
                try:
                    n = str(s.get_editor_property(attr))
                except Exception:
                    n = str(getattr(s, attr, "") or "")
                if n:
                    break
            names.append(n)
        return names
    except Exception:
        pass
    fn = getattr(mesh_obj, "get_material_slot_names", None)
    if callable(fn):
        try:
            return [str(x) for x in fn()]
        except Exception:
            pass
    return None

def _readback(ue, mi_obj, param):
    """回读贴图参数，返回 (值, 错误说明)。"""
    fn = getattr(getattr(ue, "MaterialEditingLibrary", None),
                 "get_material_instance_texture_parameter_value", None)
    if not callable(fn):
        return None, "缺少 get_material_instance_texture_parameter_value"
    try:
        return fn(mi_obj, param), ""
    except Exception as exc:
        return None, "回读抛错：%r" % (exc,)

def _note(st):
    return ("已应用：仅引用回接，未删除/覆盖/重命名任何资产" if st["apply"]
            else "未应用，需 MV_REPAIR_APPLY=1 重跑")

def _payload(st):
    return {"checks": dict(st["checks"]), "problems": list(st["problems"]),
            "slots": list(st["evidence"]), "known_limits": list(KNOWN_LIMITS),
            "apply_mode": bool(st["apply"]), "map": st["map_path"], "mesh": st["mesh"],
            "content_root": st["content_root"], "map_slots": len(st["slots"]),
            "processed_slots": len(st["evidence"]), "run_start": st["run_start"],
            "verdict": st["verdict"], "note": _note(st)}

def _text(st):
    L = ["CharacterRepair / asset-audit/v1", "VERDICT=%s" % st["verdict"],
         "APPLY=%d" % (1 if st["apply"] else 0), "RUN_START=%s" % st["run_start"],
         "MAP=%s" % (st["map_path"] or "<未找到>"),
         "MESH=%s" % (st["mesh"] or "<未指定>"),
         "CONTENT_ROOT=%s" % st["content_root"], "NOTE=%s" % _note(st),
         "SLOTS map=%d processed=%d run_complete=%s full_coverage=%s"
         % (len(st["slots"]), len(st["evidence"]), st["run_complete"], st["full_coverage"])]
    for r in st["evidence"]:
        L.append("[SLOT %02d] slot=%s param=%s texture=%s disk=%s "
                 "before=%s after=%s verdict=%s"
                 % (r["index"], r["slot"], r["param"], r["texture"],
                    r["texture_disk"], r["before"], r["after"], r["verdict"]))
    L.append("CHECKS:")
    L += ["  %s=%s" % (k, st["checks"][k]) for k in CHECK_KEYS]
    L.append("PROBLEMS:")
    L += ["  - %s" % p for p in st["problems"]] or ["  - <无>"]
    L.append("KNOWN_LIMITS:")
    L += ["  - %s" % x for x in KNOWN_LIMITS]
    return "\n".join(L) + "\n"

def _is_expected(problem, verdict):
    """非 PASS 结论下 verify_report 的连带抱怨属预期，不算 envelope 损坏。"""
    if verdict == mv_report.VERDICT_PASS:
        return False
    heads = ("verdict=", "counts.FAIL=", "counts.ERROR=", "counts.WARN=",
             "run_complete", "full_coverage", "报告登记的来源文件不存在",
             "report 未登记任何来源文件")
    return any(problem.startswith(h) for h in heads)

def _emit(st):
    """写 txt + json envelope，写完立即自验；返回 (verdict, json_path)。"""
    checks, problems = st["checks"], st["problems"]
    slots, ev = st["slots"], st["evidence"]
    processed = len(ev)
    st["run_complete"] = bool(slots) and not st["aborted"] and processed == len(slots)
    st["full_coverage"] = len(slots) == processed
    if slots and all(os.path.isfile(s["texture_disk"]) for s in slots):
        if st["ue_ok"] and not st["aborted"] and len(st["tex_objs"]) == len(slots):
            checks["textures_exist"] = "PASS"
        elif not st["ue_ok"]:
            problems.append("仅磁盘存在性核对，UE 反序列化未确证，textures_exist 保持 FAIL")
    if st["apply"] and st["run_complete"] and all(r["verdict"] == "PASS" for r in ev):
        checks["texture_params_readback"] = "PASS"
    else:
        problems.append("texture_params_readback 未确证：%s" %
                        ("dry-run 未写入/未回读" if not st["apply"] else "存在失败槽位"))
    checks["no_fallback_used"] = "PASS"     # 代码内无 default_tex / fallback 分支
    checks["envelope_selfcheck"] = "PASS"   # 乐观断言，自验不通过立即降级
    hard_fail = (st["aborted"] or checks["map_found"] == "FAIL"
                 or checks["map_parsed"] == "FAIL"
                 or (st["apply"] and checks["texture_params_readback"] == "FAIL"))
    if hard_fail:
        st["verdict"] = mv_report.VERDICT_FAIL       # 缺贴图等失败路径优先于 UNKNOWN
    elif st["apply"] and st["run_complete"] and all(v == "PASS" for v in checks.values()):
        st["verdict"] = mv_report.VERDICT_PASS
    else:
        st["verdict"] = mv_report.VERDICT_UNKNOWN    # dry-run 只能 UNKNOWN，绝不写 PASS

    def write_once():
        txt = mv_log.write_report(TXT, _text(st))
        js = txt[:-4] + ".json"
        mv_report.write_report(
            js, _payload(st), generator=GEN, verdict=st["verdict"],
            counts=mv_report.verdict_from_levels(checks.values())[1],
            run_complete=st["run_complete"], full_coverage=st["full_coverage"],
            sources=st["sources"])
        return js

    js = write_once()
    vp = mv_report.verify_report(js, require_checks=True, require_sources=True,
                                 run_start=st["run_start"])
    unexpected = [p for p in vp if not _is_expected(p, st["verdict"])]
    if unexpected:
        problems.extend("envelope 自验：" + p for p in unexpected)
        checks["envelope_selfcheck"] = "FAIL"
        if st["verdict"] == mv_report.VERDICT_PASS:
            st["verdict"] = mv_report.VERDICT_FAIL   # 任何失败路径不得落 PASS
        js = write_once()
        vp = mv_report.verify_report(js, require_checks=True, require_sources=True,
                                     run_start=st["run_start"])
        problems.extend("envelope 复验：" + p for p in vp
                        if not _is_expected(p, st["verdict"]))
    else:
        problems.extend("envelope 自验预期项：" + p for p in vp)
    return st["verdict"], js

def main(argv=None):
    ap = argparse.ArgumentParser(description="CharacterRepair 材质->贴图引用回接")
    ap.add_argument("--map")
    ap.add_argument("--mesh")
    ap.add_argument("--content-root")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a, _ = ap.parse_known_args(argv)         # UE commandlet 可能夹带额外参数
    try:
        run_start = float(_env("MV_AUDIT_RUN_START") or time.time())
    except ValueError:
        run_start = time.time()
    if run_start > time.time() + 60:
        run_start = time.time()
    content_root = os.path.abspath(a.content_root or _env("MV_REPAIR_CONTENT_ROOT")
                                   or _env("MV_CONTENT_ROOT")
                                   or os.path.join(_ROOT, "Content"))
    apply_mode = ((a.apply or _env("MV_REPAIR_APPLY") == "1")
                  and not a.dry_run and _env("MV_REPAIR_DRYRUN") != "1")
    st = {"checks": {k: "FAIL" for k in CHECK_KEYS}, "problems": [], "evidence": [],
          "slots": [], "map_path": "", "mesh": "", "content_root": content_root,
          "run_start": run_start, "apply": apply_mode, "verdict": mv_report.VERDICT_UNKNOWN,
          "run_complete": False, "full_coverage": False, "sources": [],
          "aborted": False, "ue_ok": False, "tex_objs": {}}
    problems = st["problems"]

    # ① 定位 + 解析映射表：找不到就 FAIL，绝不编造映射、绝不用默认图顶替
    cands = _map_candidates(a.map or _env("MV_MATERIAL_TEXTURE_MAP"))
    for p in cands:
        if os.path.isfile(p):
            st["map_path"] = p
            break
    if not st["map_path"]:
        problems.append("找不到 material_texture_map.json（候选 %d 个；请设 MV_MATERIAL_TEXTURE_MAP）"
                        % len(cands))
    else:
        st["checks"]["map_found"] = "PASS"
        st["sources"].append(st["map_path"])
        try:
            with open(st["map_path"], encoding="utf-8-sig") as f:
                raw = json.load(f)
            st["mesh"], st["slots"], pp = parse_map(raw, content_root)
            problems.extend(pp)
            if st["mesh"] and st["slots"] and not pp:
                st["checks"]["map_parsed"] = "PASS"
            else:
                problems.append("映射表解析不完整：拒绝编造映射 / 默认图顶替")
        except Exception as exc:
            problems.append("映射表 JSON 解析失败：%r" % (exc,))
    st["mesh"] = _env("MV_REPAIR_MESH") or a.mesh or st["mesh"]
    for s in st["slots"]:
        if s["texture_disk"] and s["texture_disk"] not in st["sources"]:
            st["sources"].append(s["texture_disk"])

    # ② UE 句柄：dry-run 也允许只读核对；apply 缺引擎直接 FAIL
    ue, ue_err = _ue_import()
    st["ue_ok"] = ue is not None
    if ue is None:
        if apply_mode:
            problems.append("apply 模式需要 UE Python 环境：%s" % ue_err)
            st["aborted"] = True
        else:
            problems.append("宿主无 unreal：UE 侧加载/槽位/回读未实跑，相关检查保持 FAIL：%s"
                            % ue_err)
    if P is None:
        problems.append("同目录 uasset_probe 不可用：跳过探针自检（不影响引用回接）")

    # ③ 加载网格并逐槽核对 material_slots 名称序列
    if not st["aborted"] and ue is not None and st["mesh"] and st["slots"]:
        try:
            mesh_obj = ue.EditorAssetLibrary.load_asset(st["mesh"])
        except Exception as exc:
            mesh_obj = None
            problems.append("load_asset(%s) 抛错：%r" % (st["mesh"], exc))
        if mesh_obj is None:
            problems.append("网格加载失败：%s" % st["mesh"])
            st["aborted"] = True
        else:
            st["checks"]["mesh_loaded"] = "PASS"
            names = _slot_names(mesh_obj)
            expected = [s["slot"] for s in st["slots"]]
            if names is None:
                problems.append("无法读取 material_slots 名称序列")
                st["aborted"] = True
            elif names != expected:
                problems.append("材质槽名称序列与映射表不一致：mesh=%r map=%r"
                                % (names, expected))
                st["aborted"] = True
            else:
                st["checks"]["slots_match"] = "PASS"

    # ④ 逐槽回接（仅 apply 才写）：任何贴图缺失 / 加载失败即 FAIL 并中止
    mi_objs = {}
    if not st["aborted"] and st["slots"]:
        for i, s in enumerate(st["slots"]):
            row = {"index": i, "slot": s["slot"], "material": s["material"],
                   "param": s["param"], "texture": s["texture"],
                   "texture_disk": s["texture_disk"], "before": None,
                   "after": None, "verdict": "FAIL"}
            if not os.path.isfile(s["texture_disk"]):
                problems.append("贴图 .uasset 磁盘缺失：%s（槽位 %s）"
                                % (s["texture_disk"], s["slot"]))
                row["verdict"] = "FAIL_MISSING_TEXTURE"
                st["evidence"].append(row)
                st["aborted"] = True
                break
            tex_obj = mi_obj = None
            if ue is not None:
                ue_tex = _ue_path(s["texture"], s["texture_disk"], content_root)
                try:
                    tex_obj = ue.EditorAssetLibrary.load_asset(ue_tex)
                except Exception as exc:
                    problems.append("贴图 load_asset(%s) 抛错：%r" % (ue_tex, exc))
                if tex_obj is None:
                    problems.append("贴图加载失败：%s（绝不 fallback 默认图）" % ue_tex)
                    row["verdict"] = "FAIL_LOAD_TEXTURE"
                    st["evidence"].append(row)
                    st["aborted"] = True
                    break
                st["tex_objs"][i] = tex_obj
                if s["material"] not in mi_objs:
                    mi_objs[s["material"]] = ue.EditorAssetLibrary.load_asset(s["material"])
                mi_obj = mi_objs[s["material"]]
                if mi_obj is None:
                    problems.append("材质实例加载失败：%s" % s["material"])
                    row["verdict"] = "FAIL_LOAD_MI"
                    st["evidence"].append(row)
                    st["aborted"] = True
                    break
                before, rb = _readback(ue, mi_obj, s["param"])
                row["before"] = _tex_id(before)
                if rb:
                    problems.append("槽位 %s 回读 before 异常：%s" % (s["slot"], rb))
            if apply_mode:
                try:
                    ue.MaterialEditingLibrary.set_material_instance_texture_parameter_value(
                        mi_obj, s["param"], tex_obj)
                    after, rb = _readback(ue, mi_obj, s["param"])
                    row["after"] = _tex_id(after)
                    if rb:
                        problems.append("槽位 %s 回读 after 异常：%s" % (s["slot"], rb))
                    good = (not rb and row["after"] is not None
                            and row["after"] == _tex_id(tex_obj))
                    row["verdict"] = "PASS" if good else "FAIL_READBACK"
                    if not good:
                        problems.append("槽位 %s 贴图参数回读未确证（before=%r after=%r 期望=%r）"
                                        % (s["slot"], row["before"], row["after"],
                                           _tex_id(tex_obj)))
                        st["evidence"].append(row)
                        st["aborted"] = True
                        break
                except Exception as exc:
                    problems.append("槽位 %s 回接抛错：%r" % (s["slot"], exc))
                    row["verdict"] = "FAIL_SET"
                    st["evidence"].append(row)
                    st["aborted"] = True
                    break
            else:
                row["verdict"] = "DRYRUN"
            st["evidence"].append(row)

    verdict, _js = _emit(st)
    print("VERDICT=%s" % verdict)
    print("APPLY=%d" % (1 if apply_mode else 0))
    return {mv_report.VERDICT_PASS: 0, mv_report.VERDICT_FAIL: 1}.get(verdict, 2)

if __name__ == "__main__":
    sys.exit(main())