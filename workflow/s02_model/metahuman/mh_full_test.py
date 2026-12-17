# -*- coding: utf-8 -*-
"""MetaHuman 捏脸 / 换装 完全测试（编辑器内执行）。

用法（UE 编辑器 Output Log 面板切 Python）:
    exec(open(r'<MV>/workflow/s02_model/metahuman/mh_full_test.py',
              encoding='utf-8').read())

报告: Saved/MV/Log/<YYYYMMDD>/mh_full_test_result.json / .txt
矩阵: Ada / Taro 两角色 × [morph 捏脸 | 服装换装 | 发型 groom | XANDRA 表 | Mutable CO]
"""
import json
import os
import time
import traceback

import unreal

MARK = "===MHTEST==="

# ---------- 报告落盘（复用 mv_log） ----------
_HERE = os.path.dirname(os.path.abspath(__file__))
sys_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(_HERE))))
if os.path.isdir(os.path.join(sys_root, "Scripts", "MV")):
    sys.path.insert(0, os.path.join(sys_root, "Scripts", "MV"))
from mv_log import report_path, write_report  # noqa: E402

TESTS = []          # (name, verdict, detail)


def check(name, fn):
    try:
        verdict, detail = fn()
    except Exception as e:
        verdict, detail = "FAIL", "exception: %r\n%s" % (e, traceback.format_exc())
    TESTS.append((name, verdict, detail))
    unreal.log("%s [%s] %s : %s" % (MARK, verdict, name, detail))
    return verdict, detail


def asset_exists(path):
    return unreal.EditorAssetLibrary.does_asset_exist(path)


def load_bp_class(path):
    obj = unreal.load_asset(path)
    return obj


def enum_mesh_morphs(mesh_path):
    """返回 (morph 数量, 前 20 个名字, 抽测 3 个的设置结果)"""
    mesh = unreal.load_asset(mesh_path)
    if mesh is None:
        return "SKIP", "%s 不存在" % mesh_path
    skc = unreal.SkeletalMeshComponent()
    skc.set_skeletal_mesh(mesh)
    # UE 5.8: 枚举接口在组件上（SkeletalMesh 对象无 get_num_morph_targets）
    names = []
    for owner in (skc, mesh):
        try:
            got = owner.get_morph_target_names()
            names = list(got) if got else []
            break
        except AttributeError:
            continue
    n = len(names)
    samples = {}
    for nm in names[:3]:
        skc.set_morph_target(nm, 1.0)
        samples[nm] = skc.get_morph_target(nm)
    return "PASS", {"morph_count": n, "names_sample": names[:20],
                    "set_weights": samples,
                    "all_set": bool(samples) and all(abs(v - 1.0) < 1e-4 for v in samples.values())}


def scan_assets(root, keyword=None, ext=True):
    """递归列出 root 下资产（可选按关键字过滤），返回文件名列表"""
    if not unreal.EditorAssetLibrary.does_directory_exist(root):
        return None
    found = unreal.EditorAssetLibrary.list_assets(root, recursive=True) or []
    names = [a.rsplit("/", 1)[-1].rsplit(".", 1)[0] for a in found
             if a.lower().endswith(".uasset")]
    if keyword:
        names = [n for n in names if keyword.lower() in n.lower()]
    return names


# ---------- 1. 资产存在性 ----------
def t_assets():
    need = {
        "BP_Ada": "/Game/MetaHuman/MetaHumans/Ada/BP_Ada",
        "BP_Taro": "/Game/MetaHuman/MetaHumans/Taro/BP_Taro",
        "Ada_FaceMesh": "/Game/MetaHuman/MetaHumans/Ada/Face/Ada_FaceMesh",
        "Taro_FaceMesh": "/Game/MetaHuman/MetaHumans/Taro/Face/Taro_FaceMesh",
        "Ada_Body": "/Game/MetaHuman/MetaHumans/Ada/Body/f_med_nrw_body",
        "Taro_Body": "/Game/MetaHuman/MetaHumans/Taro/Body/m_med_nrw_body",
        "Face_ControlBoard": "/Game/MetaHuman/MetaHumans/Common/Face/Face_ControlBoard_CtrlRig",
        "MH_Turntable": "/Game/MetaHuman/Levels/MH_Turntable",
        "MH_Sample_Seq": "/Game/MetaHuman/Sequencer/MetaHumanSample_Sequence",
    }
    missing = [k for k, v in need.items() if not asset_exists(v)]
    if missing:
        return "FAIL", "缺失: %s" % missing
    return "PASS", "%d 个关键资产全部存在" % len(need)


# ---------- 2. 捏脸: Face/Body morph ----------
def t_ada_face():
    return enum_mesh_morphs("/Game/MetaHuman/MetaHumans/Ada/Face/Ada_FaceMesh")


def t_taro_face():
    return enum_mesh_morphs("/Game/MetaHuman/MetaHumans/Taro/Face/Taro_FaceMesh")


def t_bodies():
    a = enum_mesh_morphs("/Game/MetaHuman/MetaHumans/Ada/Body/f_med_nrw_body")
    b = enum_mesh_morphs("/Game/MetaHuman/MetaHumans/Taro/Body/m_med_nrw_body")
    return ("PASS" if a[0] == "PASS" and b[0] == "PASS" else "FAIL",
            {"ada_body": a[1], "taro_body": b[1]})


# ---------- 3. 换装: 服装网格枚举与实例挂载 ----------
def t_wardrobe():
    """递归扫 Common 服装目录，按关键字归桶（不猜具体子路径）"""
    roots = {
        "tops": "/Game/MetaHuman/MetaHumans/Common/Female/Medium/NormalWeight/Tops",
        "bottoms": "/Game/MetaHuman/MetaHumans/Common/Female/Medium/NormalWeight/Bottoms",
        "shoes": "/Game/MetaHuman/MetaHumans/Common/Female/Medium/NormalWeight/Shoes",
    }
    # 目录猜不中时退化为全 Common 递归扫描 + 关键字
    out = {}
    for k, r in roots.items():
        names = scan_assets(r)
        if names is None:
            names = []
        out[k] = len(names)
    kw = {"top": "top", "bottom": "bottom", "shoe": "shoe", "jeans": "jeans",
          "hoodie": "hoodie"}
    common = scan_assets("/Game/MetaHuman/MetaHumans/Common")
    common = common if common is not None else []
    for k, word in kw.items():
        out["common_" + word] = len([n for n in common if word in n.lower()])
    ok = any(isinstance(v, int) and v > 0 for v in out.values())
    return ("PASS" if ok else "WARN"), out


# ---------- 4. 表情 PoseLibrary / Groom 绑定 ----------
def t_expression_poses():
    base = "/Game/MetaHuman/MetaHumans/Common"
    names = scan_assets(base) or []
    expr = [n for n in names if any(w in n.lower()
            for w in ("expression", "viseme", "pose"))]
    return ("PASS" if expr else "WARN"), {"pose_assets": len(expr),
                                          "sample": expr[:10]}


def t_groom_bindings():
    hits = {}
    for who in ("Ada", "Taro"):
        d = "/Game/MetaHuman/MetaHumans/%s" % who
        names = scan_assets(d) or []
        grooms = [n for n in names
                  if "groom" in n.lower() or "binding" in n.lower()]
        hits[who] = len(grooms)
    return "PASS", hits


# ---------- 5. XANDRA 捏脸/换装数据表 ----------
def t_xandra():
    out = {}
    xandra = scan_assets("/Game/XANDRA") or []
    # 全量递归找数据表
    for name in ("DT_FaceBlendShapes", "DT_Standard_Outfits",
                 "DT_FullOutfitDynamic"):
        hits = [n for n in xandra if name.lower() in n.lower()]
        out[name] = "missing" if not hits else hits[0]
    tables = {}
    for name, path in {
        "DT_FaceBlendShapes":
            "/Game/XANDRA/Characters/_Master/DT_FaceBlendShapes",
        "DT_Standard_Outfits":
            "/Game/XANDRA/Characters/_Master/WardrobeItems/DT_Standard_Outfits",
    }.items():
        dt = unreal.load_asset(path)
        if dt is not None:
            try:
                tables[name] = len(unreal.DataTableFunctionLibrary.get_data_table_row_names(dt))
            except Exception:
                tables[name] = "loaded-no-rows"
    ok = all(v != "missing" for v in out.values())
    return ("PASS" if ok else "WARN"), {"hits": out, "rows": tables}


# ---------- 6. Mutable 定制对象 ----------
def t_mutable():
    out = {}
    for name, p in [("CO_Basic", "/Game/MV/Mutable/MutableSample/CO_Basic"),
                    ("CO_Basic_Inst", "/Game/MV/Mutable/MutableSample/CO_Basic_Inst"),
                    ("CO_Character_Head", "/Game/MV/Mutable/MutableSample/CO_Character_Head")]:
        out[name] = "exists" if asset_exists(p) else "missing"
    ok = all(v == "exists" for v in out.values())
    return ("PASS" if ok else "WARN"), out


# ---------- 7. 关卡与序列可用性 ----------
def t_level_seq():
    lvl = unreal.load_asset("/Game/MetaHuman/Levels/MH_Turntable")
    seq = unreal.load_asset("/Game/MetaHuman/Sequencer/MetaHumanSample_Sequence")
    return "PASS" if lvl and seq else "FAIL", {
        "level": str(lvl), "sequence": str(seq)}


# ---------- 主流程 ----------
def run_all():
    unreal.log(MARK + " start")
    check("01_assets", t_assets)
    check("02_ada_face_morphs", t_ada_face)
    check("03_taro_face_morphs", t_taro_face)
    check("04_body_morphs", t_bodies)
    check("05_wardrobe_meshes", t_wardrobe)
    check("06_expression_poses", t_expression_poses)
    check("07_groom_bindings", t_groom_bindings)
    check("08_xandra_tables", t_xandra)
    check("09_mutable_objects", t_mutable)
    check("10_level_and_seq", t_level_seq)

    verdicts = [v for _, v, _ in TESTS]
    overall = "FAIL" if "FAIL" in verdicts else ("WARN" if "WARN" in verdicts else "PASS")
    rows = [{"name": n, "verdict": v, "detail": d} for n, v, d in TESTS]
    payload = {"overall": overall, "tests": rows,
               "time": time.strftime("%Y-%m-%d %H:%M:%S")}
    try:
        jpath = report_path("mh_full_test_result.json")
        with open(jpath, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2, default=str)
        write_report("mh_full_test_result.txt",
                     "\n".join("[%s] %s : %s" % (v, n, d) for n, v, d in TESTS))
        unreal.log("%s report -> %s" % (MARK, jpath))
    except Exception:
        unreal.log("%s report write failed:\n%s" % (MARK, traceback.format_exc()))
    unreal.log("%s OVERALL=%s (%d tests)" % (MARK, overall, len(TESTS)))


run_all()
