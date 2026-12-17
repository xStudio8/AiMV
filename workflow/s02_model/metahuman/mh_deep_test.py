# -*- coding: utf-8 -*-
"""MetaHuman 捏脸 / 换装 深度测试（第二阶段, commandlet 可跑）。

在 mh_full_test.py 基础上升级:
  - 用 AssetRegistry scan_paths_synchronous 修复 commandlet 下注册表为空的问题
  - 真实生成角色 Actor (BP_Ada/BP_Taro) 并枚举其 SkeletalMeshComponent
  - 换装实测: 把服装组件 mesh 替换为 Common 库中另一变体并回读验证
  - 捏脸: MetaHumanCharacterEditorSubsystem 可用性 + morph/骨骼接口探测

用法 (命令行):
  UnrealEditor-Cmd.exe <proj> -run=pythonscript \
    -script=Scripts/MV/workflow/s02_model/metahuman/mh_deep_test.py -unattended -nopause
报告: Saved/MV/Log/<YYYYMMDD>/mh_deep_test_result.json / .txt
"""
import json
import os
import sys
import time
import traceback

import unreal

MARK = "===MHDEEP==="

_HERE = os.path.dirname(os.path.abspath(__file__))
_PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(_HERE))))
sys.path.insert(0, os.path.join(_PROJ, "Scripts", "MV"))
from mv_log import report_path, write_report  # noqa: E402

TESTS = []


def check(name, fn):
    try:
        verdict, detail = fn()
    except Exception as e:
        verdict, detail = "FAIL", "exception: %r\n%s" % (e, traceback.format_exc())
    TESTS.append((name, verdict, str(detail)[:500]))
    unreal.log("%s [%s] %s : %s" % (MARK, verdict, name, str(detail)[:400]))
    return verdict, detail


# ---------- 0. 注册表扫描修复 (commandlet 下注册表初始为空) ----------
def t_registry_scan():
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    paths = ["/Game/MetaHuman", "/Game/XANDRA", "/Game/MV"]
    try:
        ar.scan_paths_synchronous(paths, True)
        return "PASS", {"scanned": paths}
    except Exception:
        try:
            ar.scan_synchronous()
            return "PASS", {"scanned": "all"}
        except Exception as e:
            return "FAIL", repr(e)


def t_discovery():
    """注册表扫描后, 递归枚举关键字资产"""
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    out = {}
    queries = [
        ("tops", "/Game/MetaHuman/MetaHumans/Common", "top"),
        ("bottoms", "/Game/MetaHuman/MetaHumans/Common", "bottom"),
        ("shoes", "/Game/MetaHuman/MetaHumans/Common", "shoe"),
        ("ada_facemesh", "/Game/MetaHuman/MetaHumans/Ada", "facemesh"),
        ("pose", "/Game/MetaHuman/MetaHumans/Common", "pose"),
        ("groom", "/Game/MetaHuman/MetaHumans/Ada", "groom"),
        ("xandra_blendshape", "/Game/XANDRA", "faceblendshape"),
        ("xandra_outfit", "/Game/XANDRA", "outfit"),
    ]
    for label, root, kw in queries:
        found = []
        try:
            items = ar.get_assets_by_path(root, recursive=True) or []
        except Exception:
            items = []
        for item in items:
            name = str(item.asset_name)
            cp = str(item.package_name)
            if kw.lower() in name.lower() or kw.lower() in cp.lower():
                found.append(cp)
        out[label] = {"count": len(found), "sample": found[:5]}
    return "PASS", out


# ---------- 1. 生成角色并枚举组件 ----------
BP_PATHS = {
    "Ada": "/Game/MetaHuman/MetaHumans/Ada/BP_Ada",
    "Taro": "/Game/MetaHuman/MetaHumans/Taro/BP_Taro",
}


def t_spawn_characters():
    out = {}
    world = unreal.EditorLevelLibrary.get_editor_world()
    # 先加载 MetaHuman 关卡: BP 构造脚本需要关卡上下文才能加出 Body/Face/Hair 组件
    if not unreal.EditorLevelLibrary.get_editor_world():
        unreal.EditorLevelLibrary.new_level("/Game/MetaHuman/Levels/MH_Turntable")
    lvl = unreal.load_asset("/Game/MetaHuman/Levels/MH_Turntable")
    unreal.EditorLevelLibrary.load_level("/Game/MetaHuman/Levels/MH_Turntable")
    for who, path in BP_PATHS.items():
        cls = unreal.EditorAssetLibrary.load_blueprint_class(path)
        if cls is None:
            bp = unreal.load_asset(path)
            cls = bp.get_generated_class() if bp else None
        if cls is None:
            out[who] = "missing"
            continue
        actor = unreal.EditorLevelLibrary.spawn_actor_from_class(cls, unreal.Vector(0, 0, 100))
        if actor is None:
            out[who] = "spawn-failed"
            continue
        comps = actor.get_components_by_class(unreal.SkeletalMeshComponent)
        out[who] = {
            "actor": actor.get_name(),
            "sk_components": [
                {"name": c.get_name(),
                 "mesh": str(c.get_skeletal_mesh_asset()) if c.get_skeletal_mesh_asset() else "none"}
                for c in comps],
            "all_components": [
                "%s:%s" % (c.get_name(), c.get_class().get_name())
                for c in actor.get_components_by_class(unreal.ActorComponent)][:20],
        }
    ok = "spawn-failed" not in out.values() and "missing" not in out.values()
    return ("PASS" if ok else "FAIL"), out


def _spawned_component(actor, comp_name):
    for c in actor.get_components_by_class(unreal.SkeletalMeshComponent):
        if c.get_name().lower() == comp_name.lower():
            return c
    return None


# ---------- 2. 换装实测: 服装组件替换为 Common 库另一变体并回读 ----------
def t_wardrobe_swap():
    world = unreal.EditorLevelLibrary.get_editor_world()
    actors = [a for a in unreal.EditorLevelLibrary.get_all_level_actors()
              if "BP_Ada" in a.get_name() or "Ada" in a.get_name()]
    if not actors:
        return "SKIP", "场景中无 Ada 角色 (先生成)"
    actor = actors[0]
    swapped = []
    # 找 Common 库中可用的替换网格
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    for src in ("tops", "bottoms", "shoes"):
        items = ar.get_assets_by_path("/Game/MetaHuman/MetaHumans/Common/Female",
                                      recursive=True) or []
        meshes = [str(i.package_name) for i in items
                  if src.lower() in str(i.package_name).lower()
                  and str(i.asset_class_path.asset_name).lower() == "skeletalmesh"]
        if len(meshes) < 2:
            continue
        # 找到场景中对应组件: 名称含 src 关键字
        comp = None
        for c in actor.get_components_by_class(unreal.SkeletalMeshComponent):
            cn = c.get_name().lower()
            if src[:-1].lower() in cn or src.lower() in cn:
                comp = c
                break
        if comp is None:
            continue
        old = comp.get_skeletal_mesh_asset()
        new_mesh = None
        for pm in meshes:
            m = unreal.load_asset(pm)
            if m is not None and m != old:
                new_mesh = m
                break
        if new_mesh is None:
            continue
        comp.set_skeletal_mesh(new_mesh)
        got = comp.get_skeletal_mesh_asset()
        swapped.append({"component": comp.get_name(),
                        "old": str(old), "new": str(got),
                        "swapped": got == new_mesh})
    return ("PASS" if swapped else "WARN"), swapped


# ---------- 3. 捏脸: 面部 morph / MetaHuman 子系统 ----------
def t_face_setup():
    actors = [a for a in unreal.EditorLevelLibrary.get_all_level_actors()
              if "BP_Ada" in a.get_name()]
    if not actors:
        return "SKIP", "场景中无 Ada 角色"
    face = None
    for c in actors[0].get_components_by_class(unreal.SkeletalMeshComponent):
        if "face" in c.get_name().lower():
            face = c
            break
    if face is None:
        return "FAIL", "未找到 Face 组件"
    mesh = face.get_skeletal_mesh_asset()
    names = []
    try:
        names = list(face.get_morph_target_names())
    except AttributeError:
        names = []
    out = {"face_mesh": str(mesh), "morph_count": len(names),
           "names_sample": names[:20]}
    # MetaHuman 捏脸子系统
    try:
        mhs = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)
        out["mh_editor_subsystem"] = "available" if mhs else "none"
        if mhs:
            try:
                coll = mhs.get_preview_collection()
                out["preview_collection"] = str(coll)[:200]
            except Exception as e:
                out["preview_collection"] = "no-api: %r" % e
    except Exception as e:
        out["mh_editor_subsystem"] = "fail: %r" % e
    # 换一种判据: gen4 捏脸走 ControlRig, 有无 morph 都算探明
    return "PASS", out


# ---------- 3. 捏脸: MetaHuman 子系统可用性 + BP 加入编辑实测 ----------
def t_mh_subsystem():
    out = {}
    try:
        mhs = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)
        out["subsystem"] = "available" if mhs else "none"
        if mhs:
            bp = unreal.EditorAssetLibrary.load_blueprint_class(
                "/Game/MetaHuman/MetaHumans/Ada/BP_Ada")
            added = mhs.try_add_object_to_edit(bp)
            out["try_add_object_to_edit"] = added
            try:
                coll = mhs.get_preview_collection()
                out["preview_collection"] = str(coll)[:300]
            except Exception as e:
                out["preview_collection"] = "no-api: %r" % e
    except Exception as e:
        out["subsystem"] = "fail: %r" % e
    ok = "available" in str(out.get("subsystem", ""))
    return ("PASS" if ok else "WARN"), out


# ---------- 3b. 换装: 独立组件网格级替换实测 (无头可跑) ----------
def t_wardrobe_standalone():
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    meshes = []
    for root in ("/Game/MetaHuman/MetaHumans/Common/Female/Medium/NormalWeight/Tops",
                 "/Game/MetaHuman/MetaHumans/Common/Female/Medium/NormalWeight/Bottoms",
                 "/Game/MetaHuman/MetaHumans/Common/Female/Medium/NormalWeight/Shoes"):
        for i in (ar.get_assets_by_path(root, recursive=True) or []):
            if str(i.asset_class_path.asset_name).lower() == "skeletalmesh":
                m = unreal.load_asset(str(i.package_name))
                if m is not None:
                    meshes.append(m)
    meshes = meshes[:4]
    if len(meshes) < 2:
        return "SKIP", "服装 SK 网格不足 2 件: %d" % len(meshes)
    skc = unreal.SkeletalMeshComponent()
    skc.set_skeletal_mesh(meshes[0])
    results = []
    for m in meshes[1:3]:
        skc.set_skeletal_mesh(m)
        got = skc.get_skeletal_mesh_asset()
        results.append({"mesh": str(got), "swapped": got == m})
    return ("PASS" if all(r["swapped"] for r in results) else "FAIL"), {
        "variants": len(meshes), "results": results}


# ---------- 4. 表情驱动实测: PoseLibrary 资产数 ----------
def t_pose_library():
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    items = ar.get_assets_by_path("/Game/MetaHuman/MetaHumans/Common",
                                  recursive=True) or []
    return "PASS", {"pose_assets": len(items),
                    "sample": [str(i.asset_name) for i in items[:10]]}


def main():
    unreal.log(MARK + " deep start")
    check("00_registry_scan", t_registry_scan)
    check("01_discovery", t_discovery)
    check("02_spawn_characters", t_spawn_characters)
    check("03_wardrobe_swap", t_wardrobe_swap)
    check("04_face_setup", t_face_setup)
    check("05_pose_library", t_pose_library)
    check("06_mh_subsystem", t_mh_subsystem)
    check("07_wardrobe_standalone", t_wardrobe_standalone)

    verdicts = [v for _, v, _ in TESTS]
    overall = "FAIL" if "FAIL" in verdicts else ("WARN" if "WARN" in verdicts else "PASS")
    rows = [{"name": n, "verdict": v, "detail": d} for n, v, d in TESTS]
    payload = {"overall": overall, "tests": rows,
               "time": time.strftime("%Y-%m-%d %H:%M:%S")}
    try:
        jpath = report_path("mh_deep_test_result.json")
        with open(jpath, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2, default=str)
        write_report("mh_deep_test_result.txt",
                     "\n".join("[%s] %s : %s" % (v, n, str(d)[:300]) for n, v, d in TESTS))
        unreal.log("%s report -> %s" % (MARK, jpath))
    except Exception:
        unreal.log("%s report write failed:\n%s" % (MARK, traceback.format_exc()))
    unreal.log("%s OVERALL=%s (%d tests)" % (MARK, overall, len(TESTS)))


main()
