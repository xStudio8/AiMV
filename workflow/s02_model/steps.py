# -*- coding: utf-8 -*-
"""s02 角色与道具建模: C1 FBX 导入标准化 / C3 捏脸 Morph Target。"""
import json
import os
import sys

import unreal

from workflow._runner.core import step
from workflow._runner.ue_helpers import (
    CHAR_DIR, SEQ_DIR, _Holder, _char_comps, _mesh_for_skeleton,
    _seq_anim_skeleton, _use_scene_env)
from ue.report import VERDICT_PASS, VERDICT_FAIL

CHUYING_TEXTURE_DIR = os.environ.get("MV_CHUYING_TEXTURE_DIR") or \
    "/Game/Characters/BlenderMV/初音/Textures"
CHUYING_SEQ = os.environ.get("MV_CHUYING_SEQ") or \
    "/Game/MV/Sequences/最初的声音/MV_Master_Chuying"


def _assets_under(path):
    """UE 5.8 没有 EditorAssetLibrary.list_directory, 用 AssetRegistry 列资产。"""
    try:
        reg = unreal.AssetRegistryHelpers.get_asset_registry()
        return [str(a.package_name) for a in reg.get_assets_by_path(path, True)]
    except Exception:
        return []

def _seq_paths():
    return sorted(p for p in _assets_under(SEQ_DIR)
                  if p.endswith(".uasset") or "." not in p.rsplit("/", 1)[-1])

def _texture_by_name(name):
    """按名字找贴图资产 (先生产 Textures 目录, 再全 CHAR_DIR 兜底)。"""
    direct = CHUYING_TEXTURE_DIR.rstrip("/") + "/" + name
    tex = unreal.load_asset(direct)
    if tex is not None:
        return tex
    try:
        reg = unreal.AssetRegistryHelpers.get_asset_registry()
        assets = list(reg.get_assets_by_path(CHAR_DIR, True))
    except Exception:
        return None
    for a in assets:
        try:
            if str(a.asset_class) not in ("Texture2D", "MaterialInterface"):
                continue
            pkg = str(a.package_name).split(".")[0]
        except Exception:
            continue
        if pkg.rsplit("/", 1)[-1] == name:
            return unreal.load_asset(pkg)
    return None

@step("C1", "FBX 导入标准化", "模型/骨架/网格/材质/贴图 导入后的规范化检查与矫正", scene="chuying")
def c1_fbx_import(ctx):
    c = _Holder()
    def validate(c):
        sk = _assets_under(CHAR_DIR)
        actors = _char_comps(c)
        detail = []
        bad = 0
        for name, comp, mesh_path in actors:
            rec = {"actor": name, "mesh": mesh_path}
            try:
                rec["skeleton"] = comp.get_editor_property("skeletal_mesh") \
                    .get_editor_property("skeleton").get_path_name()
            except Exception as e:
                rec["skeleton"] = "ERR " + repr(e)[:80]
            try:
                mats = comp.get_editor_property("override_materials")
                rec["override_materials"] = len(mats)
            except Exception:
                rec["override_materials"] = None
            detail.append(rec)
            if not rec.get("skeleton") or str(rec.get("skeleton")).startswith("ERR"):
                bad += 1
        return VERDICT_FAIL if bad else VERDICT_PASS, {
            "assets": len(sk), "actors": detail, "bad": bad}

    def inspect(c):
        rows = []
        for name, comp, mesh_path in _char_comps(c):
            row = {"actor": name, "mesh": mesh_path}
            try:
                mats = comp.get_editor_property("override_materials")
                row["override_materials"] = [
                    m.get_path_name() if m else None for m in mats]
            except Exception:
                row["override_materials"] = None
            try:
                row["visible"] = comp.is_visible()
            except Exception:
                pass
            rows.append(row)
        return VERDICT_PASS, {"actors": rows}

    def correct(c):
        """矫正: 组件 override_materials 对齐到**网格自带的材质**。

        旧实现设 override_materials=None —— UE 5.8 直接抛 TypeError, 却仍报
        PASS (错误字符串混在 fixed 里)。现改为逐槽取网格自己的材质实例覆盖,
        并把任何失败如实报 FAIL (不假 PASS)。
        """
        aligned, errors = [], []
        for name, comp, mesh_path in _char_comps(c):
            try:
                mesh = comp.get_editor_property("skeletal_mesh")
                slots = list(mesh.get_editor_property("materials"))
            except Exception as e:
                errors.append("%s 取网格材质失败 %s" % (name, repr(e)[:60]))
                continue
            own = []
            for slot in slots:
                v = None
                for prop in ("material_interface", "material"):
                    try:
                        v = slot.get_editor_property(prop)
                        break
                    except Exception:
                        continue
                own.append(v)
            if not own:
                errors.append("%s 网格无材质槽" % name)
                continue
            try:
                cur = list(comp.get_editor_property("override_materials") or [])
            except Exception:
                cur = []
            if cur == own:
                continue
            try:
                comp.set_editor_property("override_materials", own)
                aligned.append(name)
            except Exception as e:
                errors.append("%s %s" % (name, repr(e)[:70]))
        if aligned:
            try:
                unreal.EditorLevelLibrary.save_current_level()
            except Exception:
                pass
        if errors:
            return VERDICT_FAIL, {"aligned": aligned, "errors": errors[:6]}
        return VERDICT_PASS, {"aligned_override_materials": aligned}

    def fix(c):
        """修复: 把角色组件换成**绑到目标骨架的**网格。

        旧实现把同一个 mesh 赋回去 (空操作) 却报 "rebound" —— 现改为真的
        在工程里找一个骨架 == target 的网格换上, 换不到即 FAIL。
        """
        target = c["args"].get("skeleton")
        if not target:
            # 不给参数时, 目标骨架 = Master 序列动画所绑的骨架 (权威来源)
            seq_path = c["args"].get("seq", CHUYING_SEQ)
            seq = unreal.load_asset(seq_path)
            sk = _seq_anim_skeleton(seq) if seq else None
            if sk is None:
                return VERDICT_FAIL, {
                    "error": "需要 --skeleton <SkeletonPath> "
                             "(或序列里要有可用动画以推导目标骨架)"}
            target = sk.get_path_name()
        sk = unreal.load_asset(target)
        if sk is None:
            return VERDICT_FAIL, {"error": "骨架不存在: %s" % target}
        cand = _mesh_for_skeleton(sk)
        if cand is None:
            return VERDICT_FAIL, {
                "error": "工程里没有绑定该骨架的网格, 无法换绑",
                "target_skeleton": target}
        changed, skipped, errors = [], [], []
        for name, comp, mesh_path in _char_comps(c):
            try:
                mesh = comp.get_editor_property("skeletal_mesh")
                if mesh is None:
                    skipped.append("%s (无网格)" % name)
                    continue
                if mesh.get_editor_property("skeleton") == sk:
                    skipped.append("%s (已是该骨架)" % name)
                    continue
                comp.set_editor_property("skeletal_mesh", cand)
                changed.append("%s -> %s" % (name, cand.get_path_name()))
            except Exception as e:
                errors.append("%s ERR %s" % (name, repr(e)[:80]))
        try:
            unreal.EditorLevelLibrary.save_current_level()
        except Exception:
            pass
        if errors:
            return VERDICT_FAIL, {"target_skeleton": target, "errors": errors,
                                  "rebound": changed, "unchanged": skipped}
        return VERDICT_PASS, {"target_skeleton": target,
                              "rebound": changed, "unchanged": skipped}

    c.validate = validate
    c.inspect = inspect
    c.correct = correct
    c.fix = fix
    return c

@step("C3", "捏脸 Morph Target", "面部表情资产 (Morph Target) 是否导入落地", scene="chuying")
def c3_morph(ctx):
    c = _Holder()
    def inspect(c):
        rows = []
        for name, comp, mesh_path in _char_comps(c):
            rec = {"actor": name, "mesh": mesh_path}
            try:
                sk = comp.get_editor_property("skeletal_mesh").get_editor_property("skeleton")
                rec["virtual_bones"] = len(list(sk.get_editor_property("virtual_bones")))
            except Exception as e:
                rec["virtual_bones"] = "ERR " + repr(e)[:80]
            try:
                rec["materials"] = len(comp.get_editor_property("override_materials") or [])
            except Exception:
                rec["materials"] = None
            try:
                rec["morph_targets"] = len(comp.get_editor_property("skeletal_mesh")
                                           .get_editor_property("morph_targets"))
            except Exception as e:
                rec["morph_targets"] = "ERR " + repr(e)[:60]
            rows.append(rec)
        return VERDICT_PASS, {
            "actors": rows,
            "note": "旧管线(FbxImportUI)导入不产 Morph Target; 已改由 Interchange "
                    "管线以新资产名导入 (fix_chuying_morph.py), 生产网格带 129 个"}

    def validate(c):
        """表情载体校验: 网格的 Morph Target + 动画里的 morph 曲线。

        表情不是序列级轨道, 而是 AnimSequence 内的 morph 曲线;
        网格没有 Morph Target 则曲线无处可驱 (UE 5.8 需用 Interchange
        GenericMeshPipeline(import_morph_targets=True) 重导模型, 见 fix 动作)。
        """
        seq_path = c["args"].get("seq", CHUYING_SEQ)
        seq = unreal.load_asset(seq_path)
        anim = None
        if seq:
            for b in unreal.MovieSceneSequenceExtensions.get_bindings(seq):
                for t in b.get_tracks():
                    if isinstance(t, unreal.MovieSceneSkeletalAnimationTrack):
                        for s in t.get_sections():
                            try:
                                a = s.get_editor_property("params").get_editor_property("animation")
                                if a:
                                    anim = a
                            except Exception:
                                pass
        mesh_morph = 0
        for name, comp, mesh_path in _char_comps(c):
            try:
                mesh = comp.get_editor_property("skeletal_mesh")
                mesh_morph = len(mesh.get_editor_property("morph_targets"))
                break
            except Exception:
                continue
        curves = []
        if anim:
            for ct_name in ("MORPH_TARGET_CURVE", "ATTRIBUTE_CURVE"):
                ct = getattr(unreal.AnimCurveType, ct_name, None)
                if ct is None:
                    continue
                try:
                    curves.extend(str(n) for n in
                                  unreal.AnimationLibrary.get_animation_curve_names(
                                      anim, ct))
                except Exception:
                    pass
        ok = mesh_morph > 0
        return (VERDICT_PASS if ok else VERDICT_FAIL), {
            "sequence": seq_path,
            "anim": anim.get_path_name() if anim else None,
            "mesh_morph_targets": mesh_morph,
            "anim_curve_count": len(curves),
            "anim_curve_sample": curves[:8],
            "note": ("网格已带 %d 个 Morph Target (捏脸可用); 面部动画为骨骼驱动, "
                     "故 morph 曲线数 0 属正常" % mesh_morph) if ok else
                    ("网格无 Morph Target => 捏脸不可用; 用 fix 动作 "
                     "(fix_chuying_morph.py) 以 Interchange 管线**新资产名**重导"
                     "(覆写旧资产会静默丢 morph)")}

    def correct(c):
        """校正: 回接当前角色网格材质槽的 DiffuseColorMap。

        全新导入会新建同名材质实例并默认指向 skin-edit (角色变粉白剪影);
        这里按 material_texture_map.json 把颜色贴图接回 (幂等, 不重导模型)。
        """
        map_path = c["args"].get("mat-map") or os.path.join(
            c["root"], "Assets", "mv", "pro", "lib", "char", "SourMiku",
            "material_texture_map.json")
        if not os.path.isfile(map_path):
            return VERDICT_FAIL, {"error": "缺 material_texture_map.json: %s" % map_path}
        with open(map_path, "r", encoding="utf-8") as f:
            mp = json.load(f)
        want = {}
        for mi in mp.get("materials", []):
            imgs = mi.get("images") or []
            color = [x for x in imgs if not any(
                k in x.lower() for k in ("normal", "height"))] or imgs
            if color:
                want[mi["name"]] = color[0]
        fixed, missing = [], []
        for name, comp, mesh_path in _char_comps(c):
            try:
                mesh = comp.get_editor_property("skeletal_mesh")
                slots = list(mesh.get_editor_property("materials"))
            except Exception:
                continue
            for slot in slots:
                inst = None
                for prop in ("material_interface", "material"):
                    try:
                        inst = slot.get_editor_property(prop)
                        break
                    except Exception:
                        continue
                if not isinstance(inst, unreal.MaterialInstanceConstant):
                    continue
                slot_name = str(inst.get_path_name()).split("/")[-1].split(".")[0]
                if slot_name not in want:
                    continue
                stem = os.path.splitext(want[slot_name])[0]
                tex_name = "".join(ch if (ch.isalnum() or ch in "_-") else "_"
                                   for ch in stem).strip("_")
                tex = _texture_by_name(tex_name)
                if tex is None:
                    missing.append("%s(贴图%s)" % (slot_name, tex_name))
                    continue
                try:
                    unreal.MaterialEditingLibrary.set_material_instance_texture_parameter_value(
                        inst, "DiffuseColorMap", tex)
                    got = unreal.MaterialEditingLibrary.get_material_instance_texture_parameter_value(
                        inst, "DiffuseColorMap")
                    if got is None:
                        missing.append("%s(回接为空)" % slot_name)
                    else:
                        fixed.append(slot_name)
                except Exception as e:
                    missing.append("%s(%r)" % (slot_name, repr(e)[:50]))
        if missing:
            return VERDICT_FAIL, {"fixed": len(fixed), "missing": missing[:8]}
        return VERDICT_PASS, {"fixed_materials": len(fixed),
                              "note": "DiffuseColorMap 已回接 (粉白剪影修复)"}

    def fix(c):
        """修复: 用 Interchange 管线重导入模型 FBX, 让 Morph Target 落地。

        同进程内联调用 (不嵌套拉起 UE 进程); 是否真的替换生产资产由
        CHUYING_MORPH_APPLY=1 决定 (默认只校验)。
        """
        chuying_dir = os.path.join(c["setup"], "workflow", "s02_model",
                                   "adapters", "chuying")
        if chuying_dir not in sys.path:
            sys.path.insert(0, chuying_dir)
        _use_scene_env(c)
        try:
            import fix_chuying_morph as fcm
        except Exception as e:
            return VERDICT_FAIL, {"error": "无法导入 fix_chuying_morph: %r" % e}
        summary = fcm.run()
        return (VERDICT_PASS if summary.get("ok") else VERDICT_FAIL), {
            "apply": os.environ.get("CHUYING_MORPH_APPLY") == "1",
            "fails": summary.get("fails", [])[:6],
            "log_tail": (summary.get("log") or "")[-900:]}

    c.validate = validate
    c.inspect = inspect
    c.correct = correct
    c.fix = fix
    return c
