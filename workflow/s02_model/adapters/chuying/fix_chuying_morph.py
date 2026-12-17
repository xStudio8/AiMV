# -*- coding: utf-8 -*-
"""修复: 让 SourMiku 的捏脸 Morph Target 落地到 UE 资产 (UE 5.8)。

背景 (2026-11-13 实测):
  1. UE 5.8 的 FbxImportUI **没有** import_morph_targets 属性 (开关在
     InterchangeGenericMeshPipeline), 故旧管线导入的网格 0 个 Morph Target;
  2. **morph target 只在全新导入时创建** —— 覆写一个"已存在"的资产会被静默丢弃
     (实测: 旧管线导入 -> 0; 同路径 Interchange 覆写 -> 0; 同目录换新资产名
     Interchange 导入 -> 129)。生产网格是旧管线导入的, 所以原地替换永远出不来;
  3. 面部动画是**骨骼驱动** (DEF-Face / DEF-Eye_R / DEF-Eye_L 骨轨), 不是 morph 曲线;
     135 个 shape key 属静态捏脸变形, 故"动画 morph 曲线数 = 0"是正常值。

流程 (先比对, 不一致即 FAIL 不动生产引用):
  1. 临时目录全新导入 (Interchange, 开 morph) -> 比对材质槽名序列 / 骨数;
  2. 全新导入到目标目录, 用**新资产名** (SourMiku_Model_Morph / ..._Morph);
  3. 舞蹈动画按新资产名重导并绑定新骨架;
  4. 按 material_texture_map.json 回接 18 个材质的 DiffuseColorMap;
  5. 迁移引用: 关卡角色组件 -> 新网格, Master 序列动画轨 -> 新动画;
  6. 校验并落报告。

用法:
  UnrealEditor-Cmd.exe <proj> -run=pythonscript ^
    -script=Scripts/MV/workflow/s02_model/adapters/chuying/fix_chuying_morph.py -nullrhi -unattended -nopause
环境变量:
  CHUYING_MORPH_APPLY=1  真正迁移引用 (默认只校验, 不动生产)
  MV_MORPH_DIR=<目录>    morph 版资产落点 (默认 /Game/Characters/BlenderMV/初音/Morph)
  CHUYING_MORPH_MAP=<关卡> 需要迁移引用的关卡 (默认 /Game/MV/Maps/MV_Stage_Chuying)
报告: Saved/MV/Log/<YYYYMMDD>/ChuyingMorph_result.txt
"""
import json
import os
import sys
import time

import unreal

_HERE = os.path.dirname(os.path.abspath(__file__))
_SETUP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(_HERE))))
_ROOT = os.path.dirname(_SETUP)
if _SETUP not in sys.path:
    sys.path.insert(0, _SETUP)
from mv_log import report_path  # noqa: E402
from mv_paths import scene  # noqa: E402

SRC_DIR = os.path.join(_ROOT, "Assets", "mv", "pro", "lib", "char", "SourMiku")
FBX = os.path.join(SRC_DIR, "SourMiku_Model.fbx")
ANIM_FBX = os.path.join(SRC_DIR, "SourMiku_Dance_0060-5516.fbx")
MAT_MAP = os.path.join(SRC_DIR, "material_texture_map.json")

PROD_DIR = "/Game/Characters/BlenderMV/初音"
PROD_MESH = PROD_DIR + "/SourMiku_Model"
PROD_ANIM = PROD_DIR + "/Animations/SourMiku_Dance_0060-5516"
PROD_TEX_DIR = PROD_DIR + "/Textures"
TMP_DIR = "/Game/MV/_MorphTest"

# morph 版资产: 必须用新名字 —— 覆写旧资产会丢 morph (见文件头第 2 条)
MORPH_DIR = os.environ.get("MV_MORPH_DIR") or (PROD_DIR + "/Morph")
MESH_NAME = "SourMiku_Model_Morph"
ANIM_NAME = "SourMiku_Dance_0060-5516_Morph"
MAP_PATH = (os.environ.get("CHUYING_MORPH_MAP")
            or os.environ.get("CHUYING_MAP")
            or scene("chuying"))

APPLY = os.environ.get("CHUYING_MORPH_APPLY") == "1"

LINES = []
FAILS = []
T0 = time.time()


def log(msg):
    LINES.append(str(msg))
    unreal.log("[MORPHFIX] %s" % msg)


def fail(msg):
    FAILS.append(msg)
    log("FAIL: %s" % msg)


def ok(msg):
    log("OK: %s" % msg)


def mesh_facts(path):
    m = unreal.load_asset(path)
    if m is None:
        return None
    rec = {"path": path}
    try:
        rec["morph"] = len(m.get_editor_property("morph_targets"))
    except Exception:
        pass
    try:
        rec["skeleton"] = m.get_editor_property("skeleton").get_path_name()
    except Exception:
        pass
    try:
        slots = []
        for x in m.get_editor_property("materials"):
            for prop in ("material_interface", "material"):
                try:
                    v = x.get_editor_property(prop)
                    path = v.get_path_name() if v is not None else ""
                    slots.append(path.split("/")[-1].split(".")[0])
                    break
                except Exception:
                    continue
        rec["slots"] = slots
    except Exception:
        rec["slots"] = []
    try:
        sk = m.get_editor_property("skeleton")
        rec["bones"] = len(list(sk.get_editor_property("bone_tree")))
    except Exception:
        pass
    return rec


def morph_curves(anim):
    """动画里的 morph 曲线名。

    UE 5.8 的 unreal.AnimCurveType 传入 AnimationLibrary 会被拒 ("Failed to
    convert parameter 'curve_type'"), 故此处只作信息性尝试, 失败即空列表。
    """
    names = []
    for ct_name in ("MORPH_TARGET_CURVE", "ATTRIBUTE_CURVE"):
        ct = getattr(unreal.AnimCurveType, ct_name, None)
        if ct is None:
            continue
        try:
            got = unreal.AnimationLibrary.get_animation_curve_names(anim, ct)
        except Exception:
            continue
        names.extend(str(n) for n in got)
    return names


def _sanitize(name):
    stem = os.path.splitext(name)[0]
    return "".join(ch if (ch.isalnum() or ch in "_-") else "_"
                   for ch in stem).strip("_") or "Texture"


def restore_materials(dest_dir):
    """回接 18 个材质的 DiffuseColorMap。

    全新导入会新建同名材质实例 (默认指向 skin-edit), 不回接角色就是粉白剪影。
    贴图取自生产 Textures 目录 (唯一来源), MIC 写到目标目录。
    """
    if not os.path.isfile(MAT_MAP):
        return 0, ["缺 material_texture_map.json"]
    with open(MAT_MAP, "r", encoding="utf-8") as f:
        m = json.load(f)
    fixed, problems = 0, []
    for mi in m.get("materials", []):
        imgs = mi.get("images") or []
        color = [x for x in imgs if not any(
            k in x.lower() for k in ("normal", "height"))] or imgs
        if not color:
            continue                      # 该材质本就没有颜色贴图 (SourMiku-Red_Light)
        tex = unreal.load_asset("%s/%s" % (PROD_TEX_DIR, _sanitize(color[0])))
        if tex is None:
            problems.append("贴图缺失 %s" % color[0])
            continue
        inst = unreal.load_asset("%s/%s" % (dest_dir, mi["name"]))
        if not isinstance(inst, unreal.MaterialInstanceConstant):
            problems.append("非材质实例 %s" % mi["name"])
            continue
        try:
            unreal.MaterialEditingLibrary.set_material_instance_texture_parameter_value(
                inst, "DiffuseColorMap", tex)
            try:
                unreal.MaterialEditingLibrary.set_material_instance_vector_parameter_value(
                    inst, "AmbientColor", unreal.LinearColor(0.0, 0.0, 0.0, 1.0))
            except Exception:
                pass
            got = unreal.MaterialEditingLibrary.get_material_instance_texture_parameter_value(
                inst, "DiffuseColorMap")
            if got is None:
                problems.append("回接后仍为空 %s" % mi["name"])
            else:
                fixed += 1
        except Exception as e:
            problems.append("%s %r" % (mi["name"], repr(e)[:60]))
    return fixed, problems


def import_model(dest_path, dest_name):
    """全新导入模型 FBX (Interchange 管线, 开 morph target)。"""
    unreal.EditorAssetLibrary.make_directory(dest_path)
    task = unreal.AssetImportTask()
    task.filename = FBX
    task.destination_path = dest_path
    task.destination_name = dest_name
    task.automated = True
    task.replace_existing = True
    task.save = True          # 不落盘则命令退出即丢 (实测 apply_dir=[])
    pl = unreal.InterchangeGenericMeshPipeline()
    pl.set_editor_property("import_morph_targets", True)
    # 默认 0.015 会裁掉 6 个微小表情 (实测 129/135), 阈值取 0 拿全
    pl.set_editor_property("morph_threshold_position", 0.0)
    pl.set_editor_property("import_skeletal_meshes", True)
    pl.set_editor_property("import_static_meshes", False)
    task.options = pl
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    return unreal.load_asset("%s/%s" % (dest_path, dest_name))


def import_anim(dest_dir, skel, dest_name):
    """导入舞蹈 FBX 并绑定指定骨架 (产出单条命名资产)。"""
    unreal.EditorAssetLibrary.make_directory(dest_dir + "/Animations")
    task = unreal.AssetImportTask()
    task.filename = ANIM_FBX
    task.destination_path = dest_dir + "/Animations"
    task.destination_name = dest_name
    task.automated = True
    task.replace_existing = True
    task.save = True
    ui = unreal.FbxImportUI()
    for k, v in (("import_mesh", False), ("import_animations", True),
                 ("import_materials", False), ("import_textures", False),
                 ("automated_import_should_detect_type", False)):
        try:
            ui.set_editor_property(k, v)
        except Exception:
            pass
    # UE 5.8 的枚举真名是 FBXIT_ANIMATION (没有 FBXImportType.ANIM);
    # 设不上会回退成逐 take 导入, 产出 Body.uasset/Face.uasset 而非命名资产
    mt = next((n for n in dir(unreal.FBXImportType) if "ANIM" in n.upper()), None)
    if mt:
        try:
            ui.set_editor_property("mesh_type_to_import",
                                    getattr(unreal.FBXImportType, mt))
        except Exception as e:
            log("WARN: mesh_type_to_import 设定失败: %r" % e)
    if skel is not None:
        try:
            ui.set_editor_property("skeleton", skel)
        except Exception as e:
            log("WARN: 指定 skeleton 失败: %r" % e)
    task.options = ui
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    unreal.SystemLibrary.collect_garbage()
    return unreal.load_asset("%s/Animations/%s" % (dest_dir, dest_name))


def _iter_sequence_assets():
    try:
        reg = unreal.AssetRegistryHelpers.get_asset_registry()
        assets = list(reg.get_assets_by_path("/Game/MV/Sequences", True))
    except Exception as e:
        log("WARN: 序列枚举失败: %r" % e)
        return
    for seq in assets:
        pkg = None
        for attr in ("package_name", "object_path", "package_full_path"):
            try:
                pkg = str(getattr(seq, attr))
                if pkg:
                    break
            except Exception:
                continue
        if not pkg:
            continue
        pkg = pkg.split(".")[0]
        s_obj = unreal.load_asset(pkg)
        if s_obj is not None:
            yield pkg, s_obj


def rebind_sequence_anim(old_anim_path, new_anim_path):
    """把 Master 序列里的骨骼动画轨从旧动画改指新动画。"""
    new_anim = unreal.load_asset(new_anim_path)
    if new_anim is None:
        return {"rebound": 0, "error": "新动画不存在: %s" % new_anim_path}
    total, seqs = 0, []
    for pkg, s_obj in _iter_sequence_assets():
        hit = 0
        for b in unreal.MovieSceneSequenceExtensions.get_bindings(s_obj):
            for t in b.get_tracks():
                if not isinstance(t, unreal.MovieSceneSkeletalAnimationTrack):
                    continue
                for sec in t.get_sections():
                    try:
                        params = sec.get_editor_property("params")
                        cur = params.get_editor_property("animation")
                    except Exception:
                        continue
                    if cur is None:
                        continue
                    if str(cur.get_path_name()).split(".")[0] == old_anim_path:
                        params.set_editor_property("animation", new_anim)
                        hit += 1
        if hit:
            try:
                unreal.EditorAssetLibrary.save_asset(pkg, only_if_is_dirty=False)
            except Exception as e:
                log("WARN: 序列保存失败 %s: %r" % (pkg, e))
            seqs.append(pkg)
            total += hit
    return {"rebound": total, "sequences": seqs}


def swap_actor_mesh(new_mesh, old_mesh_path):
    """把关卡里指向旧网格的角色组件改指新网格 (保留 override_materials)。"""
    try:
        unreal.EditorLevelLibrary.load_level(MAP_PATH)
    except Exception as e:
        log("WARN: 关卡加载失败 %s: %r" % (MAP_PATH, e))
    world = None
    try:
        world = unreal.EditorLevelLibrary.get_editor_world()
    except Exception:
        pass
    if world is None:
        return {"swapped": 0, "error": "拿不到世界"}
    swapped = []
    for actor in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor):
        for comp in actor.get_components_by_class(unreal.SkeletalMeshComponent):
            try:
                cur = comp.get_editor_property("skeletal_mesh")
                cur_path = str(cur.get_path_name()).split(".")[0] if cur else ""
            except Exception:
                continue
            if cur_path != old_mesh_path:
                continue
            try:
                comp.set_editor_property("skeletal_mesh", new_mesh)
                swapped.append(actor.get_name())
            except Exception as e:
                log("WARN: 换网格失败 %s: %r" % (actor.get_name(), e))
    if swapped:
        try:
            unreal.EditorLevelLibrary.save_current_level()
        except Exception as e:
            log("WARN: 关卡保存失败: %r" % e)
    return {"swapped": len(swapped), "actors": swapped}


def main():
    log("=" * 64)
    if not os.path.isfile(FBX):
        raise RuntimeError("缺少 FBX: %s" % FBX)
    prod = mesh_facts(PROD_MESH)
    if not prod:
        raise RuntimeError("生产网格不存在: %s" % PROD_MESH)
    log("生产网格: morph=%s skeleton=%s bones=%s slots=%d" %
        (prod.get("morph"), prod.get("skeleton"), prod.get("bones"),
         len(prod.get("slots") or [])))
    log("morph 版资产落点: %s (新名字, 因为覆写旧资产会丢 morph)" % MORPH_DIR)

    # 1) 临时目录全新导入 -> 比对 (材质槽名序列 / 骨数 / 骨架)
    tmp_mesh = import_model(TMP_DIR, "SourMiku_Model_MorphCmp")
    tmp = mesh_facts(TMP_DIR + "/SourMiku_Model_MorphCmp")
    if not tmp:
        raise RuntimeError("临时导入失败")
    log("临时网格: morph=%s skeleton=%s bones=%s slots=%d" %
        (tmp.get("morph"), tmp.get("skeleton"), tmp.get("bones"),
         len(tmp.get("slots") or [])))

    problems = []
    if tmp.get("slots") != prod.get("slots"):
        problems.append("材质槽序列不一致")
        for a, b in zip(prod.get("slots") or [], tmp.get("slots") or []):
            if a != b:
                problems.append("  prod=%s tmp=%s" % (a, b))
    if prod.get("bones") != tmp.get("bones"):
        problems.append("骨骼数不一致 prod=%s tmp=%s" %
                        (prod.get("bones"), tmp.get("bones")))
    if not tmp.get("morph"):
        problems.append("临时导入仍无 Morph Target")
    if problems:
        fail("比对不通过, 不动生产引用: %s" % "; ".join(problems[:8]))
        return
    ok("全新导入比对一致 (材质槽 %d / 骨骼 %s / morph %s)" %
       (len(tmp.get("slots") or []), tmp.get("bones"), tmp.get("morph")))
    if not APPLY:
        log("未设 CHUYING_MORPH_APPLY=1 —— 只校验, 不迁移生产引用")
        ok("校验完成: Interchange 管线全新导入可产出 %s 个 Morph Target "
           "(Blender 侧 135)" % tmp.get("morph"))
        return

    # 2) 全新导入到目标目录 (新资产名 -> morph 才会生成)
    new_mesh = import_model(MORPH_DIR, MESH_NAME)
    new = mesh_facts(MORPH_DIR + "/" + MESH_NAME)
    if not new:
        raise RuntimeError("morph 版网格导入失败")
    log("morph 版网格: %s morph=%s skeleton=%s slots=%d" %
        (new.get("path"), new.get("morph"), new.get("skeleton"),
         len(new.get("slots") or [])))
    if not new.get("morph"):
        fail("morph 版网格仍无 Morph Target (新资产名导入应产生)")
        return
    if new.get("slots") != prod.get("slots"):
        fail("morph 版网格材质槽序列与生产不一致")
        return
    if new.get("bones") != prod.get("bones"):
        fail("morph 版网格骨骼数与生产不一致")
        return
    ok("Morph Target 落地: %d 个 (新资产名 %s)" % (new["morph"], MESH_NAME))

    # 3) 动画按新骨架重导 (新资产名)
    skel = new_mesh.get_editor_property("skeleton")
    new_anim_path = MORPH_DIR + "/Animations/" + ANIM_NAME
    if skel is not None and os.path.isfile(ANIM_FBX):
        anim = import_anim(MORPH_DIR, skel, ANIM_NAME)
        if anim is None:
            fail("舞蹈动画重导后资产不存在: %s" % new_anim_path)
        else:
            ok("舞蹈动画已按新骨架重导: %s" % new_anim_path)
    else:
        fail("没有新骨架或缺舞蹈 FBX, 动画未重导")

    # 4) 材质回接
    fixed, mprob = restore_materials(MORPH_DIR)
    log("材质回接: %d 个 DiffuseColorMap 接回" % fixed)
    for p_ in mprob[:8]:
        fail("材质回接问题: %s" % p_)

    # 5) 迁移引用
    rb = rebind_sequence_anim(PROD_ANIM, new_anim_path)
    if rb.get("rebound"):
        ok("序列动画轨已改指新动画: %d 处 (%s)" %
           (rb["rebound"], ", ".join(rb.get("sequences") or [])[:120]))
    else:
        log("序列里没有指向旧动画 %s 的轨" % PROD_ANIM)
    sw = swap_actor_mesh(new_mesh, PROD_MESH)
    if sw.get("swapped"):
        ok("角色组件已改指新网格: %s" % ", ".join(sw.get("actors") or [])[:120])
    else:
        log("关卡里没有指向旧网格 %s 的角色组件" % PROD_MESH)

    # 6) 校验
    try:
        anim = unreal.load_asset(new_anim_path)
        if anim is None:
            fail("动画资产不存在: %s" % new_anim_path)
        else:
            a_skel = anim.get_editor_property("skeleton").get_path_name()
            if a_skel != new.get("skeleton"):
                fail("动画与网格骨架不一致 (anim=%s mesh=%s)" % (a_skel, new.get("skeleton")))
            else:
                ok("动画与网格骨架一致: %s" % a_skel)
            mc = morph_curves(anim)
            log("动画 morph 曲线数: %d (面部为骨骼驱动, 0 属正常)" % len(mc))
    except Exception as e:
        fail("动画校验异常: %r" % e)
    log("旧资产保留 (未删): 网格 %s / 动画 %s" % (PROD_MESH, PROD_ANIM))


def run():
    """执行校验/替换并返回摘要 (供同进程调用方使用)。"""
    global T0
    T0 = time.time()
    LINES[:] = []
    FAILS[:] = []
    try:
        main()
    except Exception as e:
        import traceback
        fail("FATAL: %r" % e)
        LINES.append(traceback.format_exc())
    return {"ok": not FAILS, "fails": list(FAILS),
            "log": "\n".join(LINES)}


def cli():
    run()
    log("-" * 64)
    log("TOTAL=%s FAIL=%d elapsed=%.1fs" %
        ("PASS" if not FAILS else "FAIL", len(FAILS), time.time() - T0))
    for f in FAILS:
        log("  - %s" % f)
    out = report_path("ChuyingMorph_result.txt")
    with open(out, "w", encoding="utf-8") as fp:
        fp.write("\n".join(LINES) + "\n")
    unreal.log("[MORPHFIX] report -> %s" % out)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(cli())
