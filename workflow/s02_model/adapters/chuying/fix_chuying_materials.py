# -*- coding: utf-8 -*-
"""修 SourMiku_Model 的渲染材质: 用自建 PBR 贴图材质覆盖 Interchange Phong 实例。

根因 (2026-11-06 实测):
  1) FBX 经 UE 5.8 Interchange 导入后, 18 个 root 材质实例的 parent 是
     /InterchangeAssets/Materials/FBXLegacyPhongSurfaceMaterial。
     该 Phong 父材质不是 Blender 的 MikuMikuToon 节点树, BaseColor 链路
     不输出贴图颜色 -> 命令行渲染出来是纯白剪影 (Blender 同帧是青发/白裙/粉眼)。
  2) 用户开着的 UE 编辑器 GUI 会独占锁定 SourMiku_Model.uasset 和这 18 个
     root 材质实例。commandlet 里 SavePackage 因此全部静默失败:
         LogFileManager: MoveFile ... (Error Code 32)
         LogSavePackage: Error saving ... / EditorErrors: 保存...时出现错误
     save_loaded_asset / save_asset 都返回 False。所以「改 mesh 材质槽」和
     「reparent root 实例」这两条最直接的修法在当前状态下都写不进磁盘 ——
     之前误以为是 Python API 不持久化, 实际是文件共享冲突。
  3) 组件覆盖虽然生效, -game / MRQ 下材质缺 bUsedWithSkeletalMesh
     usage flag 会被引擎换成 DefaultMaterial, 画面仍是白色:
         LogMaterial: Warning: Material ... missing usage flag SkeletalMesh!
         Default Material will be used in game.
     必须给基础材质设 used_with_skeletal_mesh + recompile + 保存。

方案 (可回退, 不删任何原资产):
  基础材质默认 M_ChuyingPBR —— Default Lit 物理光照模型,
  TextureSampleParameter2D 'DiffuseColorMap' -> BaseColor,
  Roughness=0.85 / Specular=0.25 标量参数, 贴图颜色按真实灯光/曝光响应;
  四面补光按 PBR 重标定为总 280 candela (原 1600 会过曝)。
  每个材质槽配一个 Materials/MI_<原名> 实例, 按 material_texture_map.json
  指定贴图; 然后在关卡 Actor CHUYING_Miku 的 SkeletalMeshComponent 上设置
  override_materials。.umap 与 MI_* 均未被 GUI 锁定, 可以正常保存;
  组件覆盖是 UE 标准做法, 渲染时优先于 SkeletalMesh 自带槽,
  把数组清空即回退。永久改资产需先关闭 UE 编辑器再跑 CHUYING_MAT_MODE=asset。

环境变量:
  CHUYING_SHADING=pbr(默认) | unlit   切回 M_ChuyingUnlit (不受光照, 便于对照)
  CHUYING_MAT_MODE=override(默认) | asset   后者需先关闭 UE 编辑器
  CHUYING_PBR_FILL=<candela>   手动覆盖四面补光总强度 (默认 0 = 沿用 import 的 280)
  CHUYING_EXPOSURE_BIAS=<EV>   编辑器预览曝光补偿 (默认 0)

运行 (单独跑, 或由 run_chuying_pipeline.ps1 在 Import 后调用):
  UnrealEditor-Cmd.exe VirtualStudio.uproject -run=pythonscript ^
    -script="Scripts/MV/workflow/s02_model/adapters/chuying/fix_chuying_materials.py" ^
    -nullrhi -unattended -nopause

报告: Saved/MV/Log/<YYYYMMDD>/ChuyingMaterialFix_result.txt
"""
import json
import os
import sys
import time
import traceback

import unreal

_HERE = os.path.dirname(os.path.abspath(__file__))
_SETUP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(_HERE))))
_ROOT = os.path.dirname(_SETUP)
if _SETUP not in sys.path:
    sys.path.insert(0, _SETUP)
from mv_log import report_path  # noqa: E402
from mv_paths import scene  # noqa: E402

MAT_MAP = os.path.join(_ROOT, "Assets", "mv", "pro", "lib", "char", "SourMiku",
                       "material_texture_map.json")
ROOT = "/Game/Characters/BlenderMV/初音"
MAT_DIR = ROOT + "/Materials"
TEX_DIR = ROOT + "/Textures"
MESH_PATH = ROOT + "/SourMiku_Model.SourMiku_Model"
MAP_PATH = os.environ.get("CHUYING_MAP") or scene("chuying")
ACTOR_LABEL = "CHUYING_Miku"
PARAM = "DiffuseColorMap"
SHADING = os.environ.get("CHUYING_SHADING", "pbr").strip().lower()
BASE_NAME = "M_ChuyingUnlit" if SHADING == "unlit" else "M_ChuyingPBR"
MODE = os.environ.get("CHUYING_MAT_MODE", "override").strip().lower()
# 编辑器预览用固定曝光(MRQ 命令行渲染本身固定曝光, PPV 对输出无影响)。
EXPOSURE_BIAS = float(os.environ.get("CHUYING_EXPOSURE_BIAS", "0.0"))
# 0 = 沿用 import 脚本的 PBR 标定值; >0 = 手动覆盖四面补光总强度(candela)。
PBR_FILL_TOTAL = float(os.environ.get("CHUYING_PBR_FILL", "0"))

LINES = []
FAILS = []
T0 = time.time()


def log(msg):
    LINES.append(str(msg))
    unreal.log("[MATFIX] %s" % msg)


def fail(msg):
    FAILS.append(msg)
    log("FAIL: %s" % msg)


def ap(dest, name):
    return "%s/%s.%s" % (dest, name, name)


def sanitize(filename):
    stem = os.path.splitext(filename)[0]
    return "".join(ch if (ch.isalnum() or ch in "_-") else "_"
                   for ch in stem).strip("_") or "Texture"


def set_if(obj, name, value):
    try:
        obj.set_editor_property(name, value)
        return True
    except Exception as e:
        log("WARN: set %s 失败: %r" % (name, e))
        return False


def force_save(path):
    """必须显式 only_if_is_dirty=False, 且检查返回值。

    UE 编辑器 GUI 锁定资产时 MoveFile 会失败 (Error Code 32) 并返回 False,
    静默跳过会让脚本报 PASS 但磁盘没变。
    """
    okv = unreal.EditorAssetLibrary.save_asset(path, only_if_is_dirty=False)
    if not okv:
        fail("保存失败(可能被 UE 编辑器占用): %s" % path)
    return okv


def build_pbr_graph(mat, default_tex):
    """Default Lit: 贴图 -> BaseColor, 标量参数控制 Roughness / Specular。"""
    set_if(mat, "shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    node = unreal.MaterialEditingLibrary.create_material_expression(
        mat, unreal.MaterialExpressionTextureSampleParameter2D, -500, 0)
    set_if(node, "parameter_name", PARAM)
    if default_tex:
        set_if(node, "texture", default_tex)
    unreal.MaterialEditingLibrary.connect_material_property(
        node, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
    log("PBR graph: DiffuseColorMap.RGB -> BaseColor (Default Lit)")

    # 卡通贴图本身已带明暗, 高粗糙度/低镜面避免 PBR 高光盖掉贴图细节。
    # 节点 API 若在某个引擎版本不可用, 退回引擎默认 (Roughness/Specular=0.5)。
    for y, pname, value, prop in (
        (220, "Roughness", 0.85, "MP_ROUGHNESS"),
        (360, "Specular", 0.25, "MP_SPECULAR"),
    ):
        try:
            n = unreal.MaterialEditingLibrary.create_material_expression(
                mat, unreal.MaterialExpressionScalarParameter, -500, y)
            set_if(n, "parameter_name", pname)
            set_if(n, "default_value", value)
            unreal.MaterialEditingLibrary.connect_material_property(
                n, "", getattr(unreal.MaterialProperty, prop))
            log("PBR %s=%s" % (pname, value))
        except Exception as e:
            log("WARN: %s 节点失败, 用引擎默认: %r" % (pname, e))
    unreal.MaterialEditingLibrary.recompile_material(mat)


def build_unlit_graph(mat, default_tex):
    """对照用: Unlit 贴图 -> Emissive, 完全不受灯光/曝光影响。"""
    set_if(mat, "shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    node = unreal.MaterialEditingLibrary.create_material_expression(
        mat, unreal.MaterialExpressionTextureSampleParameter2D, -400, 0)
    set_if(node, "parameter_name", PARAM)
    if default_tex:
        set_if(node, "texture", default_tex)
    unreal.MaterialEditingLibrary.connect_material_property(
        node, "RGB", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    unreal.MaterialEditingLibrary.recompile_material(mat)
    log("Unlit graph: DiffuseColorMap.RGB -> EmissiveColor")


def ensure_base_material(default_tex):
    path = ap(MAT_DIR, BASE_NAME)
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        log("base material exists: %s" % path)
        return unreal.load_asset(path)
    unreal.EditorAssetLibrary.make_directory(MAT_DIR)
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    mat = tools.create_asset(BASE_NAME, MAT_DIR, unreal.Material,
                             unreal.MaterialFactoryNew())
    if mat is None:
        fail("无法创建基础材质")
        return None
    set_if(mat, "two_sided", True)          # MMD 模型有单面片
    try:
        if SHADING == "unlit":
            build_unlit_graph(mat, default_tex)
        else:
            build_pbr_graph(mat, default_tex)
    except Exception as e:
        fail("材质节点图构建失败: %r" % e)
        return None
    force_save(path)
    log("base material -> %s" % path)
    return mat


def ensure_material_usage():
    """-game / MRQ 下材质缺 bUsedWithSkeletalMesh 会被换成白色 DefaultMaterial。

    渲染日志实测: "Material .../MI_SourMiku-* missing usage flag SkeletalMesh!
    Default Material will be used in game." —— 组件覆盖明明生效, 画面仍是白人。
    Usage flag 存在基础材质上, 实例沿 parent 链检查。
    """
    path = ap(MAT_DIR, BASE_NAME)
    mat = unreal.load_asset(path)
    if mat is None:
        fail("找不到基础材质: %s" % path)
        return
    used = False
    for prop in ("used_with_skeletal_mesh", "b_used_with_skeletal_mesh"):
        try:
            mat.set_editor_property(prop, True)
            log("material usage %s=True" % prop)
            used = True
            break
        except Exception:
            continue
    if not used:
        fail("无法设置 used_with_skeletal_mesh, -game 渲染会回退白色默认材质")
    try:
        unreal.MaterialEditingLibrary.recompile_material(mat)
    except Exception as e:
        log("WARN: recompile_material: %r" % e)
    force_save(path)


def ensure_instance(base, slot_name, tex):
    name = "MI_" + slot_name
    path = ap(MAT_DIR, name)
    mi = unreal.load_asset(path)
    if mi is None:
        unreal.EditorAssetLibrary.make_directory(MAT_DIR)
        tools = unreal.AssetToolsHelpers.get_asset_tools()
        try:
            mi = tools.create_asset(
                name, MAT_DIR, unreal.MaterialInstanceConstant,
                unreal.MaterialInstanceConstantFactoryNew())
        except Exception as e:
            fail("创建 %s 失败: %r" % (name, e))
            return None
        if mi is None:
            fail("创建 %s 返回 None" % name)
            return None
        log("created %s" % name)

    # 切换 pbr/unlit 时 MI 必须跟着换 parent; DiffuseColorMap 同名参数两边都有。
    try:
        cur = mi.get_editor_property("parent")
        same = cur is not None and cur.get_path_name() == base.get_path_name()
    except Exception:
        same = False
    if not same:
        unreal.MaterialEditingLibrary.set_material_instance_parent(mi, base)
        log("reparent %s -> %s" % (name, base.get_name()))
    # reparent 之后再写贴图参数并强制保存
    if tex is not None:
        unreal.MaterialEditingLibrary.set_material_instance_texture_parameter_value(
            mi, PARAM, tex)
    force_save(path)
    return mi


def texture_for(by_name, slot_name, default_tex):
    imgs = (by_name.get(slot_name) or {}).get("images") or []
    color = [x for x in imgs if not any(
        k in x.lower() for k in ("normal", "height"))] or imgs
    if not color:
        return default_tex, "(default)"
    stem = sanitize(color[0])
    tex = unreal.load_asset(ap(TEX_DIR, stem))
    if tex is None:
        fail("找不到贴图资产: %s (%s)" % (stem, color[0]))
        return default_tex, "(fallback:" + stem + ")"
    return tex, color[0]


def ensure_pbr_lighting(actors):
    """PBR 配套: 编辑器预览用固定曝光 + 可选补光重标定。

    实测: MRQ 命令行渲染本身就是固定曝光, PostProcessVolume 对输出无影响
    (加 PPV 前后两帧 PNG 的 MD5 完全一致)。PBR 过曝的真正来源是四面补光
    1600 candela 太强, 已由 import_chuying_mv.py 的 FILL_INTENSITY=280 标定;
    这里保留 CHUYING_PBR_FILL 作为单独跑本脚本时的手动覆盖旋钮。
    """
    if SHADING != "pbr":
        return
    ppv = next((a for a in actors
                if isinstance(a, unreal.PostProcessVolume)), None)
    if ppv is None:
        ppv = unreal.EditorLevelLibrary.spawn_actor_from_class(
            unreal.PostProcessVolume, unreal.Vector(0.0, 0.0, 0.0),
            unreal.Rotator())
        ppv.set_actor_label("CHUYING_Exposure")
        set_if(ppv, "unbound", True)
        log("spawned CHUYING_Exposure (unbound PostProcessVolume)")
    settings = ppv.get_editor_property("settings")
    try:
        settings.set_editor_property(
            "auto_exposure_method", unreal.AutoExposureMethod.AEM_MANUAL)
        log("auto_exposure_method = AEM_MANUAL")
    except Exception as e:
        log("WARN: AEM_MANUAL 不可用, 改用 min/max 锁死: %r" % e)
    # min=max 把 EyeAdaptation 锁成常量, 避免黑背景导致曝光漂移
    locked = False
    for lo, hi in (("auto_exposure_min_brightness", "auto_exposure_max_brightness"),
                   ("min_ev100", "max_ev100")):
        try:
            settings.set_editor_property(lo, 1.0)
            settings.set_editor_property(hi, 1.0)
            log("locked auto exposure: %s = %s = 1.0" % (lo, hi))
            locked = True
            break
        except Exception:
            continue
    if not locked:
        log("WARN: 未能锁定 min/max 曝光, 依赖 AEM_MANUAL")
    if not set_if(settings, "auto_exposure_bias", EXPOSURE_BIAS):
        log("WARN: auto_exposure_bias 设置失败")
    else:
        log("auto_exposure_bias = %s EV" % EXPOSURE_BIAS)
    ppv.set_editor_property("settings", settings)

    if PBR_FILL_TOTAL > 0:
        fills = [a for a in actors
                 if a.get_actor_label().startswith("CHUYING_FillLight")]
        per = PBR_FILL_TOTAL / max(1, len(fills))
        for a in fills:
            for c in a.get_components_by_class(unreal.LightComponent):
                set_if(c, "intensity", per)
                break
        log("PBR fill lights=%d total=%.0f per=%.1f" %
            (len(fills), PBR_FILL_TOTAL, per))


def apply_override(instances):
    """在关卡 SkeletalMeshActor 的组件上覆盖材质 (关卡文件未被 GUI 占用)。"""
    unreal.EditorLevelLibrary.load_level(MAP_PATH)
    actors = list(unreal.get_editor_subsystem(
        unreal.EditorActorSubsystem).get_all_level_actors())
    actor = next((a for a in actors
                  if a.get_actor_label() == ACTOR_LABEL), None)
    if actor is None:
        fail("关卡里找不到 Actor: %s (actors=%d)" % (ACTOR_LABEL, len(actors)))
        return False
    comps = list(actor.get_components_by_class(unreal.SkeletalMeshComponent))
    if not comps:
        fail("Actor %s 没有 SkeletalMeshComponent" % ACTOR_LABEL)
        return False
    comp = comps[0]
    comp.set_editor_property("override_materials", instances)
    n = len(comp.get_editor_property("override_materials"))
    log("actor=%s comp=%s override_materials=%d (memory)" %
        (ACTOR_LABEL, comp.get_name(), n))
    if n != len(instances):
        fail("override_materials 数量不符: %d != %d" % (n, len(instances)))
        return False
    ensure_pbr_lighting(actors)
    saved = unreal.EditorLevelLibrary.save_current_level()
    log("save_current_level -> %s" % saved)
    if saved is False:
        fail("关卡保存失败(可能被 UE 编辑器占用): %s" % MAP_PATH)
        return False
    # 关卡属于 World package, 再按路径强制刷一次
    force_save(MAP_PATH)
    return True


def apply_asset(base, instances, by_name, default_tex):
    """永久修法: 关掉 UE 编辑器后, 把 root 实例 reparent + 改 mesh 槽。"""
    mesh = unreal.load_asset(MESH_PATH)
    slots = list(mesh.get_editor_property("materials"))
    for i, s in enumerate(slots):
        old = s.material_interface
        if isinstance(old, unreal.MaterialInstanceConstant):
            unreal.MaterialEditingLibrary.set_material_instance_parent(old, base)
            tex, _ = texture_for(by_name, old.get_name(), default_tex)
            if tex is not None:
                unreal.MaterialEditingLibrary.set_material_instance_texture_parameter_value(
                    old, PARAM, tex)
            force_save(ap(ROOT, old.get_name()))
    new_arr = []
    for s, mi in zip(slots, instances):
        sm = unreal.SkeletalMaterial()
        try:
            sm.set_editor_property("material_slot_name",
                                   s.get_editor_property("material_slot_name"))
        except Exception:
            pass
        sm.set_editor_property("material_interface", mi)
        new_arr.append(sm)
    mesh.set_editor_property("materials", new_arr)
    force_save(MESH_PATH)
    return True


def main():
    log("=" * 66)
    log("mode=%s shading=%s base=%s" % (MODE, SHADING, BASE_NAME))
    if SHADING not in ("pbr", "unlit"):
        raise RuntimeError("未知 CHUYING_SHADING=%s (pbr|unlit)" % SHADING)
    if not os.path.isfile(MAT_MAP):
        raise RuntimeError("缺 material_texture_map.json: %s" % MAT_MAP)
    with open(MAT_MAP, "r", encoding="utf-8") as f:
        mapping = json.load(f)
    by_name = {m["name"]: m for m in mapping.get("materials", [])}

    mesh = unreal.load_asset(MESH_PATH)
    if mesh is None:
        raise RuntimeError("找不到模型: %s" % MESH_PATH)
    slots = list(mesh.get_editor_property("materials"))
    log("mesh slots=%d" % len(slots))

    default_tex = unreal.load_asset(ap(TEX_DIR, sanitize("skin-edit.png")))
    base = ensure_base_material(default_tex)
    if base is None:
        return
    ensure_material_usage()
    if FAILS:
        log("基础材质阶段已有失败项, 中止")
        return

    instances = []
    for i, s in enumerate(slots):
        old = s.material_interface
        slot_name = old.get_name() if old else "Slot%d" % i
        tex, tex_label = texture_for(by_name, slot_name, default_tex)
        mi = ensure_instance(base, slot_name, tex)
        if mi is None:
            return
        instances.append(mi)
        log("slot %02d %-20s -> %-24s (%s)" %
            (i, slot_name, mi.get_name(), tex_label))
    if FAILS:
        log("实例阶段已有失败项, 中止")
        return

    if MODE == "override":
        okv = apply_override(instances)
    elif MODE == "asset":
        okv = apply_asset(base, instances, by_name, default_tex)
    else:
        fail("未知 CHUYING_MAT_MODE=%s (override|asset)" % MODE)
        return
    log("apply -> %s" % okv)
    # 刻意不做进程内 readback: load_asset 返回同一 UObject, 不能证明落盘。
    # 落盘结果由 verify_chuying_mv.py 在新进程里校验。
    log("完成, 请用新的 UE 进程读盘确认 override_materials 已保存")


try:
    main()
except Exception as e:
    fail("FATAL: %r" % e)
    LINES.append(traceback.format_exc())
finally:
    log("-" * 66)
    log("TOTAL=%s FAIL=%d elapsed=%.1fs" %
        ("PASS" if not FAILS else "FAIL", len(FAILS), time.time() - T0))
    out = report_path("ChuyingMaterialFix_result.txt")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(LINES) + "\n")
    unreal.log("[MATFIX] report -> %s" % out)
